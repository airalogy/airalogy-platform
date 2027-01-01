import hashlib
import os
import tempfile
import uuid
from datetime import datetime, timedelta
from io import StringIO
from pathlib import Path
from typing import Any, Dict, Literal

from airalogy.archive import ArchiveError, unpack_archive, validate_archive
from airalogy.record.hash import get_data_sha1
from dotenv import dotenv_values
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile,
)
from pydantic import BaseModel, Field
from sqlalchemy import and_, cast, distinct, func, select, update
from sqlalchemy.dialects.postgresql import JSONB

from app.services.display_names import visible_name, visible_name_for
from app.config import config
from app.database import DBSession
from app.libs.protocol_agent import prepare_protocol_package, protocol_exec
from app.models.lab import Lab
from app.models.project import Project, ProjectRole, ProjectType
from app.models.protocol import Protocol
from app.models.protocol_version import ProtocolVersion
from app.models.record import Record, RecordImportReceipt
from app.models.user import User
from app.routers.aira_imports import AiraArchiveImporter
from app.routers.permission import check_user_permission, conceal_read_denial
from app.routers.utils import UUID
from app.services.resource_bindings import (
    ResourceBindingError,
    extract_resource_bindings,
)
from app.services.resource_inventory import (
    InventoryError,
    commit_record_resources,
)
from app.services.record_imports import (
    MAX_IMPORT_BYTES,
    format_errors,
    import_fields,
    prepare_tabular,
    preview_fingerprint,
    sign_preview,
    template_csv,
    verify_preview,
)

from .depends import CurrentUser, OptionalCurrentUser, guest_endpoint

router = APIRouter(
    prefix="/protocols/{protocol_id}/records",
    tags=["records"],
)

def build_record_search_document():
    return func.record_search_document(
        cast(Record.data, JSONB),
        Record.report,
    )


def build_record_keyword_condition(q: str | None):
    if q is None:
        return None

    keywords = q.split()
    if not keywords:
        return None

    search_document = build_record_search_document()
    return and_(
        *(
            search_document.ilike(
                f"%{escape_like_pattern(keyword)}%",
                escape="\\",
            )
            for keyword in keywords
        )
    )


def escape_like_pattern(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace("%", "\\%")
        .replace("_", "\\_")
    )


class VarAssignParams(BaseModel):
    protocol_version: str | None = Field(default=None, max_length=128)
    var_name: str
    dependent_data: dict[str, Any]


@router.post("/var_assign")
async def protocol_var_assign(
    protocol_id: UUID,
    data: VarAssignParams,
    db_session: DBSession,
    current_user: CurrentUser,
):
    protocol = await Protocol.find(db_session, id=protocol_id)

    project = await Project.find(db_session, id=protocol.project_id)
    lab = await Lab.find(db_session, id=project.lab_id)
    await check_user_permission(
        db_session,
        project=project,
        user=current_user,
        action="exec_assigner",
    )
    protocol_version = await ProtocolVersion.find_by(
        db_session,
        [
            ProtocolVersion.protocol_id == protocol_id,
            ProtocolVersion.version == (data.protocol_version or protocol.latest_version),
        ],
    )
    if protocol_version is None:
        raise HTTPException(status_code=400, detail="Protocol package not found")

    protocol.lab_uid = lab.uid
    protocol.project_uid = project.uid

    if (protocol_version.assigners or {}).get(data.var_name, {}).get("runtime") == "client":
        raise HTTPException(400, "This field uses a client Assigner. Calculate it in the recorder; API/CSV imports must supply its value.")

    env_vars = {}
    if protocol.env_vars is not None:
        env_vars = dotenv_values(stream=StringIO(protocol.env_vars))
    env_vars.update(
        {
            "AIRALOGY_ENDPOINT": config.AIRALOGY_ENDPOINT,
            "AIRALOGY_API_KEY": current_user.api_key,
            "AIRALOGY_PROTOCOL_ID": f"airalogy.id.protocol.{protocol.id}",
        }
    )

    assign_params = data.model_dump(exclude={"protocol_version"})
    assign_params.update({"env_vars": env_vars})
    await prepare_protocol_package(protocol_version)
    res = await protocol_exec(
        "var_assign", protocol_version.package_name, assign_params
    )
    if res["success"] is False:
        raise HTTPException(status_code=400, detail=res["message"])
    return res["data"]


class RecordValidateParams(BaseModel):
    var: Dict[str, Any] | None = None
    protocol_version: str | None = None


@router.post("/validate")
async def protocol_record_validate(
    protocol_id: UUID,
    data: RecordValidateParams,
    db_session: DBSession,
    current_user: CurrentUser,
):
    protocol = await Protocol.find(db_session, id=protocol_id)
    project = await Project.find(db_session, id=protocol.project_id)
    await check_user_permission(
        db_session,
        project=project,
        user=current_user,
        action="create_record",
    )
    protocol_version = await ProtocolVersion.find_by(
        db_session,
        [
            ProtocolVersion.protocol_id == protocol_id,
            ProtocolVersion.version
            == (data.protocol_version or protocol.latest_version),
        ],
    )
    if protocol_version is None:
        raise HTTPException(status_code=400, detail="Protocol package not found")
    await prepare_protocol_package(protocol_version)
    res = await protocol_exec("var_validate", protocol_version.package_name, data.var)
    if res["success"] is False:
        raise HTTPException(status_code=400, detail=res["message"])
    return res["data"]


class RecordQueryParams(BaseModel):
    user_id: UUID | None = None
    protocol_version: str | None = None
    number: int | None = None
    version: int | None = None
    q: str | None = None


@router.get("")
async def get_protocol_records(
    protocol_id: UUID,
    db_session: DBSession,
    current_user: OptionalCurrentUser,
    params=Depends(RecordQueryParams),
    page: int = 1,
    page_size: int = 10,
):
    protocol = await Protocol.find(db_session, id=protocol_id)
    if protocol is None:
        raise HTTPException(status_code=404, detail="Protocol not found")
    project = await Project.find(db_session, id=protocol.project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    user_role = await check_user_permission(
        db_session,
        project=project,
        user=current_user,
        action="read_record",
        protocol=protocol,
    )
    lab: Lab = await Lab.find(db_session, id=project.lab_id)
    protocol.lab_uid = lab.uid
    protocol.project_uid = project.uid

    # some roles can only read their own records
    if (
        current_user is not None
        and project.type == ProjectType.PRIVATE
        and user_role == ProjectRole.RECORDER
    ):
        params.user_id = current_user.id
    if (
        current_user is not None
        and project.type == ProjectType.PUBLIC
        and user_role
        in [
            ProjectRole.RECORDER_SELF_ONLY,
            ProjectRole.EXPLORER_SELF_ONLY,
        ]
    ):
        params.user_id = current_user.id

    payload = params.model_dump(exclude_none=True, exclude={"q"})
    conditions = Record.conditions_from_dict(payload)
    conditions.append(Record.protocol_id == protocol_id)
    conditions.append(Record.deleted_at.is_(None))
    keyword_condition = build_record_keyword_condition(params.q)
    if keyword_condition is not None:
        conditions.append(keyword_condition)
    count_query = (
        select(func.count(distinct(Record.id))).select_from(Record).where(*conditions)
    )
    total_count = await db_session.scalar(count_query)

    sub_query = (
        select(
            Record,
            func.row_number()
            .over(
                partition_by=Record.id,
                order_by=Record.version.desc(),
            )
            .label("row_number"),
        )
        .where(*conditions)
        .subquery()
    )

    query = (
        select(
            sub_query,
            User.username.label("username"),
            visible_name(project.lab_id, current_user).label("submitter_name"),
        )
        .join(User, User.id == sub_query.c.user_id)
        .where(sub_query.c.row_number == 1)
        .order_by(sub_query.c.number.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )

    result = (await db_session.execute(query)).all()
    records = []

    for row in result:
        row_dict = row._asdict()
        row_dict.pop("row_number")
        username = row_dict.pop("username")
        submitter_name = row_dict.pop("submitter_name")
        record = Record(**row_dict)
        if record.version > 1:
            init_record = await Record.find_by(
                db_session,
                [
                    Record.id == record.id,
                    Record.version == 1,
                ],
            )
        else:
            init_record = record
        records.append(
            {
                "airalogy_record_id": record.airalogy_id,
                "record_id": record.id,
                "record_version": record.version,
                "metadata": {
                    "airalogy_protocol_id": protocol.airalogy_id,
                    "protocol_id": protocol.uid,
                    "protocol_uuid": record.protocol_id,
                    "protocol_version": record.protocol_version,
                    "record_current_version_submission_time": record.created_at,
                    "record_current_version_submission_user_id": username,
                    "record_current_version_submission_name": submitter_name,
                    "record_initial_version_submission_time": init_record.created_at,
                    "record_initial_version_submission_user_id": username,
                    "lab_id": lab.uid,
                    "project_id": project.uid,
                    "record_num": record.number,
                    "sha1": record.hash,
                },
                "data": record.data,
            }
        )

    return {
        "records": records,
        "total_count": total_count,
    }


class RecordCreateParams(BaseModel):
    protocol_version: str | None = Field(default=None, max_length=128)
    project_work_id: UUID | None = None
    work_draft_key: str | None = Field(default=None, min_length=1, max_length=128)
    step: Dict[str, Any]
    var: Dict[str, Any]
    check: Dict[str, Any]
    report: str
    revision_reason: str = ""
    expected_version: int | None = None
    quiz: dict[str, Any] | None = None
    simulated_fields: list[str] | None = Field(default=None, max_length=1024)

    def record_data(self, previous: dict | None = None, *, protocol_fields: dict | None = None) -> dict:
        data = {"step": self.step, "var": self.var, "check": self.check}
        quiz = self.quiz if self.quiz is not None else (previous or {}).get("quiz")
        if quiz:
            data["quiz"] = quiz
            if self.quiz is not None and protocol_fields is not None:
                from airalogy.record.validator import validate_record_quiz_answers

                valid, errors = validate_record_quiz_answers(
                    {"data": data}, protocol_fields.get("quizzes") or protocol_fields.get("quiz") or [],
                    require_complete=False,
                )
                if not valid:
                    raise HTTPException(422, detail={"errors": [{"loc": ["quiz"], "msg": msg} for msg in errors]})
        fields = self.simulated_fields
        if fields is None and previous:
            fields = [
                key for key in previous.get("simulated_fields", [])
                if key in self.var and self.var[key] == previous["var"].get(key)
            ]
        if fields:
            if any(key not in self.var for key in fields):
                raise HTTPException(422, "Simulated fields must refer to submitted variables")
            data["simulated_fields"] = sorted(set(fields))
        return data


def _serialize_import_errors(errors: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "row_number": error.get("row_number"),
            "column": error.get("column"),
            "message": error.get("message") or "Invalid row data",
            "code": error.get("code"),
            "line_number": error.get("line_number"),
        }
        for error in errors
    ]


def _raise_import_errors(errors: list[dict[str, Any]]):
    raise HTTPException(
        status_code=400,
        detail={
            "message": "Record import failed",
            "errors": _serialize_import_errors(errors),
        },
    )


def _record_data_from_imported_record(
    imported_record: dict[str, Any],
    protocol_version: ProtocolVersion,
) -> dict[str, Any]:
    data = imported_record.get("data")
    if not isinstance(data, dict):
        data = {}

    data.setdefault("step", {})
    data.setdefault("var", {})
    data.setdefault("check", {})

    for key, schema in protocol_version.json_schema["vars"]["properties"].items():
        if schema.get("airalogy_type") == "IgnoreStr":
            data["var"][key] = ""

    return data


async def _import_context(protocol_id, db_session, current_user):
    protocol = await Protocol.find(db_session, id=protocol_id)
    if protocol is None:
        raise HTTPException(status_code=404, detail="Protocol not found")

    project = await Project.find(db_session, id=protocol.project_id)
    await check_user_permission(
        db_session,
        project=project,
        user=current_user,
        action="create_record",
        protocol=protocol,
    )

    protocol_version = await ProtocolVersion.find_by(
        db_session,
        [
            ProtocolVersion.protocol_id == protocol_id,
            ProtocolVersion.version == protocol.latest_version,
        ],
    )
    if protocol_version is None:
        raise HTTPException(status_code=400, detail="Protocol package not found")
    return protocol, project, protocol_version


@router.get("/import-template")
async def get_record_import_template(protocol_id: UUID, db_session: DBSession, current_user: CurrentUser):
    protocol, _, version = await _import_context(protocol_id, db_session, current_user)
    return {
        "protocol_name": protocol.name, "protocol_version": version.version,
        "fields": import_fields(version.json_schema), "csv": template_csv(version.json_schema),
    }


@router.post("/import")
async def import_protocol_records(
    protocol_id: UUID,
    db_session: DBSession,
    current_user: CurrentUser,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    input_format: Literal["auto", "csv", "tsv", "json", "jsonl", "aira"] = Form("auto"),
    allow_extra_var_fields: bool = Form(False),
    require_complete_quiz: bool = Form(False),
    include_template_defaults: bool = Form(True),
    preview: bool = Form(False),
    preview_token: str = Form(""),
):
    return await import_records_transaction(
        protocol_id, db_session, current_user, background_tasks, file,
        input_format, allow_extra_var_fields, require_complete_quiz,
        include_template_defaults, preview, preview_token,
    )


async def import_records_transaction(
    protocol_id, db_session, current_user, background_tasks, file,
    input_format="auto", allow_extra_var_fields=False, require_complete_quiz=False,
    include_template_defaults=True, preview=False, preview_token="", *, commit=True,
    executor_credentials=True, validate_imported=None,
):
    protocol, project, protocol_version = await _import_context(protocol_id, db_session, current_user)

    suffix = Path(file.filename or "").suffix.lower()
    if input_format == "aira" or suffix == ".aira":
        if preview or preview_token:
            await file.close()
            raise HTTPException(status_code=400, detail="Archive preview is not supported")
        lab = await Lab.find(db_session, id=project.lab_id)
        with tempfile.TemporaryDirectory(prefix="aira_record_import_") as tmp_dir_name:
            tmp_dir = Path(tmp_dir_name)
            archive_path = tmp_dir / "upload.aira"
            try:
                with archive_path.open("wb") as target:
                    while chunk := await file.read(1024 * 1024):
                        target.write(chunk)
            finally:
                await file.close()

            is_valid, issues = validate_archive(archive_path)
            if not is_valid:
                raise HTTPException(
                    status_code=400,
                    detail={"message": "Invalid .aira archive", "errors": issues},
                )

            try:
                unpack_dir, manifest = unpack_archive(
                    archive_path,
                    tmp_dir / "unpacked",
                    force=True,
                )
            except ArchiveError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc

            importer = AiraArchiveImporter(
                db_session=db_session,
                project=project,
                lab=lab,
                user=current_user,
                background_tasks=background_tasks,
            )
            result = await importer.import_record_archive_to_protocol(
                unpack_dir=unpack_dir,
                manifest=manifest,
                protocol=protocol,
                protocol_version=protocol_version,
            )

        if commit:
            await db_session.commit()
        return {
            "imported_count": result["imported_record_count"],
            "record_ids": [record["id"] for record in result["records"]],
            "files": result["files"],
        }

    resolved_format = input_format if input_format != "auto" else suffix.lstrip(".")
    content = bytearray()
    try:
        while chunk := await file.read(1024 * 1024):
            content.extend(chunk)
            if len(content) > MAX_IMPORT_BYTES:
                raise HTTPException(status_code=413, detail={"errors": [{"code": "file_too_large"}]})
    finally:
        await file.close()
    options = dict(
        input_format=resolved_format, allow_extra_var_fields=allow_extra_var_fields,
        require_complete_quiz=require_complete_quiz,
        include_template_defaults=include_template_defaults,
    )
    digest = preview_fingerprint(content, options, protocol_version, current_user.id)
    token_hash = None
    if not preview and preview_token:
        if not verify_preview(preview_token, digest, config.SECRET_KEY):
            raise HTTPException(status_code=409, detail={"errors": [{"code": "stale_preview"}]})
        token_hash = hashlib.sha256(preview_token.encode()).hexdigest()
        # Serialize only confirmations of this preview, including requests on other workers.
        lock_key = int.from_bytes(bytes.fromhex(token_hash[:16]), signed=True, byteorder="big")
        await db_session.execute(select(func.pg_advisory_xact_lock(lock_key)))
        receipt = await db_session.get(RecordImportReceipt, token_hash)
        if receipt:
            return {"imported_count": len(receipt.record_ids), "record_ids": receipt.record_ids}
    tabular = None
    prepared = bytes(content)
    summary = dict(
        protocol_name=protocol.name, protocol_version=protocol_version.version,
        fields=import_fields(protocol_version.json_schema), row_count=None,
        valid_count=0, errors=[], preview_token=None,
    )
    if resolved_format in {"csv", "tsv"}:
        tabular = prepare_tabular(prepared, resolved_format, protocol_version.json_schema)
        summary["row_count"] = tabular["row_count"]
        if tabular["errors"]:
            summary["errors"] = tabular["errors"]
            # Continue through model validation when the structure is valid, so all
            # missing/type/range issues are visible together with spreadsheet errors.
            if not tabular["content"]:
                if preview:
                    return summary
                _raise_import_errors(tabular["errors"])
        prepared = tabular["content"]

    await prepare_protocol_package(protocol_version)

    package_dir = Path(config.PROTOCOL_DIR) / protocol_version.package_name
    if not package_dir.is_dir():
        raise HTTPException(status_code=400, detail="Protocol package not found")

    env_vars = {}
    if executor_credentials and protocol.env_vars is not None:
        env_vars = dotenv_values(stream=StringIO(protocol.env_vars))
    env_vars.update(
        {
            "AIRALOGY_ENDPOINT": config.AIRALOGY_ENDPOINT,
            "AIRALOGY_API_KEY": current_user.api_key if executor_credentials else "",
            "AIRALOGY_PROTOCOL_ID": f"airalogy.id.protocol.{protocol.id}",
        }
    )

    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=package_dir,
            prefix="record_import_",
            suffix=suffix,
            delete=False,
        ) as tmp_file:
            tmp_path = tmp_file.name
            tmp_file.write(prepared)

        input_filename = os.path.basename(tmp_path)
        res = await protocol_exec(
            "import_records",
            protocol_version.package_name,
            {
                "input_filename": input_filename,
                "input_format": resolved_format,
                "allow_extra_var_fields": allow_extra_var_fields,
                "require_complete_quiz": require_complete_quiz,
                "include_template_defaults": include_template_defaults,
                "env_vars": env_vars,
            },
        )
    finally:
        await file.close()
        if tmp_path is not None and os.path.exists(tmp_path):
            os.remove(tmp_path)

    if res["success"] is False:
        raise HTTPException(status_code=400, detail=res["message"])

    import_data = res["data"]
    line_numbers = tabular["line_numbers"] if tabular else []
    import_errors = summary["errors"] + format_errors(import_data.get("errors") or [], line_numbers)
    if import_errors:
        if preview:
            summary["errors"] = import_errors
            summary["valid_count"] = len(import_data.get("records") or [])
            return summary
        _raise_import_errors(import_errors)

    imported_records = import_data.get("records") or []
    if not imported_records:
        raise HTTPException(status_code=400, detail={"errors": [{"code": "empty_file"}]})

    normalized_record_ids: list[uuid.UUID] = []
    validation_errors: list[dict[str, Any]] = []
    seen_record_ids: dict[uuid.UUID, int] = {}

    for row_number, imported_record in enumerate(imported_records, start=1):
        record_version = imported_record.get("record_version", 1)
        if record_version != 1:
            validation_errors.append(
                {
                    "row_number": row_number,
                    "column": "record_version",
                    "message": "Bulk upload only supports new records with record_version 1.",
                }
            )

        try:
            record_id = uuid.UUID(str(imported_record.get("record_id")))
        except (TypeError, ValueError):
            validation_errors.append(
                {
                    "row_number": row_number,
                    "column": "record_id",
                    "message": "record_id must be a valid UUID.",
                }
            )
            continue

        if record_id in seen_record_ids:
            validation_errors.append(
                {
                    "row_number": row_number,
                    "column": "record_id",
                    "message": f"Duplicate record_id also appears in row {seen_record_ids[record_id]}.",
                }
            )
            continue

        seen_record_ids[record_id] = row_number
        normalized_record_ids.append(record_id)

    if normalized_record_ids:
        existing_record_ids = (
            await db_session.scalars(
                select(Record.id).where(Record.id.in_(normalized_record_ids))
            )
        ).all()
        for existing_id in existing_record_ids:
            validation_errors.append(
                {
                    "row_number": seen_record_ids.get(existing_id),
                    "column": "record_id",
                    "message": "record_id already exists.",
                }
            )

    if validation_errors:
        if preview:
            summary["errors"] = format_errors(validation_errors, line_numbers)
            return summary
        _raise_import_errors(validation_errors)

    if validate_imported is not None:
        validate_imported(imported_records)

    from app.services.workflow_files import authorize_record_files
    for imported_record in imported_records:
        data = _record_data_from_imported_record(imported_record, protocol_version)
        await authorize_record_files(db_session, data, current_user)
        # Parse resource declarations without consuming or reserving inventory.
        try:
            extract_resource_bindings(protocol_version.fields or {}, data)
        except ResourceBindingError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
    if preview:
        summary.update(
            valid_count=len(imported_records), row_count=len(imported_records),
            preview_token=sign_preview(digest, config.SECRET_KEY),
        )
        return summary

    latest_number = await db_session.scalar(
        select(func.max(Record.number)).where(Record.protocol_id == protocol_id)
    )
    next_number = (latest_number or 0) + 1

    created_records: list[Record] = []
    for offset, imported_record in enumerate(imported_records):
        data = _record_data_from_imported_record(imported_record, protocol_version)
        from app.services.workflow_files import authorize_record_files
        await authorize_record_files(db_session, data, current_user)
        record = Record(
            id=normalized_record_ids[offset],
            protocol_id=protocol_id,
            protocol_version=protocol_version.version,
            user_id=current_user.id,
            data=data,
            report="",
            number=next_number + offset,
            version=1,
            hash=get_data_sha1({"data": data}),
            revision_kind="import",
        )
        db_session.add(record)
        created_records.append(record)

    await db_session.flush()
    try:
        for record in created_records:
            bindings = extract_resource_bindings(
                protocol_version.fields or {}, record.data
            )
            await commit_record_resources(
                db_session,
                lab_id=project.lab_id,
                record=record,
                actor_user_id=current_user.id,
                bindings=bindings,
            )
        if token_hash:
            db_session.add(RecordImportReceipt(
                token_hash=token_hash,
                protocol_id=protocol_id,
                user_id=current_user.id,
                file_sha256=hashlib.sha256(content).hexdigest(),
                record_ids=[str(record.id) for record in created_records],
            ))
        if commit:
            await db_session.commit()
    except (ResourceBindingError, InventoryError) as error:
        await db_session.rollback()
        raise HTTPException(status_code=400, detail=str(error)) from error
    return {
        "imported_count": len(created_records),
        "record_ids": [str(record.id) for record in created_records],
    }


@router.post("")
@guest_endpoint
async def create_protocol_record(
    protocol_id: UUID,
    params: RecordCreateParams,
    current_user: CurrentUser,
    db_session: DBSession,
):
    protocol = await Protocol.find(db_session, id=protocol_id)
    if protocol is None:
        raise HTTPException(404, "Protocol not found")
    project = await Project.find(db_session, id=protocol.project_id)
    await check_user_permission(
        db_session,
        project=project,
        user=current_user,
        action="create_record",
        protocol=protocol,
    )

    from app.services.workflow_files import authorize_record_files
    await authorize_record_files(db_session, params.model_dump(), current_user)

    from app.models.project_work import PlannedRecord
    from app.services.knowledge import canonical_digest
    from app.services.project_work import work_context

    version = params.protocol_version or protocol.latest_version
    if params.project_work_id is not None:
        if not params.work_draft_key or not params.protocol_version:
            raise HTTPException(422, "A planned execution needs a draft key and protocol version")
        task, detail, work_project = await work_context(db_session, current_user, params.project_work_id, write=True)
        if project.id != work_project.id:
            raise HTTPException(404, "Work unavailable in this project")
        digest = canonical_digest(params.model_dump(mode="json"))
        prior = await db_session.get(PlannedRecord, (task.id, current_user.id, params.work_draft_key))
        if prior:
            if prior.digest != digest:
                raise HTTPException(409, "This execution was already submitted with different content")
            existing = await db_session.get(Record, (prior.record_id, 1))
            if not existing or existing.deleted_at or existing.protocol_id != protocol_id:
                raise HTTPException(404, "Record unavailable")
            await check_user_permission(db_session, project, current_user, "read_record", protocol=protocol, record=existing)
            return existing
        plan = detail.planned_protocol or {}
        if plan.get("id") != str(protocol_id) or plan.get("version") != version:
            raise HTTPException(409, "The planned protocol has changed. Reopen the work item")
    # Allocate the next protocol-wide Record number while holding its parent lock.
    await db_session.execute(select(Protocol.id).where(Protocol.id == protocol_id).with_for_update())
    protocol_version = await ProtocolVersion.find_by(
        db_session,
        [
            ProtocolVersion.protocol_id == protocol_id,
            ProtocolVersion.version == version,
        ],
    )
    if protocol_version is None:
        raise HTTPException(status_code=400, detail="Protocol package not found")
    await prepare_protocol_package(protocol_version)
    res = await protocol_exec("var_validate", protocol_version.package_name, params.var)
    if res["success"] is False:
        raise HTTPException(status_code=400, detail=res["message"])
    data = res["data"]
    if data.get("errors") is not None:
        raise HTTPException(
            status_code=400,
            detail={"message": "validate error", "errors": data["errors"]},
        )
    last_records = await Record.all(
        db_session,
        [Record.protocol_id == protocol_id],
        page=1,
        page_size=1,
        order_by=Record.created_at.desc(),
    )

    number = last_records[0].number + 1 if len(last_records) > 0 else 1
    data = params.record_data(protocol_fields=protocol_version.fields or {})
    # set ignore str to empty string
    for k, v in protocol_version.json_schema["vars"]["properties"].items():
        if v.get("airalogy_type") == "IgnoreStr":
            data["var"][k] = ""

    record = Record(
        id=uuid.uuid4(),
        protocol_id=protocol_id,
        protocol_version=protocol_version.version,
        user_id=current_user.id,
        data=data,
        report=params.report,
        number=number,
        version=1,
        hash=get_data_sha1({"data": data}),
        revision_kind="initial",
    )
    db_session.add(record)
    await db_session.flush()
    if params.project_work_id:
        db_session.add(PlannedRecord(task_id=task.id, user_id=current_user.id, draft_key=params.work_draft_key, record_id=record.id, record_version=record.version, digest=digest))
    try:
        bindings = extract_resource_bindings(protocol_version.fields or {}, data)
        if getattr(current_user, "project_guest", False) and bindings:
            raise HTTPException(403, "Inventory operations require organization membership")
        await commit_record_resources(
            db_session,
            lab_id=project.lab_id,
            record=record,
            actor_user_id=current_user.id,
            bindings=bindings,
        )
        await db_session.commit()
    except (ResourceBindingError, InventoryError) as error:
        await db_session.rollback()
        raise HTTPException(status_code=400, detail=str(error)) from error
    return record


@router.put("/{id}")
async def update_protocol_record(
    protocol_id: UUID,
    id: UUID,
    params: RecordCreateParams,
    current_user: CurrentUser,
    db_session: DBSession,
):
    return await revise_record_transaction(protocol_id, id, params, current_user, db_session)


async def revise_record_transaction(protocol_id, id, params, current_user, db_session, *, commit=True):
    if not params.revision_reason.strip():
        raise HTTPException(
            status_code=422,
            detail="A correction revision requires a reason",
        )
    # Serialize revision writers on the stable parent, not a changing latest row.
    await db_session.execute(select(Protocol.id).where(Protocol.id == protocol_id).with_for_update())
    _stmt = (
        select(Record)
        .where(Record.id == id, Record.protocol_id == protocol_id)
        .order_by(Record.version.desc())
        .with_for_update()
        .execution_options(populate_existing=True)
        .limit(1)
    )
    record = (await db_session.execute(_stmt)).scalar()
    if record is None:
        raise HTTPException(status_code=404, detail="Record not found")
    if params.expected_version is not None and record.version != params.expected_version:
        raise HTTPException(status_code=409, detail="Record changed; read the latest version and preview again")
    if record.deleted_at is not None:
        raise HTTPException(status_code=409, detail="Record was deleted; it cannot be revised")
    if record.user_id != current_user.id:
        raise HTTPException(status_code=400, detail="Permission denied")
    protocol = await Protocol.find(db_session, id=protocol_id)
    project = await Project.find(db_session, id=protocol.project_id)
    await check_user_permission(
        db_session,
        project=project,
        user=current_user,
        action="create_record",
        protocol=protocol,
        record=record,
    )

    protocol_version = await ProtocolVersion.find_by(
        db_session,
        [
            ProtocolVersion.protocol_id == protocol_id,
            ProtocolVersion.version == record.protocol_version,
        ],
    )
    if protocol_version is None:
        raise HTTPException(status_code=400, detail="Protocol package not found")
    await prepare_protocol_package(protocol_version)
    res = await protocol_exec("var_validate", protocol_version.package_name, params.var)
    if res["success"] is False:
        raise HTTPException(status_code=400, detail=res["message"])
    data = res["data"]
    if data.get("errors") is not None:
        raise HTTPException(
            status_code=400,
            detail={"message": "validate error", "errors": data["errors"]},
        )

    data = params.record_data(record.data, protocol_fields=protocol_version.fields or {})
    # set ignore str to empty string
    for k, v in protocol_version.json_schema["vars"]["properties"].items():
        if v.get("airalogy_type") == "IgnoreStr":
            data["var"][k] = ""

    from app.services.workflow_files import authorize_record_files
    await authorize_record_files(db_session, params.model_dump(), current_user)
    new_record = Record(
        id=record.id,
        protocol_id=protocol_id,
        protocol_version=protocol_version.version,
        user_id=current_user.id,
        data=data,
        report=params.report,
        number=record.number,
        version=record.version + 1,
        hash=get_data_sha1({"data": data}),
        revision_kind="correction",
        revision_reason=params.revision_reason.strip(),
        source_protocol_version=record.protocol_version,
    )
    db_session.add(new_record)
    await db_session.flush()
    try:
        bindings = extract_resource_bindings(protocol_version.fields or {}, data)
        await commit_record_resources(
            db_session,
            lab_id=project.lab_id,
            record=new_record,
            actor_user_id=current_user.id,
            bindings=bindings,
            apply_inventory=False,
        )
        if commit:
            await db_session.commit()
    except (ResourceBindingError, InventoryError) as error:
        await db_session.rollback()
        raise HTTPException(status_code=400, detail=str(error)) from error
    return new_record


@router.get("/{id}")
async def get_record(
    protocol_id: UUID,
    id: UUID,
    version: int,
    db_session: DBSession,
    current_user: OptionalCurrentUser,
):
    record = await Record.find_by(
        db_session,
        [
            Record.id == id,
            Record.protocol_id == protocol_id,
            Record.version == version,
        ],
    )
    if record is None or record.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Record not found")
    protocol = await Protocol.find_by(db_session, [Protocol.id == record.protocol_id])
    if protocol is None or protocol.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Record not found")
    project = await Project.find_by(db_session, [Project.id == protocol.project_id])
    if project is None or project.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Record not found")
    with conceal_read_denial("Record"):
        await check_user_permission(
            db_session,
            project=project,
            user=current_user,
            action="read_record",
            protocol=protocol,
            record=record,
        )

    if record.version > 1:
        init_record = await Record.find_by(
            db_session,
            [
                Record.id == record.id,
                Record.version == 1,
            ],
        )
    else:
        init_record = record
    user = await User.find(db_session, id=record.user_id)
    project: Project = await Project.find(db_session, id=protocol.project_id)
    lab: Lab = await Lab.find(db_session, id=project.lab_id)
    protocol.lab_uid = lab.uid
    protocol.project_uid = project.uid
    return {
        "airalogy_record_id": record.airalogy_id,
        "record_id": record.id,
        "record_version": record.version,
        "metadata": {
            "airalogy_protocol_id": protocol.airalogy_id,
            "protocol_id": protocol.uid,
            "protocol_uuid": record.protocol_id,
            "protocol_version": record.protocol_version,
            "revision_kind": record.revision_kind,
            "revision_reason": record.revision_reason,
            "source_protocol_version": record.source_protocol_version,
            "migration_run_id": record.migration_run_id,
            "record_current_version_submission_time": record.created_at,
            "record_current_version_submission_user_id": user.username,
            "record_current_version_submission_name": await visible_name_for(
                db_session, project.lab_id, user, current_user
            ),
            "record_initial_version_submission_time": init_record.created_at,
            "record_initial_version_submission_user_id": user.username,
            "lab_id": lab.uid,
            "project_id": project.uid,
            "record_num": record.number,
            "sha1": record.hash,
        },
        "data": record.data,
    }


@router.delete("/{id}")
async def delete_protocol_record(
    protocol_id: UUID,
    id: UUID,
    version: int,
    db_session: DBSession,
    current_user: CurrentUser,
):
    # 查找要删除的记录
    record = await Record.find_by(
        db_session,
        [
            Record.id == id,
            Record.protocol_id == protocol_id,
            Record.version == version,
        ],
    )
    if record is None:
        raise HTTPException(status_code=404, detail="Record not found")

    # 获取协议和项目信息进行权限检查
    protocol = await Protocol.find(db_session, id=record.protocol_id)
    project = await Project.find(db_session, id=protocol.project_id)

    # 检查删除记录的权限
    user_role = await check_user_permission(
        db_session,
        project=project,
        user=current_user,
        action="delete_record",
        protocol=protocol,
        record=record,
    )

    # 不允许删除存在更新记录之前的记录（必须先删最新的）
    latest_number = await db_session.scalar(
        select(func.max(Record.number)).where(
            Record.protocol_id == protocol_id,
            Record.deleted_at.is_(None),
        )
    )
    if (
        latest_number is not None
        and record.number is not None
        and record.number < latest_number
    ):
        raise HTTPException(
            status_code=400,
            detail="存在更新的记录，请先删除最新记录。",
        )

    # 非管理员受安全缓冲期限制
    grace_days = config.RECORD_DELETE_GRACE_DAYS
    if grace_days and grace_days > 0 and user_role > ProjectRole.MANAGER:
        if record.created_at and datetime.now() - record.created_at > timedelta(
            days=grace_days
        ):
            raise HTTPException(
                status_code=400,
                detail=f"记录已超过 {grace_days} 天，无法删除。",
            )

    # 执行删除操作
    update_stmt = (
        update(Record)
        .where(
            Record.id == id,
            Record.protocol_id == protocol_id,
            Record.version == version,
        )
        .values(deleted_at=datetime.now())
    )
    await db_session.execute(update_stmt)
    await db_session.commit()

    return {"message": "success"}
