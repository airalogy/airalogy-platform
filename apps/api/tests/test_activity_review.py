"""One synthetic activity ledger exercised through the same routes used by the UI."""

import asyncio
import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from app.routers import activity_review as api
from app.routers import meetings, project_work
from app.services.activity_review import DetailRequest
from app.services.project_work_contracts import STORED_STATES
from fastapi import HTTPException, Response
from app.routers import aira_tool_history as history
from app.routers.chats.index import get_chat
from app.services.aira_tool_history import ToolThread

from tests.test_record_analysis_postgres import add_record, database, seed_analysis

pytestmark = pytest.mark.skipif(
    not os.getenv("RESOURCE_TEST_DATABASE_URL"), reason="isolated PostgreSQL required"
)


def test_member_review_counts_sources_and_authorization(monkeypatch):
    async def run():
        async with database() as sessions:
            seed = await seed_analysis(sessions)
            await add_record(sessions, seed, 42, author=seed.analyst)
            now = datetime.now(UTC)
            async with sessions() as db:
                owner = await db.merge(seed.owner)
                analyst = await db.merge(seed.analyst)
                other = await db.merge(seed.outsider)

                async def meeting(title, **changes):
                    req = {
                        "id": uuid4(),
                        "project_id": seed.project.id,
                        "title": title,
                        "occurred_at": now - timedelta(hours=1),
                        "time_precision": "datetime",
                        "participants": [
                            {"user_id": analyst.id, "attendance": "attended"}
                        ],
                    }
                    await meetings.create_meeting(
                        meetings.Create(**(req | changes)), owner, db
                    )

                await meeting("Attended")
                await meeting("Selected only", visibility="selected")
                await meeting(
                    "Invited only",
                    participants=[{"user_id": analyst.id, "attendance": "invited"}],
                )
                await project_work.create_work_impl(
                    project_work.WorkCreate(
                        id=uuid4(),
                        project_id=seed.project.id,
                        title="Equipment queue",
                        state="blocked",
                        blocker="Needs scheduling",
                        next_step="Reserve two hours",
                        assignee_user_id=analyst.id,
                    ),
                    owner,
                    db,
                )
                await db.commit()
                req = DetailRequest(
                    lab_id=seed.lab.id,
                    date_from=now.date() - timedelta(days=1),
                    date_to=now.date(),
                    members=[analyst.id],
                    time_zone="UTC",
                )
                rows = (await api.detail(req, analyst, db))["items"]
                assert {r["relation"] for r in rows} == {
                    "attended",
                    "record_author",
                    "work_assignee",
                }
                assert (
                    len(rows)
                    == sum(r["count"] for r in await api.heatmap(req, analyst, db))
                    == 3
                )
                managed = await api.detail(
                    req.model_copy(update={"project_id": seed.project.id}), owner, db
                )
                assert len(managed["items"]) == 4
                assert all(
                    r["href"].startswith(("/orgs/", "/projects/"))
                    for r in managed["items"]
                )
                for actor, change in [
                    (analyst, {"members": [owner.id]}),
                    (other, {}),
                    (owner, {"project_id": uuid4()}),
                ]:
                    with pytest.raises(HTTPException) as denied:
                        await api.heatmap(req.model_copy(update=change), actor, db)
                    assert denied.value.status_code in (403, 404)

                async def stub(db, user, data, feature, instructions, payload):
                    assert "Selected only" not in str(payload)
                    labels = payload["work_state_labels"]
                    assert labels.keys() == STORED_STATES.keys()
                    assert labels["pending"] == "Not started"
                    assert labels["in_progress"] == "In progress"
                    return {"findings": [{"text": "Observed progress", "sources": [0]}]}

                monkeypatch.setattr(api, "model_json", stub)
                result = await api.analyze(
                    api.Question(**req.model_dump(), question="Review my week"),
                    analyst,
                    db,
                )
                assert result["reviewed"] == result["total"] == 3
                assert result["findings"][0]["sources"][0]["href"] == rows[0]["href"]

                async def follow_up(db, user, data, feature, instructions, payload):
                    labels = payload["work_state_labels"]
                    assert labels["pending"] == "待开始"
                    assert labels["in_progress"] == "进行中"
                    assert labels["blocked"] == "受阻"
                    work = next(s for s in payload["sources"] if s.get("action") == "work.created")
                    assert "blocker: Needs scheduling" in work["excerpt"]
                    assert "next_step: Reserve two hours" in work["excerpt"]
                    assert payload["previous"] == [{"question": "Review my week", "references": [[0], []]}]
                    assert "Selected only" not in str(payload)
                    assert "Observed progress" not in str(payload)
                    return {"findings": [{"text": "A follow-up", "sources": [0]}]}

                monkeypatch.setattr(api, "model_json", follow_up)
                visible = rows[0]
                key = f"{visible['kind']}/{visible['identity']}/{visible['member_id']}"
                hidden = next(row for row in managed["items"] if row["title"] == "Selected only")
                private = f"{hidden['kind']}/{hidden['identity']}/{hidden['member_id']}"
                await db.refresh(analyst)
                reply = await api.analyze(
                    api.Question(
                        **req.model_dump(), question="第一项后来怎么样了？", locale="zh-CN",
                        previous=[{"question": "Review my week", "references": [[key], [private]]}],
                    ),
                    analyst, db,
                )
                assert reply["findings"][0]["sources"][0]["href"] == visible["href"]

                async def draft_report(db, user, data, feature, instructions, payload):
                    assert "separate plan finding" in instructions
                    assert "work_author" in instructions and "work_assignee" in instructions
                    work = next(s for s in payload["sources"] if s.get("action") == "work.created")
                    return {"findings": [{"category": "plan", "text": "Reserve two hours", "sources": [work["id"]]}]}

                monkeypatch.setattr(api, "model_json", draft_report)
                await db.refresh(analyst)
                draft = await api.analyze(
                    api.Question(**req.model_dump(), question="Draft my weekly report", period_only=True),
                    analyst, db,
                )
                plan = draft["findings"][0]
                assert plan["category"] == "plan"
                assert plan["sources"][0]["title"] == "Equipment queue"
                assert "excerpt" not in plan["sources"][0]

                team = api.Question(**req.model_dump(exclude={"members"}), members=None, question="What needs help?")
                team = team.model_copy(update={"project_id": seed.project.id})

                async def team_model(db, user, data, feature, instructions, payload):
                    assert len({fact["member"] for fact in payload["sources"]}) > 1
                    return {"findings": [{"text": "Shared progress", "sources": [0]}]}

                monkeypatch.setattr(api, "model_json", team_model)
                await db.refresh(owner)
                team_result = await api.analyze(team, owner, db)
                assert team_result["total"] == sum(r["count"] for r in await api.heatmap(team, owner, db))
                assert team_result["findings"][0]["sources"][0]["href"]
                await db.refresh(analyst)
                with pytest.raises(HTTPException) as forbidden:
                    await api.analyze(team.model_copy(update={"members": [analyst.id, owner.id]}), analyst, db)
                assert forbidden.value.status_code == 403
                empty = team.model_copy(update={"date_from": now.date() + timedelta(days=5), "date_to": now.date() + timedelta(days=6)})
                assert await api.analyze(empty, owner, db) == {"findings": [], "total": 0, "reviewed": 0}

    asyncio.run(run())


def test_project_and_organization_and_revocation_during_review(monkeypatch):
    from app.models.project import Project, ProjectRole, ProjectType, ProjectUser
    from sqlalchemy import delete

    async def run():
        async with database() as sessions:
            seed = await seed_analysis(sessions)
            await add_record(sessions, seed, 1, author=seed.analyst)
            async with sessions() as db:
                owner = await db.merge(seed.owner)
                member = await db.merge(seed.analyst)
                second = Project(
                    id=uuid4(),
                    uid="review_b",
                    name="Project B",
                    lab_id=seed.lab.id,
                    create_user_id=owner.id,
                    type=ProjectType.PRIVATE,
                )
                db.add(second)
                await db.flush()
                grant = ProjectUser(
                    project_id=second.id,
                    user_id=member.id,
                    role=ProjectRole.COLLABORATOR,
                    create_user_id=owner.id,
                )
                db.add(grant)
                await db.flush()
                now = datetime.now(UTC)
                for days_ago, title in [
                    (5, "Needs equipment"),
                    (1, "Equipment scheduled"),
                ]:
                    await meetings.create_meeting(
                        meetings.Create(
                            id=uuid4(),
                            project_id=second.id,
                            title=title,
                            occurred_at=now - timedelta(days=days_ago),
                            participants=[{"user_id": member.id}],
                        ),
                        owner,
                        db,
                    )
                req = DetailRequest(
                    lab_id=seed.lab.id,
                    date_from=now.date() - timedelta(days=6),
                    date_to=now.date(),
                    members=[member.id],
                    time_zone="UTC",
                )
                assert len((await api.detail(req, member, db))["items"]) == 3
                only_a = req.model_copy(update={"project_id": seed.project.id})
                assert [
                    r["kind"] for r in (await api.detail(only_a, member, db))["items"]
                ] == ["record"]
                ask = api.Question(
                    **req.model_dump(), question="Was the equipment issue resolved?"
                )
                past = ask.model_copy(
                    update={"date_to": now.date() - timedelta(days=3)}
                )
                ctx = await api.activity.context(db, member, past)
                rows, later = await api.report_sources(db, member, past, ctx)
                assert [r["title"] for r in rows] == ["Needs equipment"]
                assert "Equipment scheduled" in {r["title"] for r in later}

                async def revoked(db, user, data, feature, instructions, payload):
                    async with sessions() as change:
                        await change.execute(
                            delete(ProjectUser).where(ProjectUser.id == grant.id)
                        )
                        await change.commit()
                    return {"findings": [{"text": "Needs equipment", "sources": [0]}]}

                monkeypatch.setattr(api, "model_json", revoked)
                with pytest.raises(HTTPException) as denied:
                    await api.analyze(past, member, db)
                assert denied.value.status_code == 409
                assert len((await api.detail(req, member, db))["items"]) == 1
                # A project manager can review that project's team, while organization-wide
                # reviews remain personal unless the caller also manages the organization.
                from sqlalchemy import update

                await db.execute(
                    update(ProjectUser)
                    .where(
                        ProjectUser.project_id == seed.project.id,
                        ProjectUser.user_id == member.id,
                    )
                    .values(role=ProjectRole.MANAGER)
                )
                await db.commit()
                target = req.model_copy(update={"members": [seed.owner.id]})
                with pytest.raises(HTTPException) as org_only:
                    await api.heatmap(target, member, db)
                assert org_only.value.status_code == 403
                project_window = target.model_copy(
                    update={"project_id": seed.project.id}
                )
                assert await api.heatmap(project_window, member, db) == []

    asyncio.run(run())


def test_long_period_reviews_each_project_and_validates_citations(monkeypatch):
    async def run():
        seen = []

        async def reply(db, user, data, feature, instructions, payload):
            facts = payload["sources"]
            if isinstance(facts, list):
                seen.extend(r["id"] for r in facts)
                ids = [facts[0]["id"]]
            else:
                ids = [r["id"] for r in facts["references"]][:10]
            return {"findings": [{"text": "Synthetic progress", "sources": ids}]}

        monkeypatch.setattr(api, "model_json", reply)
        d = datetime.now(UTC).date()
        q = api.Question(
            lab_id=uuid4(),
            members=[uuid4()],
            date_from=d,
            date_to=d,
            time_zone="UTC",
            question="Progress",
        )
        rows = [
            {
                "day": d,
                "project": "Test",
                "project_id": i % 2,
                "member": "Test",
                "relation": "attended",
                "title": str(i),
                "excerpt": "",
                "href": "/test",
            }
            for i in range(95)
        ]
        result = await api.review_facts(None, None, q, rows, len(rows))
        assert sorted(seen) == list(range(95))
        assert result

        async def invalid(*args):
            return {"findings": [{"text": "Uncited", "sources": [999]}]}

        monkeypatch.setattr(api, "model_json", invalid)
        with pytest.raises(HTTPException) as error:
            await api.review_facts(None, None, q, rows, len(rows))
        assert error.value.status_code == 502

    asyncio.run(run())


def test_review_uses_selected_organization_ai_settings(monkeypatch):
    from app.config import config
    from app.models.organization_ai import OrganizationAI

    async def run():
        async with database() as sessions:
            first = await seed_analysis(sessions)
            async with sessions() as db:
                user = await db.merge(first.analyst)
                settings = OrganizationAI(
                    organization_id=first.lab.id,
                    model="qwen3.5-flash",
                    enabled=True,
                    encrypted_key="synthetic-capability-only",
                    revision=1,
                )
                db.add(settings)
                await db.flush()
                selection = api.activity.ReviewScope(lab_id=first.lab.id)
                assert (await api.scope(selection, user, db))["ai_enabled"] is True
                settings.enabled = False
                await db.flush()
                options = await api.scope(selection, user, db)
                assert options["ai_enabled"] is False
                assert options["members"][0]["id"] == user.id

    monkeypatch.setattr(config, "AI_ENABLED", True)
    asyncio.run(run())


def test_scope_interpretation_and_model_routing_use_authorized_members(monkeypatch):
    from unittest.mock import AsyncMock

    from app.config import config
    from app.models.organization_ai import OrganizationAI
    from app.models.user import User

    async def run():
        async with database() as sessions:
            seed = await seed_analysis(sessions)
            today = datetime.now(UTC).date()
            async with sessions() as db:
                db.add(
                    OrganizationAI(
                        organization_id=seed.lab.id,
                        enabled=True,
                        model="gpt-4.1",
                        encrypted_key="synthetic",
                        revision=1,
                    )
                )
                await db.commit()
                owner = await db.get(User, seed.owner.id)
                analyst_id = seed.analyst.id
                owner_id = owner.id
                question = api.Question(
                    lab_id=seed.lab.id,
                    project_id=seed.project.id,
                    date_from=today,
                    date_to=today,
                    time_zone="UTC",
                    members=[owner_id],
                    question="How did Synthetic analyst do yesterday?",
                )
                intent = {
                    "member": "Synthetic analyst",
                    "project": None,
                    "date_from": str(today - timedelta(days=1)),
                    "date_to": str(today - timedelta(days=1)),
                }

                async def provider(prompt, name, *, usage_context, max_response_bytes):
                    assert not db.in_transaction()
                    assert name == "gpt-4.1"
                    assert usage_context.tenant_id == str(seed.lab.id)
                    return intent

                quota = AsyncMock()
                monkeypatch.setattr(api, "check_model_usage", quota)
                monkeypatch.setattr(api, "aira_structured_proposal", provider)
                interpreted = await api.interpret(question, owner, db)
                assert interpreted["members"] == [analyst_id]
                assert interpreted["date_from"] == today - timedelta(days=1)
                quota.assert_awaited_once()

                intent.update(
                    member=None, self_requested=True, date_from=None, date_to=None
                )
                self_question = question.model_copy(
                    update={"members": [analyst_id], "question": "What did I do?"}
                )
                assert (await api.interpret(self_question, owner, db))["members"] == [
                    owner_id
                ]

                intent.update(
                    member=None,
                    self_requested=False,
                    member_names=[seed.owner.name, seed.analyst.name],
                )
                team = question.model_copy(
                    update={
                        "question": "Show Synthetic owner and Synthetic analyst in the heatmap"
                    }
                )
                assert (await api.interpret(team, owner, db))["members"] == [
                    owner_id,
                    analyst_id,
                ]
                intent.pop("member_names")

                # The model cannot substitute a different real member that the user never named.
                intent.update(member=seed.owner.name, self_requested=False)
                with pytest.raises(HTTPException) as invented:
                    await api.interpret(question, owner, db)
                assert invented.value.status_code == 422

                # Same display names require a manual choice.
                duplicate = await db.get(User, seed.recorder.id)
                duplicate.name = seed.analyst.name
                await db.commit()
                intent.update(member=seed.analyst.name)
                with pytest.raises(HTTPException) as ambiguous:
                    await api.interpret(question, owner, db)
                assert ambiguous.value.status_code == 422

    monkeypatch.setattr(config, "AI_ENABLED", True)
    asyncio.run(run())


def test_inline_history_reauthorizes_activity_and_never_exposes_raw_chat(monkeypatch):
    async def run():
        async with database() as sessions:
            seed = await seed_analysis(sessions)
            await add_record(sessions, seed, 42, author=seed.analyst)
            today = datetime.now(UTC).date()
            async with sessions() as db:
                analyst = await db.merge(seed.analyst)
                owner = await db.merge(seed.owner)
                thread = ToolThread(id=uuid4(), project=seed.project.id, parent="session")
                window = dict(
                    lab_id=seed.lab.id,
                    project_id=thread.project,
                    date_from=today - timedelta(days=1),
                    date_to=today,
                    time_zone="UTC",
                    members=[analyst.id],
                )
                calendar = history.Heatmap(kind="activity-heatmap", question="Calendar", window=window)
                await history.remember(thread, calendar, analyst, db)
                other = ToolThread(id=uuid4(), project=uuid4())
                with pytest.raises(HTTPException):
                    await history.remember(other, calendar, analyst, db)

                async def stub(*args):
                    return {"findings": [{"text": "Private result", "sources": [0]}]}

                monkeypatch.setattr(api, "model_json", stub)
                await api.analyze(api.Question(**window, question="How did I do?", thread=thread), analyst, db)
                await db.refresh(owner)
                index = await history.recent(analyst, db, Response(), thread.project, "session")
                assert index[0]["id"] == thread.id and "Private" not in str(index)
                assert not await history.recent(analyst, db, Response(), thread.project, "unrelated")
                with pytest.raises(HTTPException):
                    await get_chat(thread.id, db, analyst)
                with pytest.raises(HTTPException):
                    await history.restore(thread.id, owner, db, Response(), thread.project)
                saved = await history.restore(thread.id, analyst, db, Response(), thread.project)
                assert len(saved["turns"]) == 2
                assert "Private result" in str(saved) and "excerpt" not in str(saved)

                async def revoked(*args):
                    return [], []

                monkeypatch.setattr(history, "report_sources", revoked)
                blocked = await history.restore(thread.id, analyst, db, Response(), thread.project)
                assert blocked["turns"] == [{"kind": "unavailable"}]

    asyncio.run(run())


def test_tool_draft_cancel_and_verified_task_link_leave_execution_in_draft():
    from app.routers import research_tasks as tasks

    async def run():
        async with database() as sessions:
            seed = await seed_analysis(sessions)
            async with sessions() as db:
                owner = await db.merge(seed.owner)
                thread = ToolThread(id=uuid4(), project=seed.project.id)
                draft = history.Draft(
                    kind="draft", project_id=thread.project, question="Compare A and B",
                    goal="Compare the two numbers", title="Sample comparison",
                    criteria="Produce a table", stops="Stop if B is missing",
                )
                await history.remember(thread, draft, owner, db)
                restored = await history.restore(thread.id, owner, db, Response(), thread.project)
                assert restored["turns"][0]["title"] == draft.title
                await history.discard(thread.id, owner, db)
                assert not await history.recent(owner, db, Response(), thread.project)
                await history.remember(thread, draft, owner, db)
                data = tasks.ResearchTaskDraft(
                    project_id=thread.project, title=draft.title, goal=draft.goal,
                    success_criteria=[draft.criteria], stop_conditions=[draft.stops],
                )
                preview = await tasks.preview_research_task(data, owner, db)
                created = await tasks.create_research_task(
                    tasks.ResearchTaskCreate(**data.model_dump(), preview_digest=preview["preview_digest"]),
                    owner, db,
                )
                assert created["status"] == "draft"
                assert all(run["status"] == "draft" for run in created["runs"])
                link = history.CreatedTask(kind="research-task-draft", task_id=created["id"])
                await history.remember(thread, link, owner, db)
                checked = await history.restore(thread.id, owner, db, Response(), thread.project)
                assert checked["turns"] == [dict(link.model_dump(mode="json"), title=draft.title)]

    asyncio.run(run())
