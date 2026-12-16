import re
import shutil
import tempfile
import zipfile
from io import StringIO
from pathlib import Path
from typing import Annotated, Literal

from dotenv import dotenv_values
from fastapi import APIRouter, BackgroundTasks, Body, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic_core import ValidationError
from sqlalchemy import select
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool

from app.config import config
from app.database import DBSession
from app.libs.file_storage import file_local_url
from app.libs.protocol_agent import protocol_exec
from app.libs.protocol_uid import lock_protocol_uid
from app.models.embedding import Embedding, EmbeddingResourceType
from app.models.knowledge import (
    KnowledgeItem,
    KnowledgeProtocolLink,
    KnowledgeState,
    OwnerScope,
)
from app.models.lab import Lab
from app.models.project import Project
from app.models.protocol import Protocol, ProtocolKind
from app.models.protocol_version import ProtocolMetadata, ProtocolVersion
from app.models.research import ResearchTask
from app.models.research_asset import (
    ProtocolImprovementProposal,
    ProtocolImprovementState,
)
from app.models.user import User
from app.routers.permission import check_user_permission
from app.routers.utils import UUID
from app.services import protocol_releases
from app.services.knowledge import authorize_knowledge_item, snapshot_knowledge
from app.services.model_usage import create_usage_context
from app.services.protocol_exports import build_protocol_export, extract_package_files
from app.services.protocol_sources import (
    blob_key,
    checked_path,
    store_directory,
    temporary_url,
    valid_download,
)
from app.services.research_runtime import emit_research_event, utcnow
from app.services.schema_governance import (
    SchemaGovernanceError,
    build_compatibility_report,
    load_package_migration_manifests,
)

from .depends import CurrentUser, OptionalCurrentUser

router = APIRouter(
    prefix="/protocols",
    tags=["protocols"],
)


# compare version
def is_new_version(current_version: str, new_version: str) -> bool:
    try:
        return tuple(map(int, new_version.split("."))) > tuple(
            map(int, current_version.split("."))
        )
    except ValueError:
        return False


def _validate_resource_definition(info: dict, kind: str) -> None:
    if kind != ProtocolKind.RESOURCE_DEFINITION:
        return
    fields = info.get("fields") if isinstance(info.get("fields"), dict) else {}
    forbidden = {
        "steps": fields.get("steps"),
        "checks": fields.get("checks"),
        "quizzes": fields.get("quizzes"),
        "workflow": fields.get("workflow"),
        "collectors": fields.get("collectors"),
        "client_assigner": fields.get("client_assigner"),
        "assigners": info.get("assigners"),
    }
    used = sorted(key for key, value in forbidden.items() if value)
    if used:
        raise HTTPException(
            status_code=400,
            detail={
                "message": "resource_definition contains experimental runtime features",
                "features": used,
            },
        )


async def _validated_knowledge_source(
    db_session: DBSession,
    current_user,
    project: Project,
    item_id: UUID,
    expected_revision: int,
    *,
    lock: bool = False,
) -> KnowledgeItem:
    statement = select(KnowledgeItem).where(KnowledgeItem.id == item_id)
    if lock:
        statement = statement.with_for_update().execution_options(
            populate_existing=True
        )
    item = await db_session.scalar(statement)
    if item is None:
        raise HTTPException(status_code=404, detail="Knowledge item not found")
    await authorize_knowledge_item(db_session, current_user, item)
    if item.revision != expected_revision:
        raise HTTPException(
            status_code=409,
            detail="Knowledge item changed; reload before saving the Protocol",
        )
    if item.state in {KnowledgeState.ARCHIVED.value, KnowledgeState.SUPERSEDED.value}:
        raise HTTPException(
            status_code=409,
            detail="Archived or superseded Knowledge cannot create a Protocol",
        )
    if item.scope_type == OwnerScope.LAB.value and item.lab_id != project.lab_id:
        raise HTTPException(
            status_code=422,
            detail="Lab Knowledge can only create a Protocol in the same Lab",
        )
    if item.scope_type == OwnerScope.PROJECT.value and item.project_id != project.id:
        raise HTTPException(
            status_code=422,
            detail="Project Knowledge can only create a Protocol in the same Project",
        )
    return item


async def _validated_protocol_improvement(
    db_session: DBSession,
    project: Project,
    protocol: Protocol,
    proposal_id: UUID,
    expected_revision: int,
) -> ProtocolImprovementProposal:
    proposal = await db_session.scalar(
        select(ProtocolImprovementProposal)
        .where(ProtocolImprovementProposal.id == proposal_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if proposal is None:
        raise HTTPException(status_code=404, detail="Protocol improvement not found")
    task = await db_session.get(ResearchTask, proposal.task_id)
    if task is None or task.project_id != project.id or task.lab_id != project.lab_id:
        raise HTTPException(status_code=404, detail="Protocol improvement not found")
    if proposal.protocol_id != protocol.id:
        raise HTTPException(
            status_code=422,
            detail="Protocol improvement targets a different Protocol",
        )
    if proposal.revision != expected_revision:
        raise HTTPException(
            status_code=409,
            detail="Protocol improvement changed; reload before saving",
        )
    if proposal.state != ProtocolImprovementState.REVIEWED.value:
        raise HTTPException(
            status_code=409,
            detail="Protocol improvement must be reviewed before creating a version",
        )
    if proposal.applied_protocol_version_id is not None:
        raise HTTPException(
            status_code=409,
            detail="Protocol improvement has already been applied",
        )
    if proposal.base_protocol_version != protocol.latest_version:
        raise HTTPException(
            status_code=409,
            detail=(
                "Protocol changed after this improvement was reviewed; "
                "create a new proposal against the latest version"
            ),
        )
    return proposal


def _load_migration_manifests(
    protocol_path: str,
    *,
    target_version: str,
) -> list[dict]:
    migrations_dir = Path(protocol_path) / "migrations"
    if not migrations_dir.is_dir():
        return []
    try:
        manifests = load_package_migration_manifests(Path(protocol_path))
    except SchemaGovernanceError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    # A package can carry the complete migration graph, including jumps from
    # older versions. The direct edge is not mandatory for compatible changes.
    for manifest in manifests:
        if not is_new_version(manifest["from"], manifest["to"]):
            raise HTTPException(
                status_code=400,
                detail=(
                    "Migration edges must move forward: "
                    f"{manifest['from']} -> {manifest['to']}"
                ),
            )
        if is_new_version(target_version, manifest["to"]):
            raise HTTPException(
                status_code=400,
                detail="Migration manifest cannot target a future package version",
            )
    return manifests


@router.get("/{protocol_id}/releases")
async def releases(protocol_id: UUID, db_session: DBSession, current_user: OptionalCurrentUser):
    return await protocol_releases.release_history(db_session, current_user, protocol_id)


@router.get("/{protocol_id}/releases/files")
async def release_files(protocol_id: UUID, db_session: DBSession, current_user: OptionalCurrentUser):
    return await protocol_releases.source_usage(db_session, current_user, protocol_id)


@router.get("/{protocol_id}/releases/compare")
async def compare_releases(
    protocol_id: UUID, base: str, target: str,
    db_session: DBSession, current_user: OptionalCurrentUser,
):
    return await protocol_releases.compare_releases(db_session, current_user, protocol_id, base, target)


@router.get("/{protocol_id}/versions")
async def get_protocol_versions(
    protocol_id: UUID,
    db_session: DBSession,
    current_user: OptionalCurrentUser,
    page: int = 1,
    page_size: int = 10,
):
    protocol = await Protocol.find(db_session, id=protocol_id)
    if protocol is None:
        raise HTTPException(status_code=404, detail="Protocol not found")
    project: Project = await Project.find(db_session, id=protocol.project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    lab: Lab = await Lab.find(db_session, id=project.lab_id)
    await check_user_permission(
        db_session,
        project=project,
        user=current_user,
        action="read_protocol",
        protocol=protocol,
    )
    total_count = await ProtocolVersion.count(
        db_session,
        where_conditions=[ProtocolVersion.protocol_id == protocol_id],
    )
    protocol_versions: list[ProtocolVersion] = await ProtocolVersion.all(
        db_session,
        where_conditions=[ProtocolVersion.protocol_id == protocol_id],
        page=page,
        page_size=page_size,
    )
    for version in protocol_versions:
        version.lab_uid = lab.uid
        version.project_uid = project.uid

    return {
        "versions": protocol_versions,
        "total_count": total_count,
    }


@router.post("")
async def upload_package(
    current_user: CurrentUser,
    db_session: DBSession,
    file: UploadFile,
    background_tasks: BackgroundTasks,
    project_id: Annotated[UUID, Body(embed=True)],
    env_vars: Annotated[str, Body(embed=True)] = "",
    protocol_id: Annotated[UUID | None, Body(embed=True)] = None,
    release_notes: Annotated[str | None, Body(embed=True, max_length=300)] = None,
    source_knowledge_item_id: Annotated[UUID | None, Body(embed=True)] = None,
    source_knowledge_revision: Annotated[int | None, Body(embed=True)] = None,
    source_protocol_improvement_id: Annotated[UUID | None, Body(embed=True)] = None,
    source_protocol_improvement_revision: Annotated[int | None, Body(embed=True)] = None,
    source_analysis_protocol_draft_id: Annotated[UUID | None, Body(embed=True)] = None,
    source_analysis_protocol_revision: Annotated[
        int | None, Body(embed=True, ge=1)
    ] = None,
    source_analysis_protocol_digest: Annotated[
        str | None, Body(embed=True, pattern=r"^[0-9a-f]{64}$")
    ] = None,
    source_analysis_protocol_preview_digest: Annotated[
        str | None, Body(embed=True, pattern=r"^[0-9a-f]{64}$")
    ] = None,
    source_analysis_protocol_preview_token: Annotated[
        str | None, Body(embed=True, min_length=1, max_length=8000)
    ] = None,
):
    return await save_protocol_package(**locals())


async def save_protocol_package(*args, **kwargs):
    # The executor only receives a disposable copy. Store exactly the validated
    # upload, even if the parser generates additional files or publication fails.
    Path(config.PROTOCOL_DIR).mkdir(parents=True, exist_ok=True)
    with (
        tempfile.TemporaryDirectory() as workspace,
        tempfile.TemporaryDirectory(prefix="upload_", dir=config.PROTOCOL_DIR) as runtime,
    ):
        return await _save_protocol_package(
            *args, **kwargs, source=Path(workspace) / "source", tmp_protocol_path=runtime
        )


async def _save_protocol_package(
    current_user,
    db_session,
    file,
    background_tasks,
    project_id,
    env_vars="",
    protocol_id=None,
    source_knowledge_item_id=None,
    source_knowledge_revision=None,
    source_protocol_improvement_id=None,
    source_protocol_improvement_revision=None,
    source_analysis_protocol_draft_id=None,
    source_analysis_protocol_revision=None,
    source_analysis_protocol_digest=None,
    source_analysis_protocol_preview_digest=None,
    source_analysis_protocol_preview_token=None,
    *,
    release_notes=None,
    commit=True,
    delegated_review=None,
    source,
    tmp_protocol_path,
):
    """Shared publisher. Delegated review is an internal callback, never an API input."""
    analysis_source_fields = (
        source_analysis_protocol_draft_id,
        source_analysis_protocol_revision,
        source_analysis_protocol_digest,
        source_analysis_protocol_preview_digest,
        source_analysis_protocol_preview_token,
    )
    if any(value is not None for value in analysis_source_fields) and any(
        value is None for value in analysis_source_fields
    ):
        raise HTTPException(
            422, "Analysis draft ID, revision, digest and preview are required together"
        )
    if source_analysis_protocol_draft_id is not None:
        from app.services.analysis_protocol_drafts import get_draft, target_context

        # Both direct uploads and the Draft API lock draft -> target Protocol.
        # Never invert that order against a concurrent governed publication.
        early_draft, early_method = await get_draft(
            db_session, current_user, source_analysis_protocol_draft_id, lock=True
        )
        # Validate the caller's exact destination before acquiring any target
        # lock. Otherwise crossed requests can lock A -> B and B -> A before
        # the later source check rejects both, creating a needless deadlock.
        if (
            early_draft.project_id != project_id
            or early_draft.target_protocol_id != protocol_id
        ):
            raise HTTPException(
                422, "Analysis draft targets another Protocol or Project"
            )
        await target_context(
            db_session,
            current_user,
            early_method,
            early_draft.target_protocol_id,
            early_draft.base_protocol_version_id,
            lock=True,
        )
    project: Project = await Project.find(db_session, id=project_id)
    if project is None or project.deleted_at is not None:
        raise HTTPException(404, "Project not found")
    lab: Lab = await Lab.find(db_session, id=project.lab_id)
    if protocol_id is not None:
        protocol: Protocol = await Protocol.find(
            db_session, id=protocol_id, with_for_update=True
        )
        project = await Project.find(db_session, id=protocol.project_id)
        await check_user_permission(
            db_session,
            project=project,
            user=current_user,
            action="update_protocol",
            protocol=protocol,
        )
    else:
        await check_user_permission(
            db_session,
            project=project,
            user=current_user,
            action="create_protocol",
        )
        protocol = None
    analysis_draft = analysis_revision = analysis_package = None
    if any(value is not None for value in analysis_source_fields):
        if (
            source_knowledge_item_id is not None
            or source_protocol_improvement_id is not None
            or env_vars.strip()
        ):
            raise HTTPException(
                422,
                "A reviewed analysis Protocol cannot add other sources or environment variables",
            )
        from app.services.analysis_protocol_drafts import (
            ExactRevision,
            approved_package,
            preview_publish,
            verify_receipt,
        )
        from app.services.analysis_protocol_packages import (
            AnalysisProtocolPackageError,
            read_analysis_protocol_package_zip,
        )

        exact = ExactRevision(
            expected_revision=source_analysis_protocol_revision,
            package_digest=source_analysis_protocol_digest,
        )
        (
            analysis_draft,
            _,
            analysis_revision,
            stored_package,
            _,
        ) = await approved_package(
            db_session,
            current_user,
            source_analysis_protocol_draft_id,
            exact,
            lock=True,
        )
        if (
            analysis_draft.project_id != project.id
            or analysis_draft.target_protocol_id != protocol_id
        ):
            raise HTTPException(
                422, "Analysis draft targets another Protocol or Project"
            )
        verify_receipt(
            source_analysis_protocol_preview_token,
            user_id=current_user.id,
            purpose=f"publish:{analysis_draft.id}:{analysis_draft.revision}",
            digest=source_analysis_protocol_preview_digest,
        )
        checked_preview = await preview_publish(
            db_session, current_user, analysis_draft.id, exact, lock=True
        )
        if checked_preview["preview_digest"] != source_analysis_protocol_preview_digest:
            raise HTTPException(409, "Protocol publication preview changed")
        # Validate the original archive before normal extraction or Engine work.
        # No added code, inline assigner, symlink or derived manifest is trusted.
        raw_package = await file.read(2 * 1024 * 1024 + 1)
        await file.seek(0)
        try:
            analysis_package = read_analysis_protocol_package_zip(
                raw_package, expected_manifest_digest=stored_package.manifest_digest
            )
        except (AnalysisProtocolPackageError, ValueError) as error:
            raise HTTPException(422, str(error)) from error
        if analysis_package.content_digest != analysis_revision.package_digest:
            raise HTTPException(
                409, "Uploaded files differ from the reviewed Protocol draft"
            )
    if (source_knowledge_item_id is None) != (source_knowledge_revision is None):
        raise HTTPException(
            status_code=422,
            detail="Knowledge source id and revision must be provided together",
        )
    if source_knowledge_revision is not None and source_knowledge_revision < 1:
        raise HTTPException(
            status_code=422, detail="Knowledge revision must be positive"
        )
    if protocol_id is not None and source_knowledge_item_id is not None:
        raise HTTPException(
            status_code=422,
            detail="Knowledge provenance can only be attached when creating a Protocol",
        )
    if (source_protocol_improvement_id is None) != (
        source_protocol_improvement_revision is None
    ):
        raise HTTPException(
            status_code=422,
            detail="Protocol improvement id and revision must be provided together",
        )
    if (
        source_protocol_improvement_revision is not None
        and source_protocol_improvement_revision < 1
    ):
        raise HTTPException(
            status_code=422, detail="Protocol improvement revision must be positive"
        )
    if protocol_id is None and source_protocol_improvement_id is not None:
        raise HTTPException(
            status_code=422,
            detail="Protocol improvement can only create a new version of its Protocol",
        )
    if source_knowledge_item_id is not None and source_knowledge_revision is not None:
        await _validated_knowledge_source(
            db_session,
            current_user,
            project,
            source_knowledge_item_id,
            source_knowledge_revision,
        )
    if (
        file.content_type != "application/zip"
        and file.content_type != "application/x-zip-compressed"
    ):
        raise HTTPException(
            status_code=400,
            detail=f"Invalid file type: {file.content_type}, only zip is supported",
        )

    tmp_protocol_name = Path(tmp_protocol_path).name
    try:
        await run_in_threadpool(extract_package_files, file.file, source)
    except (ValueError, zipfile.BadZipFile, NotImplementedError, FileExistsError, NotADirectoryError):
        raise HTTPException(422, "Invalid or unsafe Protocol package") from None
    await run_in_threadpool(shutil.copytree, source, tmp_protocol_path, dirs_exist_ok=True)
    env_vars_dict = dotenv_values(stream=StringIO(env_vars))
    env_vars_dict.update(
        {
            "AIRALOGY_ENDPOINT": config.AIRALOGY_ENDPOINT,
            "AIRALOGY_API_KEY": "" if delegated_review or getattr(current_user, "project_guest", False) else current_user.api_key,
        }
    )
    if protocol is not None:
        protocol.project_uid = project.uid
        protocol.lab_uid = lab.uid
        env_vars_dict["AIRALOGY_PROTOCOL_ID"] = f"airalogy.id.protocol.{protocol.id}"
    else:
        env_vars_dict["AIRALOGY_PROTOCOL_ID"] = ""
    res = await protocol_exec(
        "get_protocol_info", tmp_protocol_name, {"env_vars": env_vars_dict}
    )
    if res["success"] is False:
        raise HTTPException(status_code=400, detail=res["message"])
    info = res["data"]
    try:
        meta_data = ProtocolMetadata(**info["meta_data"])
    except ValidationError as e:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid protocol.toml, error: {e.errors()}",
        )
    _validate_resource_definition(info, meta_data.kind)
    if delegated_review is not None:
        await delegated_review(info, Path(tmp_protocol_path))
    if analysis_draft is not None:
        # The real parser must not rewrite files after they were reviewed.
        if any(
            (Path(tmp_protocol_path) / name).read_bytes() != content.encode("utf-8")
            for name, content in analysis_package.files.items()
        ):
            raise HTTPException(409, "Protocol parser changed the reviewed package")
        # The parser is an await boundary. Discard only this read-only identity
        # cache so cached memberships cannot preserve revoked authority.
        if db_session.new or db_session.dirty or db_session.deleted:
            raise HTTPException(
                409, "Protocol publication has unexpected pending changes"
            )
        actor_id, draft_id, target_project_id = (
            current_user.id,
            analysis_draft.id,
            project.id,
        )
        target_id = protocol.id if protocol is not None else None
        db_session.expire_all()
        current_user = await db_session.get(User, actor_id, populate_existing=True)
        project = await db_session.get(
            Project, target_project_id, populate_existing=True
        )
        lab = await db_session.get(Lab, project.lab_id, populate_existing=True)
        protocol = (
            await db_session.get(Protocol, target_id, populate_existing=True)
            if target_id
            else None
        )
        analysis_draft, _, analysis_revision, _, _ = await approved_package(
            db_session, current_user, draft_id, exact, lock=True
        )
        verify_receipt(
            source_analysis_protocol_preview_token,
            user_id=current_user.id,
            purpose=f"publish:{draft_id}:{exact.expected_revision}",
            digest=source_analysis_protocol_preview_digest,
        )
        final_preview = await preview_publish(
            db_session, current_user, draft_id, exact, lock=True
        )
        if final_preview["preview_digest"] != source_analysis_protocol_preview_digest:
            raise HTTPException(
                409, "Protocol publication changed during package validation"
            )

    compatibility_report = None
    migration_manifest: list[dict] | None = None
    source_knowledge = None
    source_protocol_improvement = None
    if protocol is None:
        await lock_protocol_uid(db_session, project.id, meta_data.id)
        if (
            source_knowledge_item_id is not None
            and source_knowledge_revision is not None
        ):
            source_knowledge = await _validated_knowledge_source(
                db_session,
                current_user,
                project,
                source_knowledge_item_id,
                source_knowledge_revision,
                lock=True,
            )
        uid_exists = await Protocol.find_by(
            db_session,
            [
                Protocol.uid == meta_data.id,
                Protocol.project_id == project.id,
                Protocol.deleted_at.is_(None),
            ],
        )
        if uid_exists:
            raise HTTPException(status_code=400, detail="Protocol uid already exists")
        protocol: Protocol = Protocol(
            project_id=project.id,
            user_id=current_user.id,
            uid=meta_data.id,
            name=meta_data.name,
            kind=meta_data.kind,
            latest_version=meta_data.version,
            disciplines=meta_data.disciplines,
            keywords=meta_data.keywords,
            description=meta_data.description,
            env_vars=env_vars,
        )
        db_session.add(protocol)
        await db_session.flush()
    else:
        if protocol.uid != meta_data.id:
            raise HTTPException(status_code=400, detail="Protocol id cannot be changed")
        if protocol.kind != meta_data.kind:
            raise HTTPException(
                status_code=400, detail="Protocol kind cannot be changed"
            )
        if not is_new_version(protocol.latest_version, meta_data.version):
            raise HTTPException(
                status_code=400,
                detail=(
                    "Protocol package version must be explicitly greater than "
                    f"{protocol.latest_version}; Platform does not rewrite versions"
                ),
            )
        previous_version = await ProtocolVersion.find_by(
            db_session,
            [
                ProtocolVersion.protocol_id == protocol.id,
                ProtocolVersion.version == protocol.latest_version,
            ],
        )
        if previous_version is None:
            raise HTTPException(
                status_code=400, detail="Current Protocol version not found"
            )
        if (
            source_protocol_improvement_id is not None
            and source_protocol_improvement_revision is not None
        ):
            source_protocol_improvement = await _validated_protocol_improvement(
                db_session,
                project,
                protocol,
                source_protocol_improvement_id,
                source_protocol_improvement_revision,
            )
        try:
            compatibility_report = build_compatibility_report(
                previous_version.json_schema,
                info["json_schema"],
                previous_version=previous_version.version,
                current_version=meta_data.version,
            )
        except SchemaGovernanceError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        migration_manifest = _load_migration_manifests(
            str(source),
            target_version=meta_data.version,
        )
        protocol.latest_version = meta_data.version
        if len(env_vars) > 0:
            protocol.env_vars = env_vars
        protocol.disciplines = meta_data.disciplines or []
        protocol.keywords = meta_data.keywords or []

    protocol_version_exists = await ProtocolVersion.exists(
        db_session,
        [
            ProtocolVersion.protocol_id == protocol.id,
            ProtocolVersion.version == meta_data.version,
        ],
    )
    if protocol_version_exists:
        raise HTTPException(
            status_code=400,
            detail="Protocol version already exists, please increment version number",
        )
    protocol_version: ProtocolVersion = ProtocolVersion(
        created_by_user_id=current_user.id,
        protocol_id=protocol.id,
        json_schema=info["json_schema"],
        assigners=info["assigners"],
        assigner_graph=info["assigner_graph"],
        fields=info["fields"],
        aimd=info["aimd"],
        version=meta_data.version,
        meta_data=meta_data.model_dump() | (
            {"release_notes": release_notes.strip()} if release_notes and release_notes.strip() else {}
        ),
        compatibility_report=compatibility_report,
        migration_manifest=migration_manifest,
        source_manifest=await store_directory(db_session, project.id, source),
    )
    db_session.add(protocol_version)
    await db_session.flush()
    if analysis_draft is not None:
        from app.services.analysis_protocol_drafts import link_published_version

        await link_published_version(
            db_session,
            current_user,
            analysis_draft,
            analysis_revision,
            protocol,
            protocol_version,
        )
    knowledge_source_payload = None
    if source_knowledge is not None:
        db_session.add(
            KnowledgeProtocolLink(
                knowledge_item_id=source_knowledge.id,
                knowledge_revision=source_knowledge.revision,
                protocol_id=protocol.id,
                protocol_version=protocol_version.version,
                relation_type="derived_from",
                source_snapshot=snapshot_knowledge(source_knowledge),
                created_by_user_id=current_user.id,
            )
        )
        knowledge_source_payload = {
            "item_id": source_knowledge.id,
            "revision": source_knowledge.revision,
            "protocol_version": protocol_version.version,
            "title": source_knowledge.title,
            "kind": source_knowledge.kind,
            "scope_type": source_knowledge.scope_type,
            "relation_type": "derived_from",
        }
    if source_protocol_improvement is not None:
        source_protocol_improvement.state = ProtocolImprovementState.APPLIED.value
        source_protocol_improvement.revision += 1
        source_protocol_improvement.applied_protocol_version_id = protocol_version.id
        source_protocol_improvement.applied_protocol_version = protocol_version.version
        source_protocol_improvement.applied_by_user_id = current_user.id
        source_protocol_improvement.applied_at = utcnow()
        await emit_research_event(
            db_session,
            task_id=source_protocol_improvement.task_id,
            kind="protocol_improvement.applied",
            actor_user_id=current_user.id,
            payload={
                "proposal_id": str(source_protocol_improvement.id),
                "protocol_id": str(protocol.id),
                "base_protocol_version": source_protocol_improvement.base_protocol_version,
                "applied_protocol_version": protocol_version.version,
            },
            idempotency_key=(
                f"protocol-improvement:{source_protocol_improvement.id}:"
                f"applied:{protocol_version.version}"
            ),
        )

    # Replace the derived index atomically, independently of model availability.
    background_tasks.add_task(
        Embedding.add_resource,
        protocol.id,
        protocol.id,
        EmbeddingResourceType.PROTOCOL,
        protocol_version.aimd,
        usage_context=create_usage_context(
            feature="index.protocol",
            user_id=current_user.id,
            lab_id=project.lab_id,
            project_id=project.id,
        ),
    )

    # New Protocols need the same serialization context as existing ones.
    # Otherwise the write commits, then airalogy_id raises while forming the
    # response, misleading the author into retrying an already saved package.
    protocol.lab_uid = lab.uid
    protocol.project_uid = project.uid
    response_data = protocol.as_dict(
        lab_uid=lab.uid,
        project_uid=project.uid,
        knowledge_sources=[knowledge_source_payload]
        if knowledge_source_payload is not None
        else [],
    )
    if commit:
        await db_session.commit()
    return {"data": response_data}


@router.get("/{id}/download_package")
async def download_package(
    id: UUID,
    version: str,
    current_user: OptionalCurrentUser,
    db_session: DBSession,
    download: bool = False,
):
    protocol = await Protocol.find(db_session, id)
    if protocol is None:
        raise HTTPException(status_code=404, detail="Protocol not found")
    project = await Project.find(db_session, id=protocol.project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    await check_user_permission(
        db_session,
        project=project,
        user=current_user,
        action="read_protocol",
        protocol=protocol,
    )
    protocol_version = await ProtocolVersion.find_by(
        db_session,
        [
            ProtocolVersion.protocol_id == id,
            ProtocolVersion.version == version,
        ],
    )
    if protocol_version is None:
        raise HTTPException(status_code=404, detail="Protocol version not found")

    if download:
        return await _package_response(protocol_version)
    return {"url": temporary_url(protocol_version)}


@router.get("/{id}/source-download/{version_id}")
async def signed_download(
    id: UUID, version_id: UUID, expires: int, signature: str, db_session: DBSession
):
    if not valid_download(id, version_id, expires, signature):
        raise HTTPException(403, "Invalid or expired Protocol download")
    protocol = await Protocol.find(db_session, id)
    if not protocol or not await Project.find(db_session, id=protocol.project_id):
        raise HTTPException(404, "Protocol not found")
    version = await ProtocolVersion.find_by(
        db_session,
        [ProtocolVersion.protocol_id == id, ProtocolVersion.id == version_id],
    )
    if not version:
        raise HTTPException(404, "Protocol version not found")
    return await _package_response(version)


async def _package_response(version):
    workspace = tempfile.TemporaryDirectory()
    path = Path(workspace.name) / "source.zip"
    try:
        await version.download_package(str(path))
        return FileResponse(
            path,
            media_type="application/zip",
            filename=f"{version.uid}-v{version.version}.zip",
            headers={"Cache-Control": "private, no-store"},
            background=BackgroundTask(workspace.cleanup),
        )
    except Exception:  # noqa: BLE001 - clean up and hide storage provider details
        workspace.cleanup()
        raise HTTPException(503, "Protocol source unavailable or corrupt") from None


@router.get("/{id}/export")
async def export_protocol_package(
    id: UUID,
    version: str,
    current_user: OptionalCurrentUser,
    db_session: DBSession,
    format: Literal["aira", "zip"] = "aira",
):
    protocol = await Protocol.find(db_session, id)
    if protocol is None:
        raise HTTPException(404, "Protocol not found")
    project = await Project.find(db_session, id=protocol.project_id)
    if project is None:
        raise HTTPException(404, "Project not found")
    await check_user_permission(
        db_session,
        project=project,
        user=current_user,
        action="read_protocol",
        protocol=protocol,
    )
    package = await ProtocolVersion.find_by(
        db_session,
        [
            ProtocolVersion.protocol_id == id,
            ProtocolVersion.version == version,
        ],
    )
    if package is None:
        raise HTTPException(404, "Protocol version not found")
    workspace = tempfile.TemporaryDirectory(prefix="protocol_export_")
    try:
        source = Path(workspace.name) / "source.zip"
        await package.download_package(str(source))
        output = await run_in_threadpool(
            build_protocol_export, source, Path(workspace.name), format
        )
        safe_uid = re.sub(r"[^A-Za-z0-9_-]", "_", protocol.uid)
        safe_version = re.sub(r"[^A-Za-z0-9_.-]", "_", package.version)
        return FileResponse(
            output,
            media_type="application/zip"
            if format == "zip"
            else "application/octet-stream",
            filename=f"{safe_uid}-v{safe_version}.{format}",
            headers={"Cache-Control": "private, no-store"},
            background=BackgroundTask(workspace.cleanup),
        )
    except Exception:  # noqa: BLE001 -- remove temporary exports and hide storage exception details
        workspace.cleanup()
        raise HTTPException(
            400,
            "Unable to export this Protocol package; check its source and format compatibility.",
        ) from None


@router.get("/{id}/package_files")
async def get_package_files(
    id: UUID,
    filename: str,
    current_user: OptionalCurrentUser,
    db_session: DBSession,
    version: str | None = None,
):
    protocol = await Protocol.find(db_session, id=id)
    if protocol is None:
        raise HTTPException(status_code=404, detail="Protocol not found")
    project = await Project.find(db_session, id=protocol.project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    await check_user_permission(
        db_session,
        project=project,
        user=current_user,
        action="read_protocol",
        protocol=protocol,
    )
    if version is None:
        version = protocol.latest_version
    protocol_version = await ProtocolVersion.find_by(
        db_session,
        [
            ProtocolVersion.protocol_id == id,
            ProtocolVersion.version == version,
        ],
    )
    if protocol_version is None:
        raise HTTPException(
            status_code=404, detail=f"Protocol version: #{version} not found"
        )
    filename = re.sub(r"^(\/|\.\/)", "", filename)
    try:
        checked_path(filename)
    except ValueError:
        raise HTTPException(404, "static file not found") from None
    manifest = protocol_version.source_manifest
    if not manifest or manifest["project"] != str(project.id):
        raise HTTPException(503, "Protocol source unavailable")
    entry = manifest["files"].get(filename)
    if not entry:
        raise HTTPException(404, "static file not found")
    object_key = blob_key(project.id, entry["sha256"])
    return {"url": await file_local_url(object_key), "filename": filename}
