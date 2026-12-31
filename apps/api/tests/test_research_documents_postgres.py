"""Real scope/transaction/revision tests; synthetic data in a dedicated database."""

import asyncio
import io
import json
import os
import zipfile
from uuid import UUID, uuid4

import pytest
from app.models.knowledge import OwnerScope
from app.models.research_document import ResearchDocumentSubmission
from app.models.research_log import ResearchLogRevision, ResearchLogScope
from app.routers import research_documents as api
from app.routers import research_materials as materials
from app.services.research_document_archive import read_document_archive
from fastapi import HTTPException, UploadFile
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from tests.test_record_analysis_postgres import database, seed_analysis

pytestmark = pytest.mark.skipif(
    not os.getenv("RESOURCE_TEST_DATABASE_URL"),
    reason="Isolated migrated PostgreSQL required",
)


def test_document_lifecycle_authorization_and_immutable_results():
    async def exercise():
        async with database() as sessions:
            scope = await seed_analysis(sessions, public=True)
            key = uuid4()
            create = api.DocumentCreate(
                id=key,
                scope_type="project",
                project_id=scope.project.id,
                title="Synthetic experiment",
                body='{{var|temperature: float, unit="C"}}',
            )
            async with sessions() as db:
                doc = await api.create_document(create, scope.recorder, db)
                assert doc["revision"] == 1
                assert (await api.create_document(create, scope.recorder, db))[
                    "id"
                ] == str(key)
                with pytest.raises(HTTPException) as denied:
                    await api.get_document(key, scope.outsider, db)
                assert denied.value.status_code in (403, 404)
                with pytest.raises(HTTPException):
                    await api.update_document(
                        key,
                        api.DocumentUpdate(title="Other author", expected_revision=1),
                        scope.owner,
                        db,
                    )
                await db.rollback()
            async with sessions() as db:
                with pytest.raises(HTTPException) as invalid:
                    await api.submit_document(
                        key,
                        api.RevisionRequest(expected_revision=1),
                        scope.recorder,
                        db,
                    )
                assert invalid.value.status_code == 422
                assert (
                    await db.scalar(
                        select(func.count())
                        .select_from(ResearchDocumentSubmission)
                        .where(ResearchDocumentSubmission.document_id == key)
                    )
                    == 0
                )
            update = api.DocumentUpdate(
                title="Synthetic experiment",
                body=create.body,
                record_data={"var": {"temperature": 20}},
                expected_revision=1,
            )
            async with sessions() as db:
                doc = await api.update_document(key, update, scope.recorder, db)
                assert doc["revision"] == 2
                preview = await api.submit_document(
                    key, api.RevisionRequest(expected_revision=2), scope.recorder, db
                )
                request = api.RevisionRequest(
                    expected_revision=2, preview_digest=preview["preview_digest"]
                )
                receipt = await api.submit_document(key, request, scope.recorder, db)
                assert receipt == await api.submit_document(
                    key, request, scope.recorder, db
                )
            async with sessions() as db:
                with pytest.raises(HTTPException) as stale:
                    await api.update_document(key, update, scope.recorder, db)
                assert stale.value.status_code == 409
                await db.rollback()
            changed = api.DocumentUpdate(
                title=create.title,
                body='{{var|temperature: float, unit="F"}}',
                record_data=update.record_data,
                expected_revision=2,
            )
            async with sessions() as db:
                with pytest.raises(HTTPException) as review:
                    await api.update_document(key, changed, scope.recorder, db)
                assert review.value.detail["code"] == "definition_review_required"
                await db.rollback()
            async with sessions() as db:
                preview = await api.preview_document(key, changed, scope.recorder, db)
                changed.preview_digest = preview["preview_digest"]
                doc = await api.update_document(key, changed, scope.recorder, db)
                assert doc["state"] == "draft"
                original = await db.get(
                    ResearchDocumentSubmission, UUID(receipt["submission_id"])
                )
                assert original.snapshot["content"]["body"] == create.body
                assert (
                    original.snapshot["content"]["record_data"]["var"]["temperature"]
                    == 20
                )
                with pytest.raises(DBAPIError):
                    async with db.begin_nested():
                        await db.execute(
                            text(
                                "UPDATE research_document_submissions SET digest='tampered' WHERE id=:id"
                            ),
                            {"id": original.id},
                        )
                restoration = await api.restore_document(
                    key, 2, api.RevisionRequest(expected_revision=3), scope.recorder, db
                )
                restored = await api.restore_document(
                    key,
                    2,
                    api.RevisionRequest(
                        expected_revision=3,
                        preview_digest=restoration["preview_digest"],
                    ),
                    scope.recorder,
                    db,
                )
                assert restored["revision"] == 4 and restored["body"] == create.body
                duplicate = await api.create_document(
                    api.DocumentCreate(
                        scope_type="project",
                        project_id=scope.project.id,
                        title="Repeat",
                        source_document_id=key,
                    ),
                    scope.recorder,
                    db,
                )
                assert not duplicate["record_data"] and not duplicate["file_ids"]
                assert duplicate["origin"]["revision"] == 4
                assert (
                    await db.scalar(
                        select(func.count())
                        .select_from(ResearchLogRevision)
                        .where(ResearchLogRevision.log_entry_id == key)
                    )
                    == 4
                )
            async with sessions() as db:
                personal = await api.create_document(
                    api.DocumentCreate(scope_type="personal", title="Private note"),
                    scope.owner,
                    db,
                )
                with pytest.raises(HTTPException) as private:
                    await api.get_document(UUID(personal["id"]), scope.outsider, db)
                assert private.value.status_code == 404

    asyncio.run(exercise())


def test_material_and_archive_roundtrip_atomicity(monkeypatch):
    blobs = {}

    async def upload(key, stream, **kwargs):
        blobs[key] = stream.read()

    async def download(key, **kwargs):
        return blobs[key]

    async def remove(key, **kwargs):
        blobs.pop(key, None)

    monkeypatch.setattr(materials, "upload_file", upload)
    monkeypatch.setattr(materials, "delete_file", remove)
    monkeypatch.setattr(materials, "get_file_content", download)
    monkeypatch.setattr(api, "get_file_content", download)

    async def exercise():
        async with database() as sessions:
            scope = await seed_analysis(sessions, public=True)
            raw = ("Synthetic original " + uuid4().hex).encode()
            async with sessions() as db:
                request_key = uuid4()

                async def upload_once():
                    return await materials.upload_material(
                        scope.owner,
                        db,
                        UploadFile(filename="notes.txt", file=io.BytesIO(raw)),
                        OwnerScope.PROJECT,
                        request_key,
                        None,
                        scope.project.id,
                        "Synthetic source",
                        None,
                    )

                file = await upload_once()
                assert file["id"] == (await upload_once())["id"]
                doc = await api.create_document(
                    api.DocumentCreate(
                        scope_type="project",
                        project_id=scope.project.id,
                        title="Archive test",
                        body="{{var|value: int}}",
                        record_data={"var": {"value": 7}},
                        file_ids=[file["id"]],
                    ),
                    scope.owner,
                    db,
                )
                with pytest.raises(HTTPException):
                    await api.create_document(
                        api.DocumentCreate(
                            scope_type="personal",
                            title="Wrong audience",
                            file_ids=[file["id"]],
                        ),
                        scope.owner,
                        db,
                    )
                await db.rollback()
            async with sessions() as db:
                with pytest.raises(HTTPException):
                    await api.export_document(UUID(doc["id"]), scope.outsider, db)
                response = await api.export_document(UUID(doc["id"]), scope.owner, db)
                content, files, _ = read_document_archive(response.body)
                assert content.body == doc["body"] and files[0][1] == raw
                restore_key = uuid4()

                async def restore(digest=None):
                    return await api.import_document(
                        scope.owner,
                        db,
                        UploadFile(
                            filename="archive.zip", file=io.BytesIO(response.body)
                        ),
                        ResearchLogScope.PROJECT,
                        restore_key,
                        None,
                        scope.project.id,
                        digest,
                    )

                preview = await restore()
                assert preview["requires_confirmation"]
                restored = await restore(preview["preview_digest"])
                assert (
                    restored["id"] != doc["id"]
                    and restored["file_ids"] != doc["file_ids"]
                )
                assert restored["record_data"] == doc["record_data"]
                assert restored["state"] == "draft"
                assert (await restore(preview["preview_digest"]))["id"] == restored[
                    "id"
                ]
                reexport = await api.export_document(
                    UUID(restored["id"]), scope.owner, db
                )
                assert read_document_archive(reexport.body)[1][0][1] == raw

    asyncio.run(exercise())


def test_document_calendar_browse_respects_scope_dates_order_and_pagination():
    from datetime import date, datetime

    from app.models.research_log import ResearchLogEntry

    async def exercise():
        async with database() as sessions:
            scope = await seed_analysis(sessions, public=True)
            ids = []
            times = [
                "2026-11-06T15:59:59+00:00",
                "2026-11-06T16:00:00+00:00",
                "2026-11-07T15:59:59+00:00",
                "2026-11-07T16:00:00+00:00",
            ]
            async with sessions() as db:
                for index, time in enumerate(times):
                    item = await api.create_document(
                        api.DocumentCreate(
                            scope_type="project",
                            project_id=scope.project.id,
                            title=f"Synthetic browse {index}",
                            occurred_at=datetime.fromisoformat(time),
                        ),
                        scope.recorder,
                        db,
                    )
                    ids.append(item["id"])
                await api.create_document(
                    api.DocumentCreate(
                        scope_type="personal",
                        title="Synthetic browse private",
                        occurred_at=datetime.fromisoformat(times[1]),
                    ),
                    scope.owner,
                    db,
                )
                common = {
                    "current_user": scope.recorder,
                    "db_session": db,
                    "scope_type": ResearchLogScope.PROJECT,
                    "project_id": scope.project.id,
                    "lab_id": None,
                    "q": "Synthetic browse",
                    "kind": "",
                    "time_zone": "Asia/Shanghai",
                }
                filtered = await api.list_documents(
                    **common,
                    order="recorded",
                    date_from=date(2026, 11, 7),
                    date_to=date(2026, 11, 7),
                    page=1,
                    page_size=1,
                )
                assert (
                    filtered["total_count"] == 2
                    and filtered["items"][0]["id"] == ids[2]
                )
                page2 = await api.list_documents(
                    **common,
                    order="recorded",
                    date_from=date(2026, 11, 7),
                    date_to=date(2026, 11, 7),
                    page=2,
                    page_size=1,
                )
                assert page2["items"][0]["id"] == ids[1]
                calendar = await api.document_calendar(
                    **common, month=date(2026, 11, 1)
                )
                assert calendar["days"] == [
                    {"date": "2026-11-06", "count": 1},
                    {"date": "2026-11-07", "count": 2},
                    {"date": "2026-11-08", "count": 1},
                ]
                assert not (
                    await api.document_calendar(
                        **{**common, "kind": "meeting"}, month=date(2026, 11, 1)
                    )
                )["days"]
                # Editing a historical document only changes the recent-work order.
                await api.update_document(
                    UUID(ids[0]),
                    api.DocumentUpdate(
                        title="Synthetic browse edited", expected_revision=1
                    ),
                    scope.recorder,
                    db,
                )
                recent = await api.list_documents(
                    **common, order="updated", page=1, page_size=20
                )
                chronological = await api.list_documents(
                    **common, order="recorded", page=1, page_size=20
                )
                assert recent["items"][0]["id"] == ids[0]
                assert chronological["items"][-1]["id"] == ids[0]
                changed = await api.update_document(
                    UUID(ids[0]),
                    api.DocumentUpdate(
                        title="Synthetic browse corrected date",
                        expected_revision=2,
                        occurred_at=datetime.fromisoformat(times[1]),
                    ),
                    scope.recorder,
                    db,
                )
                assert changed["revision"] == 3
                entry = await db.get(ResearchLogEntry, UUID(ids[0]))
                assert entry.occurred_at == datetime.fromisoformat(
                    times[1]
                )  # Log and document share this timestamp.
                entry.archived_at = datetime.fromisoformat(times[-1])
                await db.commit()
                calendar = await api.document_calendar(
                    **common, month=date(2026, 11, 1)
                )
                assert sum(x["count"] for x in calendar["days"]) == 3
                with pytest.raises(HTTPException) as denied:
                    await api.document_calendar(
                        **{**common, "current_user": scope.outsider},
                        month=date(2026, 11, 1),
                    )
                assert denied.value.status_code == 403
                personal = {
                    **common,
                    "scope_type": ResearchLogScope.PERSONAL,
                    "project_id": None,
                }
                assert not (
                    await api.document_calendar(**personal, month=date(2026, 11, 1))
                )["days"]

    asyncio.run(exercise())


def test_plain_markdown_preserves_literal_aimd_across_copy_export_and_submit():
    async def exercise():
        async with database() as sessions:
            seed = await seed_analysis(sessions)
            source = "Example syntax: {{var|temperature: float}}"
            converted = "Example syntax: `{{var|temperature: float}}`"
            data = api.DocumentCreate(id=uuid4(), title="Markdown", scope_type="project",
                                      project_id=seed.project.id, body_format="md", body=source)
            async with sessions() as db:
                doc = await api.create_document(data, seed.owner, db)
                assert doc["body_format"] == "aimd" and doc["body"] == converted
                validation = await api.check_document(data.id, seed.owner, db)
                assert validation["valid"] and not validation["schema"].get("properties")
                artifact = await api.export_document(data.id, seed.owner, db)
                content, _, _ = read_document_archive(artifact.body)
                assert content.body_format == "aimd" and content.body == converted
                copy = await api.create_document(api.DocumentCreate(id=uuid4(), title="Copy", scope_type="project",
                        project_id=seed.project.id, source_document_id=data.id), seed.owner, db)
                assert copy["body_format"] == "aimd" and copy["body"] == converted
                submission = await api.submit_document(data.id, api.RevisionRequest(expected_revision=1), seed.owner, db)
                assert submission["snapshot"]["content"]["body_format"] == "aimd"
    asyncio.run(exercise())


def test_work_reports_across_languages_are_private_and_filtered_before_pagination():
    async def exercise():
        async with database() as sessions:
            seed = await seed_analysis(sessions)
            async with sessions() as db:
                for user, kind, collection in (
                    (seed.owner, "progress", "工作报告"),
                    (seed.owner, "progress", "Work reports"),
                    (seed.owner, "progress", "Other"),
                    (seed.owner, "document", "工作报告"),
                    (seed.recorder, "progress", "Work reports"),
                ):
                    await api.create_document(
                        api.DocumentCreate(
                            scope_type="personal", kind=kind, title="Same title",
                            collection=collection, body="Report test",
                        ),
                        user, db,
                    )
                found = set()
                for page in (1, 2):
                    result = await api.list_documents(
                        seed.owner, db, ResearchLogScope.PERSONAL, q="", kind="",
                        page=page, page_size=1, time_zone="UTC", work_reports=True,
                    )
                    assert result["total_count"] == 2
                    found.add(result["items"][0]["collection"])
                assert found == {"工作报告", "Work reports"}

    asyncio.run(exercise())


def test_combined_document_locations_apply_access_before_paging_and_calendar():
    from datetime import date, datetime

    from app.models.project import ProjectUser
    from sqlalchemy import delete

    async def exercise():
        async with database() as sessions:
            seed = await seed_analysis(sessions)
            async with sessions() as db:
                for day, (author, location) in enumerate((
                    (seed.recorder, {}),
                    (seed.owner, {"lab_id": seed.lab.id}),
                    (seed.owner, {"project_id": seed.project.id}),
                    (seed.owner, {}),
                ), 1):
                    kind = "lab" if "lab_id" in location else "project" if location else "personal"
                    await api.create_document(
                        api.DocumentCreate(
                            scope_type=kind, **location, title=f"Scope demo {day}",
                            occurred_at=datetime.fromisoformat(f"2026-06-0{day}T12:00:00+00:00"),
                        ), author, db,
                    )

                async def page(user, view="all", **params):
                    return await api.list_documents(
                        user, db, view, q="Scope demo", kind="", order="recorded",
                        time_zone="UTC", page_size=1, page=params.pop("page", 1), **params,
                    )

                result = await page(seed.recorder)
                assert result["total_count"] == 3 and not result["can_write"]
                assert result["items"][0]["scope_name"] == f"{seed.lab.name} / {seed.project.name}"
                item = result["items"][0]
                path = api.project_browser_path(seed.lab.uid, seed.project.uid)
                assert item["project_document_url"] == f"{path}/documents?read={item['id']}&standalone=1"
                assert (await page(seed.recorder, page=2))["items"][0]["project_document_url"] is None
                assert (await page(seed.recorder, page=3))["items"][0]["project_document_url"] is None
                assert (await page(seed.recorder, page=2))["items"][0]["scope_type"] == "lab"
                assert (await page(seed.recorder, page=3))["items"][0]["title"] == "Scope demo 1"
                assert (await page(seed.recorder, "projects"))["total_count"] == 1
                other_projects = []
                for index in range(2):
                    project = api.Project(
                        id=uuid4(), lab_id=seed.lab.id, uid=f"test_{uuid4().hex}",
                        name=f"Other {index}", create_user_id=seed.owner.id,
                        type=seed.project.type, permission_type=seed.project.permission_type,
                    )
                    db.add(project)
                    await db.flush()
                    other_projects.append(project.id)
                    await api.create_document(
                        api.DocumentCreate(
                            scope_type="project", project_id=project.id,
                            title=f"Scope demo extra {index}", body="Other",
                            occurred_at=datetime.fromisoformat("2026-06-05T12:00:00+00:00"),
                        ), seed.owner, db,
                    )
                selected = [seed.project.id, other_projects[0], seed.project.id]
                partial = await page(seed.owner, "projects", project_ids=selected)
                assert partial["total_count"] == 2
                assert partial["items"][0]["project_id"] == other_projects[0]
                assert (await page(seed.owner, "projects"))["total_count"] == 3
                limited = await page(seed.recorder, "projects", project_ids=selected)
                assert limited["total_count"] == 1
                assert limited["items"][0]["project_id"] == seed.project.id
                assert not (await page(seed.recorder, "projects", project_ids=other_projects))["items"]
                days = await api.document_calendar(
                    seed.owner, db, "projects", date(2026, 6, 1), q="Scope demo",
                    time_zone="UTC", kind="", project_ids=selected,
                )
                assert days["days"] == [
                    {"date": "2026-06-03", "count": 1}, {"date": "2026-06-05", "count": 1},
                ]
                assert (await page(seed.outsider))["total_count"] == 0
                with pytest.raises(HTTPException) as mixed:
                    await page(seed.recorder, project_id=seed.project.id)
                assert mixed.value.status_code == 422
                await db.execute(delete(ProjectUser).where(
                    ProjectUser.project_id == seed.project.id, ProjectUser.user_id == seed.recorder.id
                ))
                await db.commit()
                assert (await page(seed.recorder, "projects"))["total_count"] == 0
                calendar = await api.document_calendar(
                    seed.recorder, db, "all", date(2026, 6, 1), q="Scope demo",
                    time_zone="UTC", kind="",
                )
                assert calendar["days"] == [
                    {"date": "2026-06-01", "count": 1},
                    {"date": "2026-06-02", "count": 1},
                ]

    asyncio.run(exercise())


def test_legacy_md_changes_only_on_save_and_restore_creates_an_aimd_revision():
    async def exercise():
        async with database() as sessions:
            seed = await seed_analysis(sessions)
            raw = "旧文档 {{var|temperature: float}}"
            protected = "旧文档 `{{var|temperature: float}}`"
            owner = seed.owner
            key = uuid4()
            async with sessions() as db:
                entry, doc = await api.create_document_in_transaction(
                    api.DocumentCreate(id=key, scope_type="personal", title="Legacy", body=raw), owner, db
                )
                entry.revision = 2
                doc.format_version = "md.v1"
                await api._save_revision(db, entry, doc, owner, "Legacy plain Markdown")
                await db.commit()
                before = await api.get_document(key, owner, db)
                assert before["body_format"] == "md" and before["body"] == raw
                # The original .md body must match its manifest before conversion.
                archive = io.BytesIO()
                with zipfile.ZipFile(archive, "w") as legacy:
                    legacy.writestr("document.json", json.dumps({
                        "format": api.DOCUMENT_FORMAT, "revision": 2,
                        "content": api._content(entry, doc), "files": [],
                    }))
                    legacy.writestr("document.md", raw)
                import_key = uuid4()

                async def restore_archive(digest=None):
                    return await api.import_document(
                        owner, db, UploadFile(filename="old.zip", file=io.BytesIO(archive.getvalue())),
                        ResearchLogScope.PERSONAL, import_key, preview_digest=digest,
                    )

                archive_preview = await restore_archive()
                assert archive_preview["snapshot"]["body"] == protected
                imported = await restore_archive(archive_preview["preview_digest"])
                assert imported["body_format"] == "aimd" and imported["body"] == protected
                artifact = await api.export_document(key, owner, db)
                content, _, _ = read_document_archive(artifact.body)
                assert content.body_format == "aimd" and content.body == protected
                assert (await api.get_document(key, owner, db))["revision"] == 2
                update = api.DocumentUpdate(title="New", body=raw + "!", expected_revision=2)
                saved = await api.update_document(key, update, owner, db)
                assert saved["body_format"] == "aimd" and saved["body"] == protected + "!"
                request = api.RevisionRequest(expected_revision=3)
                preview = await api.restore_document(key, 2, request, owner, db)
                assert preview["snapshot"]["body"] == raw
                assert preview["snapshot"]["document"]["format_version"] == "md.v1"
                request.preview_digest = preview["preview_digest"]
                restored = await api.restore_document(key, 2, request, owner, db)
                assert restored["revision"] == 4 and restored["body_format"] == "aimd"
                assert restored["body"] == protected
                old = await db.scalar(select(ResearchLogRevision).where(
                    ResearchLogRevision.log_entry_id == key, ResearchLogRevision.revision == 2
                ))
                assert old.snapshot == preview["snapshot"]

    asyncio.run(exercise())

def test_private_edit_drafts_isolate_cancel_publish_and_expire():
    from datetime import UTC, datetime, timedelta

    from app.models.research_document import ResearchDocumentEditDraft as Draft
    from app.services.document_edit_drafts import expire_batch

    async def exercise():
        async with database() as sessions:
            scope = await seed_analysis(sessions, public=True)
            key, actor = uuid4(), scope.recorder

            async def store(db, token=None, body="Private edit", base=1):
                return await api.save_editing_draft(
                    key,
                    api.EditingDraftRequest(
                        base_revision=base, token=token,
                        content=api.DocumentContent(title="Plan", body=body),
                    ),
                    actor, db,
                )

            async with sessions() as db:
                await api.create_document(
                    api.DocumentCreate(id=key, scope_type="project", project_id=scope.project.id,
                                       title="Plan", body="Shared"),
                    actor, db,
                )
                assert await api.get_editing_draft(key, actor, db) == {"draft": None}
                first = UUID((await store(db))["token"])
                saved = await store(db, first, "Private replacement")
                second = UUID(saved["token"])
                assert first != second
                assert saved["expires_at"] > datetime.now(UTC) + timedelta(days=29)
                draft = (await api.get_editing_draft(key, actor, db))["draft"]
                assert draft["content"]["body"] == "Private replacement"
                assert (await db.scalar(select(func.count()).select_from(Draft).where(Draft.document_id == key))) == 1
                visible = await api.get_document(key, scope.owner, db)
                assert visible["body"] == "Shared" and visible["revision"] == 1
                assert "Private replacement" not in str(visible)
                with pytest.raises(HTTPException):
                    await api.get_editing_draft(key, scope.owner, db)
                with pytest.raises(HTTPException):
                    await api.discard_editing_draft(key, second, scope.owner, db)
                with pytest.raises(HTTPException) as stale:
                    await store(db, first)
                assert stale.value.status_code == 409
                with pytest.raises(HTTPException):
                    await api.discard_editing_draft(key, first, actor, db)
                with pytest.raises(HTTPException):
                    await api.update_document(
                        key, api.DocumentSave(title="Wrong tab", expected_revision=1, edit_token=first), actor, db
                    )
                await api.discard_editing_draft(key, second, actor, db)
                assert (await api.get_document(key, actor, db))["revision"] == 1
                token = UUID((await store(db))["token"])
                result = await api.update_document(
                    key, api.DocumentSave(title="Plan", body="Ready", expected_revision=1, edit_token=token), actor, db
                )
                assert result["revision"] == 2 and result["body"] == "Ready"
                assert (await api.get_editing_draft(key, actor, db))["draft"] is None
                assert (await api.get_document(key, scope.owner, db))["body"] == "Ready"
                with pytest.raises(HTTPException) as old:
                    await store(db)
                assert old.value.status_code == 409
                await store(db, base=2)
                row = await db.get(Draft, (key, actor.id))
                row.updated_at = datetime.now(UTC) - timedelta(days=29)
                await db.commit()
                await expire_batch(db)
                assert (await api.get_editing_draft(key, actor, db))["draft"]
                row.updated_at = datetime.now(UTC) - timedelta(days=31)
                await db.commit()
                assert await expire_batch(db) >= 1
                assert (await api.get_editing_draft(key, actor, db))["draft"] is None
                assert (await api.get_document(key, actor, db))["revision"] == 2
                history = await api.document_revisions(key, actor, db)
                assert len(history["items"]) == 2 and "Private" not in str(history)

    asyncio.run(exercise())
