import asyncio
import os
from uuid import uuid4

import pytest
from app.config import config
from app.models.research import ResearchTask
from app.routers import (
    knowledge,
    meeting_rooms,
    my_work,
    organization_procurement,
    project_work,
    research_actions,
    research_tasks,
)
from app.routers.depends import create_access_token
from app.services.organization_modules import CATALOG, REGISTRY, module_enabled
from tests.test_organization_postgres import client
from tests.test_project_work import draft, update
from tests.test_record_analysis_postgres import database, seed_analysis


def test_module_contract():
    assert len(REGISTRY) == len(CATALOG)
    entries = [entry for item in CATALOG for entry in item.entries]
    assert len(set(entries)) == len(entries)
    assert all(set(item.requires) < REGISTRY.keys() for item in CATALOG)
    assert REGISTRY["workspace"].control == "fixed"


@pytest.mark.skipif(not os.getenv("RESOURCE_TEST_DATABASE_URL"), reason="Isolated database")
def test_modules_guard_writes_preserve_history_and_check_scope(monkeypatch):
    async def run():
        async with database() as sessions:
            seed = await seed_analysis(sessions)
            lab = seed.lab
            monkeypatch.setattr(config, "DEPLOYMENT_MODE", "single_organization")
            monkeypatch.setattr(config, "SINGLE_LAB_UID", lab.uid)
            owner = {"Auth-Token": create_access_token(seed.owner)}
            member = {"Auth-Token": create_access_token(seed.recorder)}
            outsider = {"Auth-Token": create_access_token(seed.outsider)}
            current = f"/organizations/uid/{lab.uid}/modules"
            base = f"/organizations/{lab.id}/modules/"
            purchase = f"/organization-procurement/{lab.id}"
            rooms = f"/meeting-workspace/organizations/{lab.id}/meeting-rooms"
            async with client(sessions, organization_procurement.router, meeting_rooms.router) as http:
                async def change(key, value, revision, headers=owner):
                    return await http.put(base + key, headers=headers, json={"enabled": value, "revision": revision})

                assert (await http.get(current)).status_code == 401
                assert (await http.get(current, headers=outsider)).status_code == 403
                data = (await http.get(current, headers=member)).json()
                assert data["revision"] == 0 and not data["can_manage"]
                assert (await change("meetings", False, 0, member)).status_code == 403
                for key in ("workspace", "finance", "aira", "unknown"):
                    assert (await change(key, False, 0)).status_code == 422
                request = {"item": "Labels", "quantity": "3", "id": str(uuid4())}
                assert (await http.post(purchase, json=request, headers=member)).is_success
                before = (await http.get(purchase, headers=member)).json()
                assert "Labels" in str(before)
                result = await change("procurement", False, 0)
                assert result.json()["revision"] == 1
                assert (await change("meetings", False, 0)).status_code == 409
                request["id"] = str(uuid4())
                assert (await http.post(purchase, json=request, headers=member)).status_code == 403
                assert (await http.get(purchase, headers=member)).json() == before
                result = await change("meetings", False, 1)
                items = {item["key"]: item for item in result.json()["items"]}
                assert items["feishu"]["missing"] == ["meetings"]
                assert not items["meetings"]["enabled"] and items["work"]["enabled"]
                assert (await http.post(rooms, headers=owner, json={"name": "Test room"})).status_code == 403
                async with sessions() as db:
                    assert not await module_enabled(db, lab.id, "meetings")
                    assert await module_enabled(db, uuid4(), "meetings")
                assert (await change("procurement", True, 2)).status_code == 200
                assert (await http.post(purchase, json=request, headers=member)).is_success
                assert (await change("meetings", True, 3)).is_success
                assert (await http.post(rooms, headers=owner, json={"name": "Test room"})).is_success

    asyncio.run(run())


@pytest.mark.skipif(not os.getenv("RESOURCE_TEST_DATABASE_URL"), reason="Isolated database")
def test_disabled_project_work_is_readable_but_not_actionable_and_personal_papers_remain():
    async def run():
        async with database() as sessions:
            seed = await seed_analysis(sessions)
            owner = {"Auth-Token": create_access_token(seed.owner)}
            base = f"/organizations/{seed.lab.id}/modules/"
            async with client(sessions, project_work.router, my_work.router, knowledge.router) as http:
                async def change(key, value, revision):
                    response = await http.put(
                        base + key, json={"enabled": value, "revision": revision}, headers=owner,
                    )
                    assert response.is_success, response.text

                async def badge():
                    return (await http.get("/my-work?view=badge", headers=owner)).json()["total"]

                async def day_items():
                    url = "/my-work/calendar?date_from=2030-05-15&date_to=2030-05-15"
                    result = await http.get(url, headers=owner)
                    assert result.is_success, result.text
                    return result.json()["todos"]

                body = draft(seed.project, assignee_user_id=str(seed.owner.id),
                             planned_start="2030-05-10", planned_end="2030-05-20")
                response = await http.post("/project-work", json=body, headers=owner)
                assert response.is_success, response.text
                item = response.json()
                path = f"/project-work/{item['id']}"
                patch = update(item, state="in_progress")
                assert await badge() == 1
                spanning, = await day_items()
                assert spanning["id"] == item["id"] and spanning["starts_on"] == "2030-05-10"
                assert spanning["due"] == "2030-05-20"
                await change("work", False, 0)
                assert await day_items() == []
                assert await badge() == 0
                assert (await http.get(path, headers=owner)).json()["revision"] == item["revision"]
                assert (await http.put(path, json=patch, headers=owner)).status_code == 403
                assert (await http.post("/project-work", json=draft(seed.project), headers=owner)).status_code == 403
                await change("work", True, 1)
                assert await badge() == 1
                assert (await http.put(path, json=patch, headers=owner)).is_success

                start_only = draft(seed.project, assignee_user_id=str(seed.owner.id),
                                   planned_start="2030-05-15", planned_end=None)
                response = await http.post("/project-work", json=start_only, headers=owner)
                assert response.is_success, response.text
                scheduled = next(t for t in await day_items() if t["id"] == response.json()["id"])
                assert scheduled["starts_on"] == "2030-05-15" and scheduled["due"] is None

                shared = {"scope_type": "lab", "lab_id": str(seed.lab.id), "name": "Shared"}
                path = "/knowledge/collections"
                assert (await http.post(path, headers=owner, json=shared)).is_success
                await change("literature", False, 2)
                assert (await http.post(path, headers=owner, json={**shared, "name": "Second"})).status_code == 403
                personal = {"scope_type": "personal", "name": "Reading"}
                assert (await http.post(path, headers=owner, json=personal)).is_success

    asyncio.run(run())


@pytest.mark.skipif(not os.getenv("RESOURCE_TEST_DATABASE_URL"), reason="Isolated database")
def test_automation_blocks_launch_and_extra_actions_but_keeps_task_history():
    async def run():
        async with database() as sessions:
            seed = await seed_analysis(sessions)
            owner = {"Auth-Token": create_access_token(seed.owner)}
            task = ResearchTask(
                id=uuid4(), lab_id=seed.lab.id, project_id=seed.project.id,
                title="Local example", goal="Check visibility",
                owner_user_id=seed.owner.id, created_by_user_id=seed.owner.id,
            )
            path = f"/research-tasks/{task.id}"
            async with sessions() as db:
                db.add(task)
                await db.commit()
            async with client(sessions, research_tasks.router, research_actions.router) as http:
                result = await http.put(
                    f"/organizations/{seed.lab.id}/modules/automation",
                    json={"enabled": False, "revision": 0}, headers=owner,
                )
                assert result.is_success
                for action in ("start", "resume"):
                    result = await http.post(
                        f"{path}/{action}", headers=owner, json={"expected_revision": 1},
                    )
                    assert result.status_code == 403 and "automation" in result.text
                result = await http.post(
                    f"{path}/wait-actions/preview", headers=owner,
                    json={"title": "Wait", "event_key": "test-event", "expected_event_type": "done",
                          "idempotency_key": "example-key"},
                )
                assert result.status_code == 403 and "automation" in result.text
                result = await http.get(path, headers=owner)
                assert result.is_success and result.json()["status"] == "draft"

    asyncio.run(run())
