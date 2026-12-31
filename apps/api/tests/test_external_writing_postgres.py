"""Real grants, MCP requests, approvals and revisions in a disposable database."""

import asyncio
import os
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from app.config import config
from sqlalchemy import select, update

from app.models.external_access import ExternalAccessPolicy, ExternalAudit, ExternalGrant
from app.models.lab import LabUser
from app.models.project import ProjectRole, ProjectUser
from app.models.research_document import ResearchDocument, ResearchDocumentEditDraft, ResearchDocumentSubmission
from app.routers import research_documents as docs
from app.models.research_log import ResearchLogEntry
from app.services.meeting_transcript import import_original
from app.services.meeting_workspace import sources
from tests.test_external_access_postgres import browser, call, client, delegated, grant, seed
from tests.test_record_analysis_postgres import add_record, database

pytestmark = pytest.mark.skipif(not os.getenv("RESOURCE_TEST_DATABASE_URL"), reason="Isolated PostgreSQL required")


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "LAB_STRUCTURE_MODE", "flat")
    monkeypatch.setattr(config, "AI_ENABLED", False)
    monkeypatch.setattr(config, "PROTOCOL_DIR", str(tmp_path))


async def share(http, scope, auth, **target):
    headers = browser(scope.owner)
    response = await http.post("/external-access/writing/options", headers=headers, json=target)
    assert response.status_code == 200, response.text
    assert auth["grant"]["id"] in [item["grant_id"] for item in response.json()]
    response = await http.post("/external-access/writing/start", headers=headers, json={
        **target, "grant_id": auth["grant"]["id"], "project_id": str(scope.project.id),
        "project_ids": [str(scope.project.id)],
    })
    assert response.status_code == 200, response.text
    return response.json()["handoff_id"]


def test_review_meeting_and_personal_report():
    async def scenario():
        async with database() as sessions, client(sessions) as http:
            scope = await seed(sessions)
            other = await grant(http, scope, scopes=["collaboration:read", "writing:assist"])
            auth = await grant(http, scope, scopes=[
                "review:read", "writing:assist", "collaboration:read", "collaboration:write", "transcripts:search"
            ])
            token = auth["token"]
            identity = uuid4()
            result = await call(http, token, "create_meeting", id=str(identity), content={
                "title": "Weekly planning", "occurred_at": "2020-01-01T18:00:00Z", "body": "讨论了缓存刷新方案。",
                "time_precision": "datetime",
            })
            assert result.status_code == 200, result.text
            async with sessions() as db:
                await sources(db, scope.owner, identity, write=True)
                await import_original(db, identity, "original.srt",
                                      "1\n00:00:02,000 --> 00:00:05,000\nSam: 先核对截图。\n".encode())
                await db.commit()
            dates = dict(date_from="2020-01-02", date_to="2020-01-02", time_zone="Asia/Shanghai")
            result = await call(http, token, "list_meetings", q="刷新", status="held", **dates)
            assert result.status_code == 200, result.text
            assert "缓存刷新" in result.json()["items"][0]["minutes_excerpt"]
            assert str(identity) in result.json()["items"][0]["url"]
            assert not (await call(http, token, "list_meetings", q="核对截图")).json()["items"]
            result = await call(http, token, "list_meetings", q="刷新", **{**dates, "time_zone": "UTC"})
            assert not result.json()["items"]
            result = await call(http, token, "search_meeting_transcripts", q="截图", **dates)
            assert result.status_code == 200, result.text
            assert result.json()["items"][0]["start_ms"] == 2000
            assert (await call(http, other["token"], "search_meeting_transcripts", q="截图")).status_code == 403
            outsider = await grant(http, scope, user=scope.analyst, scopes=["collaboration:read", "transcripts:search"])
            assert (await call(http, outsider["token"], "search_meeting_transcripts", q="截图")).json()["items"] == []
            window = dict(**dates, project_id=str(scope.project.id), lab_id=str(scope.lab.id),
                          members=[str(scope.owner.id)])
            handoff = await share(http, scope, auth, window=window, period="week", locale="zh-CN")
            assert (await call(http, other["token"], "read_writing_context", handoff_id=handoff)).status_code == 404
            http.headers.update(delegated(token))
            async with streamable_http_client("http://test/mcp", http_client=http) as (read, write, _):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    names = {t.name for t in (await session.list_tools()).tools}
                    assert {"read_work_review", "read_writing_context", "save_personal_draft"} <= names
                    review = await session.call_tool("read_writing_context", {"handoff_id": handoff})
                    assert not review.isError, review
                    item = review.structuredContent["items"][0]
                    assert "缓存刷新" in item["excerpt"]
                    assert item["url"].endswith(item["href"]) and str(identity) in item["url"]
                    assert item["citation"] in (await session.call_tool("read_work_review", dates)).structuredContent["items"][0]["citation"]
                    draft = dict(handoff_id=handoff, title="周报", body="讨论方案 " + item["citation"], request_id=str(uuid4()))
                    bad = await session.call_tool("save_personal_draft", {**draft, "body": "伪造 [[ref:00000000000000000000]]"})
                    assert bad.isError
                    result = await session.call_tool("save_personal_draft", draft)
                    assert not result.isError, result
                    saved = result.structuredContent
                    assert saved["scope_type"] == "personal"
                    assert (await session.call_tool("save_personal_draft", draft)).structuredContent == saved
                    assert (await session.call_tool("save_personal_draft", {**draft, "title": "conflict"})).isError
            async with sessions() as db:
                entry = await db.get(ResearchLogEntry, UUID(saved["id"]))
                doc = await db.get(ResearchDocument, entry.id)
                assert entry.owner_user_id == scope.owner.id and entry.project_id is None
                assert doc.collection == "工作报告" and doc.tags[0] == "周报"
                assert str(identity) in entry.body and "[[ref:" not in entry.body
    asyncio.run(scenario())


def test_edit_requires_confirmation_and_preserves_concurrent_changes():
    async def scenario():
        async with database() as sessions, client(sessions) as http:
            scope = await seed(sessions)
            auth = await grant(http, scope, scopes=["writing:assist"])
            token = auth["token"]
            response = await call(http, token, "save_personal_draft", title="Original", body="A", request_id=str(uuid4()))
            assert response.status_code == 200, response.text
            identity = response.json()["id"]
            handoff = await share(http, scope, auth, document_id=identity, revision=1)
            assert (await call(http, token, "read_writing_context", handoff_id=handoff)).json()["body"] == "A"
            proposals = []
            for body in ("B", "C"):
                result = await call(http, token, "preview_document_edit", request_id=str(uuid4()),
                                    expected_revision=1, handoff_id=handoff, body=body)
                assert result.status_code == 200, result.text
                item = result.json()
                assert "confirmation_url" in item
                assert (await call(http, token, "execute_operation", operation_id=item["id"])).status_code >= 400
                path = "/external-access/operations/" + item["id"]
                data = (await http.get(path, headers=browser(scope.owner))).json()
                assert data["payload"]["before"] == "A" and data["payload"]["body"] == body
                proposals.append((path + "/decision", dict(digest=item["digest"], approve=True)))
            for i, (path, decision) in enumerate(proposals):
                response = await http.post(path, headers=browser(scope.owner), json=decision)
                assert response.status_code == (409 if i else 200), response.text
            async with sessions() as db:
                entry = await db.get(ResearchLogEntry, UUID(identity))
                assert entry.body == "B" and entry.revision == 2
            assert (await call(http, token, "read_writing_context", handoff_id=handoff)).status_code == 409
    asyncio.run(scenario())


def test_writing_handoff_is_bound_to_the_confirmed_projects_and_live_grant():
    async def scenario():
        async with database() as sessions, client(sessions) as http:
            scope = await seed(sessions)
            auth = await grant(http, scope, scopes=["writing:assist"])
            other = await grant(http, scope, scopes=["writing:assist"])
            response = await call(http, auth["token"], "save_personal_draft",
                                  title="Private", body="Text", request_id=str(uuid4()))
            target = {"document_id": response.json()["id"], "revision": 1}
            response = await http.post("/external-access/writing/start", headers=browser(scope.owner), json={
                **target, "grant_id": auth["grant"]["id"], "project_id": str(scope.project.id),
                "project_ids": [str(scope.project.id), str(uuid4())],
            })
            assert response.status_code == 409, response.text
            handoff = await share(http, scope, auth, **target)

            async def read(connection):
                return await call(http, connection["token"], "read_writing_context", handoff_id=handoff)

            assert (await read(other)).status_code == 404
            assert (await read(auth)).status_code == 200
            revoked = await http.delete(f"/external-access/grants/{auth['grant']['id']}",
                                        headers=browser(scope.owner))
            assert revoked.status_code == 200
            assert (await read(auth)).status_code == 401
    asyncio.run(scenario())


def test_project_record_search_matches_only_visible_latest_values():
    async def scenario():
        async with database() as sessions, client(sessions) as http:
            scope = await seed(sessions)
            auth = await grant(http, scope, scopes=["protocols:read", "records:read"])
            token = auth["token"]
            assert (await call(http, token, "list_protocols", q=scope.protocol.uid)).json()["items"]
            assert (await call(http, token, "list_protocols", q="no-such-name")).json()["items"] == []
            prior = await add_record(sessions, scope, 16, group="old-code", number=32)
            await add_record(sessions, scope, 17, group="private-code", number=32,
                             record_id=prior.id, revision=2)
            assert not (await call(http, token, "search_records", q="old-code")).json()["items"]
            result = await call(http, token, "search_records", q="PRIVATE-CODE", number=32)
            assert result.status_code == 200, result.text
            assert result.json()["items"][0]["number"] == 32
            assert result.json()["items"][0]["url"].endswith(f"/record/{prior.id}/v2")
            async with sessions() as db:
                policy = await db.get(ExternalAccessPolicy, scope.lab.id)
                policy.blocked_fields = ["group"]
                await db.commit()
            assert not (await call(http, token, "search_records", q="private-code")).json()["items"]
            assert (await call(http, token, "search_records", q="17")).json()["items"]
            assert not (await call(http, token, "search_records", number=33)).json()["items"]
    asyncio.run(scenario())


def test_project_document_creation_and_pinned_work_delivery():
    async def scenario():
        async with database() as sessions, client(sessions) as http:
            scope = await seed(sessions)
            base = ["collaboration:read", "collaboration:write", "documents:read"]
            create = "create_project_document"
            args = {
                "title": "Quarterly plan", "submit": True, "request_id": str(uuid4()),
                "body": "# 计划\n\n```mermaid\ngantt\n    评审 :2027-03-31, 1d\n```\n",
            }
            old = (await grant(http, scope, scopes=[*base, "writing:assist"]))["token"]
            assert create not in (await call(http, old, "access_context")).json()["writing_tools"]
            assert (await call(http, old, create, **args)).status_code == 403
            for target in (
                {"project_id": str(scope.project.id), "scopes": ["documents:create:direct"]},
                {"organization_id": str(scope.lab.id), "project_coverage": "accessible",
                 "scopes": [*base, "documents:create:direct"]},
            ):
                response = await http.post(
                    "/external-access/grants", headers=browser(scope.owner),
                    json={"name": "Invalid", "expires_in_days": 1, **target},
                )
                assert response.status_code == 422
            token = (await grant(http, scope, scopes=[*base, "documents:create:direct"]))["token"]
            http.headers.update(delegated(token))
            async with streamable_http_client("http://test/mcp", http_client=http) as (r, w, _):
                async with ClientSession(r, w) as agent:
                    await agent.initialize()
                    names = {tool.name for tool in (await agent.list_tools()).tools}
                    assert {create, "list_context_assets", "read_context_asset"} <= names
                    assert "save_personal_draft" not in names
                    assert "list_protocols" not in names
                    invalid_body = {**args, "request_id": str(uuid4()), "body": "{{var|temperature: }}"}
                    assert (await agent.call_tool(create, invalid_body)).isError
                    receipt = (await agent.call_tool(create, args)).structuredContent
                    assert receipt["scope_type"] == "project" and receipt["state"] == "submitted"
                    assert receipt["source_revision"] == 1 and receipt["submission_id"]
                    draft = (await agent.call_tool(create, {
                        "request_id": str(uuid4()), "title": "Draft only", "body": "Test"
                    })).structuredContent
                    assert draft["state"] == "draft" and "submission_id" not in draft
                    assert receipt["project_id"] == str(scope.project.id)
                    assert (await agent.call_tool(create, args)).structuredContent == receipt
                    assert (await agent.call_tool(create, {**args, "title": "Replace"})).isError
                    assert (await agent.call_tool(create, {**args, "project_id": str(uuid4())})).isError
                    found = (await agent.call_tool("list_context_assets", {
                        "kind": "document", "q": args["title"],
                    })).structuredContent
                    assert [item["id"] for item in found["items"]] == [receipt["id"]]
                    source = (await agent.call_tool("read_context_asset", {
                        "kind": "document", "id": receipt["id"],
                    })).structuredContent
                    assert source["body"] == args["body"]
                    assert receipt["evidence"] == {"kind": "document", "id": receipt["id"], "version": "1"}

            task = str(uuid4())
            created = await call(http, token, "create_project_work", id=task, title="Prepare plan", acceptance="Plan delivered")
            assert created.status_code == 200, created.text
            note = {
                "id": task, "kind": "progress", "expected_revision": 1,
                "request_id": str(uuid4()), "body": "Draft ready", "evidence": [receipt["evidence"]],
            }
            for change in ({"id": str(uuid4())}, {"version": "2"}, {"version": "latest"}):
                invalid = {**note, "evidence": [{**receipt["evidence"], **change}]}
                assert (await call(http, token, "add_project_work_note", **invalid)).status_code in (404, 422)
            delivered = await call(http, token, "add_project_work_note", **note)
            assert delivered.status_code == 200, delivered.text
            assert (await call(http, token, "add_project_work_note", **note)).json()["replayed"]
            assert (await call(http, token, "get_project_work", id=task)).json()["state"] == "pending"
            history = (await call(http, token, "list_project_work_activity", id=task)).json()
            link = history["events"][0]["payload"]["evidence"][0]
            assert link["href"] == f"/research-documents/{receipt['id']}?revision=1"
            close = {
                "id": task, "expected_revision": delivered.json()["revision"], "state": "done",
                "request_id": str(uuid4()), "change_reason": "Draft delivered",
            }
            assert (await call(http, token, "set_project_work_review_state", **close)).status_code == 200
            assert (await call(http, token, "get_project_work", id=task)).json()["state"] == "done"

    asyncio.run(scenario())


def test_private_connection_summary_and_settings_target():
    async def scenario():
        async with database() as sessions, client(sessions) as http:
            scope = await seed(sessions)
            owner = await grant(http, scope, scopes=["documents:read"])
            member = await grant(http, scope, user=scope.analyst, scopes=["documents:read"])
            summary_path = "/external-access/grants/summary"
            ref = member["grant"]["id"][:8]
            private = await http.get(summary_path, params={"reference": ref}, headers=browser(scope.analyst))
            assert private.headers["cache-control"] == "no-store"
            assert private.json()["connection"] == {
                k: member["grant"][k] for k in ("id", "name", "revoked_at", "expires_at")
            }
            assert (await http.get(
                summary_path, params={"reference": ref}, headers=browser(scope.owner)
            )).json() == {"connection": None}
            assert (await http.get(
                summary_path, params={"reference": "invalid"}, headers=browser(scope.analyst)
            )).status_code == 422
            # A copied settings link never adds another user's grants to the dashboard.
            other_dashboard = await http.get(
                "/external-access/dashboard", headers=browser(scope.owner),
                params={"focus_grant": member["grant"]["id"]},
            )
            assert [g["id"] for g in other_dashboard.json()["grants"]] == [owner["grant"]["id"]]
            member_path = "/external-access/grants/" + member["grant"]["id"]
            assert (await http.delete(member_path, headers=browser(scope.analyst))).status_code == 200
            revoked = await http.get(summary_path, params={"reference": ref}, headers=browser(scope.analyst))
            assert revoked.json()["connection"]["revoked_at"]

            # Two UUIDs sharing a prefix must not cause an unrelated grant to be selected.
            async with sessions() as db:
                original = await db.get(ExternalGrant, UUID(member["grant"]["id"]))
                db.add(ExternalGrant(
                    id=UUID(ref + uuid4().hex[8:]), project_id=scope.project.id, user_id=scope.analyst.id,
                    token_hash=uuid4().hex, token_prefix="test", name="Other connection",
                    scopes=original.scopes, auth_version=original.auth_version,
                    created_at=datetime.now(UTC), expires_at=original.expires_at,
                ))
                await db.commit()
            ambiguous = await http.get(summary_path, params={"reference": ref}, headers=browser(scope.analyst))
            assert ambiguous.json() == {"connection": None}
            focused = await http.get(
                "/external-access/dashboard", headers=browser(scope.analyst),
                params={"focus_grant": member["grant"]["id"]},
            )
            assert focused.json()["grants"][0]["id"] == member["grant"]["id"]

    asyncio.run(scenario())


def test_independent_member_connections_revision_provenance_and_restore():
    async def scenario():
        async with database() as sessions, client(sessions) as http:
            scope = await seed(sessions)
            read = ["documents:read"]
            create = "create_project_document"
            revise = "update_project_document"
            both = [*read, "documents:create:direct", "documents:update:direct"]
            owner = await grant(http, scope, scopes=both)
            member = await grant(http, scope, user=scope.analyst, scopes=both)
            first = dict(request_id=str(uuid4()), title="Shared plan", body="# Original\n\nFirst", submit=True)
            assert owner["token"] != member["token"]
            for user, connection in ((scope.owner, owner), (scope.analyst, member)):
                dashboard = (await http.get("/external-access/dashboard", headers=browser(user))).json()
                assert [g["id"] for g in dashboard["grants"]] == [connection["grant"]["id"]]
                context = (await call(http, connection["token"], "access_context")).json()
                assert context["user"]["id"] == str(user.id)
                assert set(context["writing_tools"]) == {create, revise}
            other = (await call(http, owner["token"], create, **first)).json()
            http.headers.update(delegated(member["token"]))
            async with streamable_http_client("http://test/mcp", http_client=http) as (r, w, _):
                async with ClientSession(r, w) as agent:
                    await agent.initialize()
                    assert {create, revise} <= {t.name for t in (await agent.list_tools()).tools}
                    v1 = (await agent.call_tool(create, first)).structuredContent
                    assert v1["id"] != other["id"]
                    patch = dict(document_id=v1["id"], expected_revision=1, request_id=str(uuid4()),
                                 body="# Revised\n\nSecond", submit=True)
                    assert (await agent.call_tool(revise, {**patch, "document_id": other["id"]})).isError
                    assert (await agent.call_tool(revise, {**patch, "body": "{{var|temperature: }}"})).isError
                    v2 = (await agent.call_tool(revise, patch)).structuredContent
                    assert v2["id"] == v1["id"] and v2["evidence"]["version"] == "2"
                    assert v2["state"] == "submitted" and v2["submission_id"] != v1["submission_id"]
                    assert (await agent.call_tool(revise, patch)).structuredContent == v2
                    assert (await agent.call_tool(revise, {**patch, "body": "different"})).isError
                    assert (await agent.call_tool(revise, {**patch, "request_id": str(uuid4())})).isError
                    current = (await agent.call_tool("read_context_asset", {
                        "kind": "document", "id": v1["id"],
                    })).structuredContent
                    assert current["body"] == patch["body"] and current["revision"] == 2
            del http.headers["Authorization"]
            patch.update(expected_revision=2, request_id=str(uuid4()), body="Third")
            assert (await call(http, owner["token"], revise, **patch)).status_code == 404
            member_path = "/external-access/grants/" + member["grant"]["id"]
            assert (await http.delete(member_path, headers=browser(scope.owner))).status_code == 404
            assert (await http.delete(member_path, headers=browser(scope.analyst))).status_code == 200
            assert (await call(http, member["token"], revise, **patch)).status_code in (401, 403)
            assert (await call(http, owner["token"], "access_context")).status_code == 200
            identity = UUID(v1["id"])
            async with sessions() as db:
                rows = (await docs.document_revisions(identity, scope.owner, db))["items"]
                assert [r["revision"] for r in rows] == [2, 1]
                for row in rows:
                    source = row["snapshot"]["external_write"]
                    assert source["username"] == scope.analyst.username and not source["confirmed"]
                    assert source["connection"] == member["grant"]["id"][:8]
                    assert str(row["created_by_user_id"]) == str(scope.analyst.id)
                    assert member["token"] not in str(row)
                await db.execute(
                    update(LabUser).where(
                        LabUser.user_id == scope.analyst.id, LabUser.lab_id == scope.lab.id
                    ).values(alias="Team Author")
                )
                for pinned in (None, 1):
                    history = (await docs.document_revisions(identity, scope.owner, db, pinned))["items"]
                    assert len(history) == (2 if pinned is None else 1)
                    for version in history:
                        assert version["external_author_name"] == "Team Author"
                        original = next(r for r in rows if r["revision"] == version["revision"])
                        assert version["snapshot"] == original["snapshot"]
                        assert version["snapshot"]["external_write"]["name"] != "Team Author"
                events = (await db.scalars(select(ExternalAudit).where(
                    ExternalAudit.grant_id == UUID(member["grant"]["id"]),
                    ExternalAudit.event == "document.revision",
                ).order_by(ExternalAudit.created_at))).all()
                assert [e.detail["revision"] for e in events] == [1, 2]
                assert all(e.user_id == scope.analyst.id and e.detail["document_id"] == v1["id"] for e in events)
                assert patch["body"] not in str(events[1].detail)
                request = docs.RevisionRequest(expected_revision=2)
                preview = await docs.restore_document(identity, 1, request, scope.analyst, db)
                request.preview_digest = preview["preview_digest"]
                await docs.restore_document(identity, 1, request, scope.analyst, db)
                restored = (await docs.document_revisions(identity, scope.analyst, db))["items"]
                assert [r["revision"] for r in restored] == [3, 2, 1]
                pinned = await docs.document_revisions(identity, scope.analyst, db, revision=1)
                assert pinned["items"] == [restored[-1]]
                assert not (await docs.document_revisions(identity, scope.analyst, db, revision=4))["items"]
                assert "external_write" not in restored[0]["snapshot"]
                assert restored[0]["snapshot"]["body"] == first["body"]
                submissions = (await db.scalars(select(ResearchDocumentSubmission).where(
                    ResearchDocumentSubmission.document_id == identity,
                ).order_by(ResearchDocumentSubmission.source_revision))).all()
                assert [s.snapshot["content"]["body"] for s in submissions] == [first["body"], "# Revised\n\nSecond"]
    asyncio.run(scenario())


def test_document_update_scope_role_and_working_copy_guards():
    async def scenario():
        async with database() as sessions, client(sessions) as http:
            scope = await seed(sessions)
            user = scope.analyst
            read, create, revise = "documents:read", "documents:create:direct", "documents:update:direct"
            writer = await grant(http, scope, user=user, scopes=[read, create])
            reader = await grant(http, scope, user=user, scopes=[read])
            editor = await grant(http, scope, user=user, scopes=[read, revise])
            new = dict(request_id=str(uuid4()), title="Sample", body="One")
            for token in (reader["token"], editor["token"]):
                assert (await call(http, token, "create_project_document", **new)).status_code == 403
            item = (await call(http, writer["token"], "create_project_document", **new)).json()
            change = dict(document_id=item["id"], request_id=str(uuid4()), body="Two", expected_revision=1)
            tool = "update_project_document"
            for token in (reader["token"], writer["token"]):
                assert (await call(http, token, tool, **change)).status_code == 403
            for target in (
                {"project_id": str(scope.project.id), "scopes": [revise]},
                {"organization_id": str(scope.lab.id), "project_coverage": "accessible", "scopes": [read, revise]},
            ):
                denied = await http.post("/external-access/grants", headers=browser(user),
                                         json={"name": "Invalid", "expires_in_days": 1, **target})
                assert denied.status_code == 422
            key = (UUID(item["id"]), user.id)
            async with sessions() as db:
                db.add(ResearchDocumentEditDraft(
                    document_id=key[0], user_id=key[1], token=uuid4(), base_revision=1,
                    updated_at=datetime.now(UTC), content={"body": "private"},
                ))
                await db.commit()
            denied = await call(http, editor["token"], tool, **change)
            assert denied.status_code == 409 and "finish_or_discard" in denied.text
            async with sessions() as db:
                draft = await db.get(ResearchDocumentEditDraft, key)
                assert draft.content["body"] == "private"
                await db.delete(draft)
                await db.commit()
            result = (await call(http, editor["token"], tool, **change)).json()
            assert result["state"] == "draft" and result["revision"] == 2
            async with sessions() as db:
                await db.execute(update(ProjectUser).where(
                    ProjectUser.project_id == scope.project.id, ProjectUser.user_id == user.id,
                ).values(role=ProjectRole.VIEWER))
                await db.commit()
            assert (await call(http, editor["token"], tool, **change)).status_code == 403
            for extra in (create, revise):
                denied = await http.post("/external-access/grants", headers=browser(user), json={
                    "name": "Viewer", "project_id": str(scope.project.id), "scopes": [read, extra],
                })
                assert denied.status_code == 403
    asyncio.run(scenario())
