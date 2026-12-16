import asyncio
import os
from typing import get_args
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import delete

from app.config import config
from app.models.project import ProjectUser
from app.routers.project_navigation import NavigationChange, Tab, get_navigation, save_navigation
from tests.test_record_analysis_postgres import database, seed_analysis


def test_navigation_accepts_all_sections_and_independent_issues_and_research():
    sections = list(get_args(Tab))
    assert {"project-work", "project-research"} <= set(sections)
    old = [tab for tab in sections if tab != "project-research"]
    assert NavigationChange(pinned=sections, previous=old).pinned == sections
    assert NavigationChange(pinned=["project-research"], previous=old).previous == old


def test_layout_rejects_unknown_duplicate_and_missing_fields():
    for value in (["project-settings"], ["project-work"] * 2, ["external-access"], ["not-a-route"]):
        with pytest.raises(ValidationError):
            NavigationChange(pinned=value, previous=None)
    with pytest.raises(ValidationError):
        NavigationChange(pinned=None)
    assert NavigationChange(pinned=[], previous=None).pinned == []


@pytest.mark.skipif(not os.getenv("RESOURCE_TEST_DATABASE_URL"), reason="Isolated PostgreSQL required")
def test_account_project_isolation_permissions_conflicts_and_reset(monkeypatch):
    monkeypatch.setattr(config, "LAB_STRUCTURE_MODE", "flat")

    async def exercise():
        async with database() as sessions:
            scope = await seed_analysis(sessions)
            second = await seed_analysis(sessions)

            async def read(user, project_id=scope.project.id):
                async with sessions() as db:
                    return await get_navigation(project_id, user, db)

            async def write(user, mode, value, previous=None):
                async with sessions() as db:
                    return await save_navigation(
                        scope.project.id, mode, NavigationChange(pinned=value, previous=previous), user, db,
                    )

            assert (await read(scope.owner))["can_edit_default"]
            assert not (await read(scope.recorder))["can_edit_default"]
            with pytest.raises(HTTPException) as denied:
                await write(scope.recorder, "default", [])
            assert denied.value.status_code == 403
            with pytest.raises(HTTPException) as missing:
                await read(scope.owner, uuid4())
            assert missing.value.status_code == 404

            await write(scope.owner, "default", ["project-protocols"])
            assert (await read(scope.recorder))["default"] == ["project-protocols"]
            await asyncio.gather(*(write(scope.recorder, "personal", []) for _ in range(2)))
            await write(scope.owner, "default", ["project-documents"], ["project-protocols"])
            assert (await read(scope.recorder))["personal"] == []
            assert (await read(scope.owner))["personal"] is None

            # Give the same account a role in a different project.
            async with sessions() as db:
                db.add(ProjectUser(project_id=second.project.id, user_id=scope.recorder.id, role=40, create_user_id=second.owner.id))
                await db.commit()
            assert (await read(scope.recorder, second.project.id))["personal"] is None
            with pytest.raises(HTTPException) as stale:
                await write(scope.recorder, "personal", ["project-operations"], None)
            assert stale.value.status_code == 409
            await write(scope.recorder, "personal", None, [])
            assert (await read(scope.recorder)) == {"default": ["project-documents"], "personal": None, "can_edit_default": False}
            async with sessions() as db:
                await db.execute(delete(ProjectUser).where(ProjectUser.project_id == scope.project.id, ProjectUser.user_id == scope.recorder.id))
                await db.commit()
            for action in (lambda: read(scope.recorder), lambda: write(scope.recorder, "personal", [])):
                with pytest.raises(HTTPException) as revoked:
                    await action()
                assert revoked.value.status_code == 404

    asyncio.run(exercise())
