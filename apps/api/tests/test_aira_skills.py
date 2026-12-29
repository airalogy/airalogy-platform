import asyncio
import json
import os
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from app.main import app
from app.models.chat import ChatModelType
from app.routers import aira_skills as skills
from app.routers.depends import get_current_user
from fastapi import HTTPException
from fastapi.routing import APIRoute


def test_every_skill_points_to_a_registered_authenticated_domain_operation():
    posts = {
        route.path: route
        for route in app.routes
        if isinstance(route, APIRoute) and "POST" in route.methods
    }
    for skill in skills.catalog.values():
        route = posts[skill.path]
        assert get_current_user in [dep.call for dep in route.dependant.dependencies]
        assert skill.scope and skill.description and skill.scenes
        if skill.chat_entry:
            assert skill.mode in {"read", "draft"} and skill.chat_label
        assert bool(skill.chat_label) == skill.chat_entry
    assert len({skill.path for skill in skills.catalog.values()}) == len(skills.catalog)


@pytest.mark.parametrize(
    "reply, expected",
    [
        ({"skill": "research-task-draft"}, "research-task-draft"),
        ({"skill": "activity-review"}, "activity-review"),
        ({"skill": "protocol-draft"}, "protocol-draft"),
        ({"skill": "research-run"}, None),
        ({"skill": "instrument-control-draft"}, None),
        ({"skill": "unknown"}, None),
        ({"skill": None}, None),
        ({}, None),
    ],
)
def test_model_can_only_select_a_chat_entry(monkeypatch, reply, expected):
    async def run():
        user = SimpleNamespace(id=uuid4())
        db = AsyncMock()
        check = AsyncMock()
        monkeypatch.setattr(skills, "check_model_usage", check)
        monkeypatch.setattr(
            skills, "enabled_chat_model_types", lambda: (ChatModelType.BASIC,)
        )

        async def model(prompt, name, *, usage_context, max_response_bytes):
            db.rollback.assert_awaited_once()
            assert usage_context.user_id == str(user.id)
            payload = json.loads(prompt.split("\n", 1)[1])
            assert set(payload["candidates"]) == {
                "activity-review",
                "activity-heatmap",
                "protocol-draft",
                "research-task-draft",
            }
            assert payload["question"] == "Please help organize my research goal"
            return reply

        monkeypatch.setattr(skills, "aira_structured_proposal", model)
        result = await skills.select_skill(
            skills.SelectRequest(
                scene="workspace", question="Please help organize my research goal"
            ),
            user,
            db,
        )
        assert result.skill == expected
        check.assert_awaited_once()

    asyncio.run(run())


def test_missing_project_disabled_model_and_provider_timeout(monkeypatch):
    async def run():
        user = SimpleNamespace(id=uuid4())
        db = AsyncMock()
        model = AsyncMock(side_effect=TimeoutError)
        monkeypatch.setattr(skills, "aira_structured_proposal", model)
        request = skills.SelectRequest(scene="workspace", question="Help me decide")
        with pytest.raises(HTTPException) as error:
            await skills.select_skill(
                request.model_copy(update={"scene": "project"}), user, db
            )
        assert error.value.status_code == 422
        monkeypatch.setattr(skills, "enabled_chat_model_types", lambda: ())
        assert (await skills.select_skill(request, user, db)).skill is None
        model.assert_not_called()
        monkeypatch.setattr(
            skills, "enabled_chat_model_types", lambda: (ChatModelType.BASIC,)
        )
        monkeypatch.setattr(skills, "check_model_usage", AsyncMock())
        assert (await skills.select_skill(request, user, db)).skill is None
        model.assert_awaited_once()

    asyncio.run(run())


@pytest.mark.skipif(
    not os.getenv("RESOURCE_TEST_DATABASE_URL"), reason="isolated PostgreSQL required"
)
def test_discovery_checks_project_and_only_offers_authorized_entries():
    from app.models.project import ProjectRole, ProjectUser
    from sqlalchemy import update

    from tests.test_record_analysis_postgres import database, seed_analysis

    async def run():
        async with database() as sessions:
            seed = await seed_analysis(sessions)
            async with sessions() as db:
                await db.execute(
                    update(ProjectUser)
                    .where(
                        ProjectUser.project_id == seed.project.id,
                        ProjectUser.user_id == seed.analyst.id,
                    )
                    .values(role=ProjectRole.VIEWER)
                )
                await db.commit()
                owner = await db.merge(seed.owner)
                analyst = await db.merge(seed.analyst)
                outsider = await db.merge(seed.outsider)
                available = await skills.list_skills(
                    owner, db, "project", seed.project.id
                )
                assert set(available) == {
                    "survey-note-draft",
                    "activity-review",
                    "activity-heatmap",
                    "project-question",
                    "project-conversation",
                    "project-question",
                    "protocol-draft",
                    "research-task-draft",
                }
                viewer = await skills.list_skills(
                    analyst, db, "project", seed.project.id
                )
                assert (
                    "research-task-draft" not in viewer and "activity-review" in viewer
                )
                assert "protocol-draft" not in viewer
                with pytest.raises(HTTPException) as error:
                    await skills.list_skills(outsider, db, "project", seed.project.id)
                assert error.value.status_code == 403

    asyncio.run(run())


@pytest.mark.skipif(
    not os.getenv("RESOURCE_TEST_DATABASE_URL"), reason="isolated PostgreSQL required"
)
@pytest.mark.parametrize(
    ("locale", "failure", "status_code"),
    [("en-US", TimeoutError, 504), ("zh-CN", ValueError, 502)],
)
def test_task_handoff_uses_the_target_projects_model(
    monkeypatch, locale, failure, status_code
):
    from app.config import config
    from app.models.organization_ai import OrganizationAI
    from app.routers import research_tasks

    from tests.test_record_analysis_postgres import database, seed_analysis

    async def run():
        async with database() as sessions:
            seed = await seed_analysis(sessions)
            async with sessions() as db:
                owner = await db.merge(seed.owner)
                settings = OrganizationAI(
                    organization_id=seed.lab.id,
                    enabled=False,
                    model="gpt-4.1",
                    encrypted_key="synthetic",
                    revision=1,
                )
                db.add(settings)
                await db.flush()
                request = research_tasks.AiraResearchTaskDraftRequest(
                    project_id=seed.project.id,
                    research_question="Prepare a delivery review",
                    locale=locale,
                )
                generate = AsyncMock(side_effect=failure("internal model details"))
                monkeypatch.setattr(
                    research_tasks, "generate_research_task_draft", generate
                )
                with pytest.raises(HTTPException) as disabled:
                    await research_tasks.draft_research_task_with_aira(
                        request, owner, db
                    )
                assert disabled.value.status_code == 409
                generate.assert_not_called()

                settings.enabled = True
                await db.flush()
                with pytest.raises(HTTPException) as error:
                    await research_tasks.draft_research_task_with_aira(
                        request, owner, db
                    )
                assert error.value.status_code == status_code
                assert "internal model details" not in error.value.detail
                generate.assert_awaited_once()
                assert generate.await_args.kwargs["locale"] == locale
                assert generate.await_args.kwargs["model_name"] == "gpt-4.1"
                assert generate.await_args.kwargs["usage_context"].tenant_id == str(
                    seed.lab.id
                )

    monkeypatch.setattr(config, "AI_ENABLED", True)
    asyncio.run(run())


def test_meeting_selection_is_scoped_and_offers_only_transcript_drafting(monkeypatch):
    async def run():
        user, room, lab = SimpleNamespace(id=uuid4()), uuid4(), uuid4()
        db = AsyncMock()
        scope = AsyncMock(return_value=SimpleNamespace(lab_id=lab))
        monkeypatch.setattr(skills, "sources", scope)
        monkeypatch.setattr(skills, "bind_organization", AsyncMock())
        monkeypatch.setattr(skills, "enabled_chat_model_types", lambda: (ChatModelType.BASIC,))
        monkeypatch.setattr(skills, "check_model_usage", AsyncMock())
        model = AsyncMock(return_value={"skill": "meeting-transcript-draft"})
        monkeypatch.setattr(skills, "aira_structured_proposal", model)
        req = skills.SelectRequest(scene="meeting", meeting_id=room, question="Draft minutes for this meeting")
        assert (await skills.select_skill(req, user, db)).skill == "meeting-transcript-draft"
        scope.assert_awaited_once_with(db, user, room, owner=True, initialize=False)
        assert list(json.loads(model.await_args.args[0].split("\n", 1)[1])["candidates"]) == ["meeting-transcript-draft"]
        model.return_value = {"skill": "research-run"}
        assert (await skills.select_skill(req, user, db)).skill is None
        with pytest.raises(HTTPException):
            await skills.select_skill(req.model_copy(update={"meeting_id": None}), user, db)

    asyncio.run(run())
