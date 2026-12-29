"""Project history is personal, bounded, and reauthorized on every replay."""

import asyncio
import os
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from app.config import config
from app.models.pinned_item import PinnedItem, PinnedResourceType
from app.models.project import Project, ProjectType, ProjectUser
from app.models.project_visit import ProjectVisit
from app.models.protocol import Protocol
from app.models.research_log import ResearchLogEntry
from app.routers import research_documents as documents
from app.routers import workspace as api
from app.routers.pinned_items import get_pinned_items
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import delete, func, select, update

from tests.test_record_analysis_postgres import add_record, database, seed_analysis

pytestmark = pytest.mark.skipif(
    not os.getenv("RESOURCE_TEST_DATABASE_URL"),
    reason="Isolated migrated PostgreSQL required",
)


@pytest.fixture(params=["flat", "structured"])
def permission_mode(request, monkeypatch):
    monkeypatch.setattr(config, "LAB_STRUCTURE_MODE", request.param)


async def visit(sessions, user, **data):
    async with sessions() as db:
        return await api.capture_project_visit(
            api.ProjectVisitRequest(**data), user, db
        )


async def recent(sessions, user):
    async with sessions() as db:
        return (await api.recent_projects(user, db))["items"]


def test_workspace_actor_history_upsert_canonical_routes_and_no_read_side_effects(
    permission_mode,
):
    async def exercise():
        async with database() as sessions:
            s = await seed_analysis(sessions)
            args = {
                "project_id": s.project.id,
                "kind": "protocol",
                "protocol_uid": s.protocol.uid,
            }
            await asyncio.gather(
                *(visit(sessions, s.recorder, **args) for _ in range(4))
            )
            items = await recent(sessions, s.recorder)
            assert len(items) == 1
            assert items[0]["target"]["route"] == {
                "name": "protocol-detail",
                "params": {
                    "labUid": s.lab.uid,
                    "projectUid": s.project.uid,
                    "protocolUid": s.protocol.uid,
                },
            }
            timestamp = items[0]["visited_at"]
            assert await recent(sessions, s.owner) == []
            async with sessions() as db:
                await db.execute(
                    update(Project)
                    .where(Project.id == s.project.id)
                    .values(name="Synthetic renamed project")
                )
                await db.commit()
                stored = (
                    await db.scalars(
                        select(ProjectVisit).where(
                            ProjectVisit.user_id == s.recorder.id
                        )
                    )
                ).all()
                assert len(stored) == 1
                assert set(stored[0].target) == {
                    "kind",
                    "section",
                    "project_id",
                    "protocol_uid",
                }
            renamed = (await recent(sessions, s.recorder))[0]
            assert renamed["name"] == "Synthetic renamed project"
            assert renamed["visited_at"] == timestamp
            with pytest.raises(HTTPException):
                await visit(sessions, s.outsider, **args)
            assert await recent(sessions, s.outsider) == []
            await visit(sessions, s.recorder, project_id=s.project.id, section="literature")
            literature = (await recent(sessions, s.recorder))[0]["target"]
            assert literature["route"]["name"] == "project-literature"
            with pytest.raises(HTTPException):
                await visit(sessions, s.outsider, project_id=s.project.id, section="literature")
            with pytest.raises(ValidationError):
                api.ProjectVisitRequest(
                    **args, user_id=s.owner.id, url="https://example.test"
                )
            async with sessions() as db:
                await db.execute(
                    delete(ProjectUser).where(
                        ProjectUser.project_id == s.project.id,
                        ProjectUser.user_id == s.recorder.id,
                    )
                )
                await db.commit()
            assert await recent(sessions, s.recorder) == []

    asyncio.run(exercise())


def test_workspace_document_scope_deleted_target_and_public_project_privacy(
    permission_mode,
):
    async def exercise():
        async with database() as sessions:
            s = await seed_analysis(sessions, public=True)
            async with sessions() as db:
                personal = await documents.create_document(
                    documents.DocumentCreate(
                        id=uuid4(),
                        scope_type="personal",
                        title="Synthetic private writing",
                    ),
                    s.recorder,
                    db,
                )
                project = await documents.create_document(
                    documents.DocumentCreate(
                        id=uuid4(),
                        scope_type="project",
                        project_id=s.project.id,
                        title="Synthetic project writing",
                    ),
                    s.recorder,
                    db,
                )
            assert await visit(
                sessions, s.recorder, kind="document", resource_id=personal["id"]
            ) == {"recorded": False}
            assert await recent(sessions, s.recorder) == []
            await visit(
                sessions, s.recorder, kind="document", resource_id=project["id"]
            )
            row = (await recent(sessions, s.recorder))[0]
            assert row["target"]["route"]["params"] == {"documentId": project["id"]}
            with pytest.raises(HTTPException):
                await visit(
                    sessions, s.outsider, kind="document", resource_id=project["id"]
                )
            async with sessions() as db:
                await db.execute(
                    delete(ProjectUser).where(
                        ProjectUser.user_id == s.recorder.id,
                        ProjectUser.project_id == s.project.id,
                    )
                )
                await db.commit()
            row = (await recent(sessions, s.recorder))[0]
            assert (
                row["target"] is None
            )  # Public Project survives; private document must not.
            await visit(sessions, s.owner, kind="document", resource_id=project["id"])
            async with sessions() as db:
                await db.execute(
                    update(ResearchLogEntry)
                    .where(ResearchLogEntry.id == UUID(project["id"]))
                    .values(archived_at=datetime.now(UTC))
                )
                await db.commit()
            assert (await recent(sessions, s.owner))[0]["target"] is None

    asyncio.run(exercise())


def test_workspace_record_self_only_and_draft_destinations_recheck_permissions(
    permission_mode,
):
    async def exercise():
        async with database() as sessions:
            s = await seed_analysis(sessions, public=True)
            own = await add_record(sessions, s, 1, author=s.recorder)
            other = await add_record(sessions, s, 2, author=s.owner, number=2)
            data = {
                "project_id": s.project.id,
                "kind": "record",
                "protocol_uid": s.protocol.uid,
                "record_version": 1,
            }
            await visit(sessions, s.recorder, **data, resource_id=own.id)
            assert (await recent(sessions, s.recorder))[0]["target"]["route"]["params"][
                "recordId"
            ] == str(own.id)
            with pytest.raises(HTTPException):
                await visit(sessions, s.recorder, **data, resource_id=other.id)
            async with sessions() as db:
                request = api.DraftDestinationsRequest(
                    protocol_ids=[s.protocol.id, s.protocol.id, uuid4()]
                )
                result = await api.draft_destinations(request, s.recorder, db)
                assert len(result["items"]) == 1
                assert (
                    result["items"][0]["target"]["route"]["name"] == "protocol-detail"
                )
                assert (await api.draft_destinations(request, s.outsider, db))[
                    "items"
                ] == []
            before = (await recent(sessions, s.recorder))[0]
            assert (
                before["target"]["kind"] == "record"
            )  # Draft lookups never alter history.
            async with sessions() as db:
                await db.execute(
                    update(Protocol)
                    .where(Protocol.id == s.protocol.id)
                    .values(deleted_at=datetime.now(UTC).replace(tzinfo=None))
                )
                await db.commit()
                assert (await api.draft_destinations(request, s.recorder, db))[
                    "items"
                ] == []
            assert (await recent(sessions, s.recorder))[0]["target"] is None

    asyncio.run(exercise())


def test_workspace_limit_keeps_pins_and_removes_revoked_pin_metadata(permission_mode):
    async def exercise():
        async with database() as sessions:
            s = await seed_analysis(sessions)
            now = datetime.now(UTC)
            async with sessions() as db:
                pin = PinnedItem(
                    user_id=s.recorder.id,
                    resource_type=PinnedResourceType.PROJECT,
                    resource_id=s.project.id,
                    sort_order=0,
                )
                db.add(pin)
                db.add(
                    PinnedItem(
                        user_id=s.recorder.id,
                        resource_type=PinnedResourceType.PROTOCOL,
                        resource_id=s.protocol.id,
                        sort_order=1,
                    )
                )
                for i in range(51):
                    p = Project(
                        id=uuid4(),
                        lab_id=s.lab.id,
                        uid="synthetic_" + uuid4().hex,
                        name="Synthetic other project",
                        create_user_id=s.owner.id,
                        type=ProjectType.PUBLIC,
                    )
                    db.add(p)
                    await db.flush()
                    db.add(
                        ProjectVisit(
                            user_id=s.recorder.id,
                            project_id=p.id,
                            target={"kind": "project", "project_id": str(p.id)},
                            visited_at=now - timedelta(days=i + 1),
                        )
                    )
                await db.commit()
                last_id = p.id
            await visit(sessions, s.recorder, project_id=last_id)
            async with sessions() as db:
                assert (
                    await db.scalar(
                        select(func.count())
                        .select_from(ProjectVisit)
                        .where(ProjectVisit.user_id == s.recorder.id)
                    )
                    == 50
                )
            rows = await recent(sessions, s.recorder)
            assert rows[0]["id"] == str(s.project.id)
            assert rows[0]["visited_at"] is None
            assert rows[1]["id"] == str(last_id)
            async with sessions() as db:
                assert len((await get_pinned_items(db, s.recorder))["items"]) == 2
                await db.execute(
                    delete(ProjectUser).where(
                        ProjectUser.project_id == s.project.id,
                        ProjectUser.user_id == s.recorder.id,
                    )
                )
                await db.commit()
                assert (await get_pinned_items(db, s.recorder))["items"] == []
            assert not any(
                row["id"] == str(s.project.id)
                for row in await recent(sessions, s.recorder)
            )

    asyncio.run(exercise())


def test_workspace_single_lab_history_stays_inside_configured_lab(monkeypatch):
    monkeypatch.setattr(config, "DEPLOYMENT_MODE", "single_lab")
    monkeypatch.setattr(config, "LAB_STRUCTURE_MODE", "structured")
    monkeypatch.setattr(config, "SINGLE_LAB_UID", "other_configured_lab")

    async def exercise():
        async with database() as sessions:
            scope = await seed_analysis(sessions, public=True)
            with pytest.raises(HTTPException) as denied:
                await visit(sessions, scope.owner, project_id=scope.project.id)
            assert denied.value.status_code == 404
            async with sessions() as db:
                db.add(
                    ProjectVisit(
                        user_id=scope.owner.id,
                        project_id=scope.project.id,
                        target={"project_id": str(scope.project.id)},
                    )
                )
                await db.commit()
            assert await recent(sessions, scope.owner) == []
            # The Project entry and no-history homepage fallback must also enforce
            # the configured workspace, even without a client-side Lab filter.
            from app.routers.users import UserProjectQueryParams, get_user_projects

            async def projects(params):
                async with sessions() as db:
                    return await get_user_projects(
                        user_id=scope.owner.id,
                        current_user=scope.owner,
                        db_session=db,
                        page=1,
                        page_size=10,
                        sorted_by=None,
                        params=params,
                    )

            assert (await projects(UserProjectQueryParams()))["total_count"] == 0
            partial = UserProjectQueryParams(name_contains="aNaLysis")
            assert (await projects(partial))["total_count"] == 0
            assert (await projects(UserProjectQueryParams(lab_uid=scope.lab.uid)))[
                "total_count"
            ] == 0
            monkeypatch.setattr(config, "SINGLE_LAB_UID", scope.lab.uid)
            assert (await projects(UserProjectQueryParams()))["total_count"] == 1
            assert (await projects(partial))["total_count"] == 1
            assert (await projects(UserProjectQueryParams(name="analysis")))["total_count"] == 0
            assert (await projects(UserProjectQueryParams(name_contains="%")))["total_count"] == 0

            # Fixed-Lab navigation uses the effective-access list, so Lab managers
            # and delegated members do not lose projects when the Lab layer folds.
            from app.routers.projects import get_projects

            async with sessions() as db:
                db.add(
                    Project(
                        uid=f"single_workspace_{uuid4().hex[:8]}",
                        name="Synthetic Lab-managed Project",
                        lab_id=scope.lab.id,
                        create_user_id=scope.owner.id,
                        type=ProjectType.PRIVATE,
                    )
                )
                await db.commit()

            async def workspace_projects(user):
                async with sessions() as db:
                    return await get_projects(
                        db_session=db, current_user=user, lab_uid=scope.lab.uid
                    )

            assert (await workspace_projects(scope.owner))["total_count"] == 2
            assert (await workspace_projects(scope.outsider))["total_count"] == 0
            with pytest.raises(HTTPException) as anonymous:
                await workspace_projects(None)
            assert anonymous.value.status_code == 401
            monkeypatch.setattr(config, "SINGLE_LAB_UID", "other_configured_lab")
            assert (await workspace_projects(scope.owner))["total_count"] == 0

    asyncio.run(exercise())


def test_private_drafts_have_distinct_pins_and_keep_order_on_submission(
    permission_mode,
):
    from app.routers import pinned_items as pins
    from app.routers.recording_drafts import DraftSave, save_draft

    async def exercise():
        async with database() as sessions:
            s = await seed_analysis(sessions)
            record = await add_record(sessions, s, 1, author=s.recorder)
            other = await add_record(sessions, s, 2, author=s.owner, number=2)
            async with sessions() as db:
                for key in ("a", "b"):
                    await save_draft(
                        s.protocol.id,
                        DraftSave(
                            revision=0,
                            content={
                                "scope": {"version": "1.0.0", "focus": "var:entry"},
                                "timestamp": 1,
                                "data": {"entry": "private value"},
                            },
                        ),
                        s.recorder,
                        db,
                        key,
                    )
                    params = pins.PinnedItemCreateParams(
                        resource_id=s.protocol.id,
                        draft_key=key,
                        resource_type=PinnedResourceType.DRAFT,
                    )
                    await pins.create_pinned_item(params, s.recorder, db)
                with pytest.raises(HTTPException) as duplicate:
                    await pins.create_pinned_item(params, s.recorder, db)
                assert duplicate.value.status_code == 409
                with pytest.raises(HTTPException):
                    await pins.create_pinned_item(params, s.owner, db)
                result = (await get_pinned_items(db, s.recorder, compact=True))["items"]
                assert "private value" not in str(result)
                assert [p["resource"]["draft_key"] for p in result] == ["a", "b"]
                a, b = [p["id"] for p in result]
                assert not (await get_pinned_items(db, s.owner))["items"]
                await pins.reorder_pinned_items(
                    pins.PinnedItemReorderParams(pinned_item_ids=[b, a]), s.recorder, db
                )
                with pytest.raises(HTTPException):
                    await pins.reorder_pinned_items(
                        pins.PinnedItemReorderParams(pinned_item_ids=[a, a]),
                        s.recorder,
                        db,
                    )
                for revision, submitted, code in [
                    (0, record.id, 409),
                    (1, other.id, 404),
                ]:
                    with pytest.raises(HTTPException) as rejected:
                        await save_draft(
                            s.protocol.id,
                            DraftSave(
                                revision=revision,
                                content=None,
                                submitted_record_id=submitted,
                            ),
                            s.recorder,
                            db,
                            "a",
                        )
                    assert rejected.value.status_code == code
                await save_draft(
                    s.protocol.id,
                    DraftSave(revision=1, content=None, submitted_record_id=record.id),
                    s.recorder,
                    db,
                    "a",
                )
                items = (await get_pinned_items(db, s.recorder))["items"]
                assert [p["id"] for p in items] == [b, a]
                assert items[0]["resource"]["draft_key"] == "b"
                assert items[1]["resource_type"] == PinnedResourceType.RECORD
                assert items[1]["resource"]["route"]["params"]["recordId"] == str(
                    record.id
                )
                await pins.delete_pinned_item(b, s.recorder, db)
                from app.models.project_work import RecordingDraft

                preserved = await db.get(
                    RecordingDraft, (s.recorder.id, s.protocol.id, "b")
                )
                assert preserved.content["data"]["entry"] == "private value"

    asyncio.run(exercise())


def test_pins_reauthorize_documents_and_resume_only_unfinished_actor_work(
    permission_mode,
):
    from app.models.research import ResearchTask
    from app.routers import pinned_items as pins
    from app.routers.project_work import WorkCreate, create_work

    async def exercise():
        async with database() as sessions:
            s = await seed_analysis(sessions)
            async with sessions() as db:
                doc = await documents.create_document(
                    documents.DocumentCreate(
                        id=uuid4(), scope_type="personal", title="Personal notes"
                    ),
                    s.owner,
                    db,
                )
                private = pins.PinnedItemCreateParams(
                    resource_id=doc["id"], resource_type=PinnedResourceType.DOCUMENT
                )
                with pytest.raises(HTTPException):
                    await pins.create_pinned_item(private, s.recorder, db)
                await pins.create_pinned_item(private, s.owner, db)
                work = WorkCreate(
                    id=uuid4(), project_id=s.project.id, title="Review notes"
                )
                await create_work(work, s.owner, db)
                await pins.create_pinned_item(
                    pins.PinnedItemCreateParams(
                        resource_id=work.id, resource_type=PinnedResourceType.WORK
                    ),
                    s.owner,
                    db,
                )
                assert not (await api.unfinished_work(s.recorder, db))["items"]
                rows = (await api.unfinished_work(s.owner, db))["items"]
                assert rows[0]["target"]["route"]["query"]["item"] == str(work.id)
                await db.execute(
                    update(ResearchTask)
                    .where(ResearchTask.id == work.id)
                    .values(status="completed")
                )
                await db.commit()
                assert not (await api.unfinished_work(s.owner, db))["items"]
                items = (await get_pinned_items(db, s.owner))["items"]
                assert items[0]["resource"]["title"] == "Personal notes"
                assert items[1]["resource"]["route"]["query"]["item"] == str(work.id)
                await db.execute(
                    update(ResearchLogEntry)
                    .where(ResearchLogEntry.id == UUID(doc["id"]))
                    .values(archived_at=datetime.now(UTC))
                )
                await db.commit()
                assert (await get_pinned_items(db, s.owner))["total"] == 1

    asyncio.run(exercise())


def test_navigation_pins_are_personal_ordered_and_idempotent():
    async def exercise():
        async with database() as sessions:
            s = await seed_analysis(sessions)

            async def change(actor, entry, pinned=True):
                async with sessions() as db:
                    return (await api.change_navigation_pin(
                        api.NavigationPinChange(entry=entry, pinned=pinned), actor, db
                    ))["pinned"]

            assert await change(s.owner, "help") == ["help"]
            assert await change(s.owner, "my-meetings") == ["help", "my-meetings"]
            assert await change(s.owner, "help") == ["help", "my-meetings"]
            assert await change(s.recorder, "help") == ["help"]
            assert await change(s.recorder, "work-reports") == ["help", "work-reports"]
            assert await change(s.recorder, "work-reports", False) == ["help"]
            assert await change(s.recorder, "work-calendar") == ["help", "work-calendar"]
            assert await change(s.recorder, "work-calendar", False) == ["help"]
            assert await change(s.owner, "help", False) == ["my-meetings"]
            assert await change(s.owner, "help", False) == ["my-meetings"]
            assert await change(s.owner, "help") == ["my-meetings", "help"]
            async with sessions() as db:
                assert await api.workspace_navigation(s.recorder, db) == {"pinned": ["help"]}
                assert await api.workspace_navigation(s.owner, db) == {"pinned": ["my-meetings", "help"]}
            with pytest.raises(ValidationError):
                api.NavigationPinChange(entry="https://example.test", pinned=True)
            with pytest.raises(ValidationError):
                api.NavigationPinChange(entry="help", pinned=False, user_id=s.owner.id)

    asyncio.run(exercise())


def test_home_requires_personal_activity_and_current_role(permission_mode):
    from app.models.project_person import ProjectPerson
    from app.models.project_work import ProjectWork
    from app.models.research import ResearchTask
    from app.routers import project_work as work

    async def exercise():
        async with database() as sessions:
            s = await seed_analysis(sessions)
            async with sessions() as db:
                async def create(actor, **roles):
                    data = work.WorkCreate(
                        id=uuid4(), project_id=s.project.id, title="Check draft", **roles
                    )
                    await work.create_work(data, actor, db)
                    return data.id

                async def home(user):
                    data = await api.unfinished_work(user, db, include_home=True)
                    return {UUID(r["target"]["route"]["query"]["item"]) for r in data["home_items"]}

                own = await create(s.owner, assignee_user_id=s.owner.id)
                shared = await create(s.owner, collaborator_ids=[s.owner.id])
                delegated = await create(s.owner, assignee_user_id=s.recorder.id)
                other = await create(s.recorder, assignee_user_id=s.recorder.id)
                await work.add_activity(
                    other,
                    work.WorkActivity(
                        request_id=uuid4(), expected_revision=1, kind="comment", body="Noted"
                    ),
                    s.owner, db,
                )
                assert await home(s.owner) == {own, shared}
                assert await home(s.recorder) == {other}
                await work.add_activity(
                    delegated,
                    work.WorkActivity(
                        request_id=uuid4(), expected_revision=1, kind="progress", body="Reviewed"
                    ),
                    s.recorder, db,
                )
                assert await home(s.recorder) == {other, delegated}
                # Actor-only history must stay available to Quick access, even
                # after enough unrelated events to evict all personal items.
                for _ in range(13):
                    await create(s.owner)
                assert len((await api.unfinished_work(s.owner, db))["items"]) == 12
                assert await home(s.owner) == {own, shared}
                await work.update_work(
                    own,
                    work.WorkUpdate(
                        title="Delegate", assignee_user_id=s.recorder.id,
                        request_id=uuid4(), expected_revision=1, change_reason="Hand off",
                    ),
                    s.owner, db,
                )
                assert await home(s.owner) == {shared}
                await db.execute(
                    update(ProjectPerson)
                    .where(ProjectPerson.project_id == s.project.id, ProjectPerson.user_id == s.owner.id)
                    .values(user_id=None)
                )
                assert await home(s.owner) == set()
                # Legacy account IDs are distinct from current project person IDs.
                await db.execute(
                    update(ProjectWork).where(ProjectWork.task_id == own)
                    .values(assignee_person_id=None, assignee_user_id=s.owner.id)
                )
                await db.execute(
                    update(ProjectWork).where(ProjectWork.task_id == shared)
                    .values(collaborator_person_ids=[], collaborator_ids=[str(s.owner.id)])
                )
                assert await home(s.owner) == {own, shared}
                for key, status in [(own, "completed"), (shared, "cancelled")]:
                    await db.execute(
                        update(ResearchTask).where(ResearchTask.id == key).values(status=status)
                    )
                assert not await home(s.owner)

    asyncio.run(exercise())


def test_home_documents_only_resumable_edits(permission_mode):
    from app.models.research_document import ResearchDocumentEditDraft

    async def exercise():
        async with database() as sessions:
            s = await seed_analysis(sessions)
            async with sessions() as db:
                async def home(user):
                    return (await documents.recent_documents(user, db, for_home=True))["items"]

                data = documents.DocumentCreate(
                    id=uuid4(), scope_type="project", project_id=s.project.id,
                    title="Project plan", body="First draft",
                )
                await documents.create_document(data, s.owner, db)
                rows = await home(s.owner)
                assert rows[0]["scope_name"] == s.project.name
                assert not await home(s.recorder)
                request = documents.RevisionRequest(expected_revision=1)
                preview = await documents.submit_document(data.id, request, s.owner, db)
                request.preview_digest = preview["preview_digest"]
                await documents.submit_document(data.id, request, s.owner, db)
                assert not await home(s.owner)
                await documents.save_editing_draft(
                    data.id, documents.EditingDraftRequest(
                        base_revision=1,
                        content=documents.DocumentContent(title="Private title", body="New work"),
                    ), s.owner, db,
                )
                assert (await home(s.owner))[0]["title"] == "Private title"
                assert not await home(s.recorder)
                # General recent document metadata never reads the private title.
                assert (await documents.recent_documents(s.owner, db))["items"][0]["title"] == data.title
                await db.execute(
                    update(ResearchDocumentEditDraft)
                    .where(ResearchDocumentEditDraft.document_id == data.id)
                    .values(updated_at=datetime.now(UTC) - timedelta(days=31))
                )
                assert not await home(s.owner)

    asyncio.run(exercise())
