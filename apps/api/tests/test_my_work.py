"""The personal queue follows the existing task, action and approval identities."""

import asyncio
import os
from datetime import UTC, datetime

import pytest
from app.models.research import (
    ResearchAction,
    ResearchApproval,
    ResearchHumanWorkItem,
    ResearchRun,
    ResearchTask,
)
from app.routers.my_work import my_work, readable_projects

from tests.test_record_analysis_postgres import database, seed_analysis


@pytest.mark.skipif(
    not os.getenv("RESOURCE_TEST_DATABASE_URL"), reason="Isolated PostgreSQL required"
)
def test_research_work_queue_with_live_assignment_and_deadline():
    async def run():
        async with database() as sessions:
            seed = await seed_analysis(sessions)
            async with sessions() as db:
                assert seed.project.id in await readable_projects(db, seed.owner, "managed", None)
                assert seed.project.id not in await readable_projects(db, seed.recorder, "managed", None)
                task = ResearchTask(
                    lab_id=seed.lab.id,
                    project_id=seed.project.id,
                    title="Review deliverable",
                    status="review_required",
                    goal="Synthetic",
                    owner_user_id=seed.owner.id,
                    created_by_user_id=seed.owner.id,
                )
                db.add(task)
                await db.flush()
                execution = ResearchRun(
                    task_id=task.id, run_number=1, requested_by_user_id=seed.owner.id
                )
                db.add(execution)
                await db.flush()
                action = ResearchAction(
                    run_id=execution.id,
                    sequence=1,
                    plan_version=1,
                    kind="human_work_item",
                    title="Check deliverable",
                    executor_type="human",
                    preview_digest="test",
                    idempotency_key="test",
                    input_data={"private_payload": "never include this"},
                )
                db.add(action)
                await db.flush()
                item = ResearchHumanWorkItem(
                    action_id=action.id,
                    assignee_user_id=seed.recorder.id,
                    due_at=datetime(2020, 1, 1, 21, tzinfo=UTC),
                )
                approval = ResearchApproval(
                    action_id=action.id,
                    approver_user_id=seed.owner.id,
                    requested_by_user_id=seed.owner.id,
                    preview_digest="test",
                )
                db.add_all([item, approval])
                await db.flush()

                async def queue(user, scope="mine"):
                    return (
                        await my_work(
                            user,
                            db,
                            view="todos",
                            scope=scope,
                            project_id=seed.project.id,
                            time_zone="Asia/Shanghai",
                            page=1,
                            page_size=20,
                        )
                    )["items"]

                assert {r["id"] for r in await queue(seed.owner)} == {
                    task.id,
                    approval.id,
                }
                async def home(user, focus):
                    return await my_work(user, db, view="home", focus=focus, time_zone="Asia/Shanghai")

                assert await my_work(seed.owner, db, view="badge") == {"total": 2}
                assert await my_work(seed.outsider, db, view="badge") == {"total": 0}
                review = await home(seed.owner, "review")
                assert review["total"] == 2
                assert {r["id"] for r in review["todos"]} == {task.id, approval.id}
                assert (await home(seed.recorder, "review"))["total"] == 0
                assert (await home(seed.recorder, "overdue"))["todos"][0]["id"] == item.id
                assert (await home(seed.recorder, "today"))["total"] == 0
                assert (await home(seed.outsider, "all"))["total"] == 0
                assigned = await queue(seed.recorder)
                assert len(assigned) == 1 and assigned[0]["id"] == item.id
                assert assigned[0]["due"].isoformat() == "2020-01-02"
                all_work = await queue(seed.owner, "visible")
                assert all_work[0]["id"] == item.id and len(all_work) == 3
                assert [row["section"] for row in all_work] == ["overdue", "other", "other"]
                assert "private_payload" not in str(all_work)
                assert await queue(seed.outsider, "visible") == []
                item.status = "accepted"
                approval.status = "approved"
                await db.flush()
                assert [r["id"] for r in await queue(seed.owner, "visible")] == [
                    task.id
                ]

    asyncio.run(run())


@pytest.mark.skipif(not os.getenv("RESOURCE_TEST_DATABASE_URL"), reason="Isolated PostgreSQL required")
def test_calendar_personal_isolation_overlap_and_source_deadlines():
    from datetime import date, timedelta
    from uuid import uuid4

    from fastapi import HTTPException
    from pydantic import ValidationError

    from app.routers.my_work import work_calendar
    from app.routers.personal_events import EventChange, EventInput, create_event, delete_event, update_event

    async def run():
        day = date(2026, 3, 8)
        start = datetime(2026, 3, 8, 4, 30, tzinfo=UTC)
        async with database() as sessions:
            seed = await seed_analysis(sessions)
            async with sessions() as db:
                async def window(user=seed.owner, **params):
                    return await work_calendar(user, db, day, day, "America/New_York", **params)

                data = EventInput(title="Overnight", starts_at=start, ends_at=start + timedelta(hours=1))
                with pytest.raises(ValidationError):
                    EventInput(**{**data.model_dump(), "ends_at": start})
                with pytest.raises(ValidationError):
                    EventInput(**{**data.model_dump(), "all_day": True})
                row = await create_event(data, seed.owner, db)
                entry = row["id"]
                assert (await window())["personal"] == [row]
                assert not (await window(seed.recorder))["personal"]
                change = EventChange(**{**data.model_dump(), "title": "Edited"}, expected_revision=1)
                for action in (update_event(entry, change, seed.recorder, db), delete_event(entry, seed.recorder, db, 1)):
                    with pytest.raises(HTTPException) as error:
                        await action
                    assert error.value.status_code == 404
                assert (await update_event(entry, change, seed.owner, db))["revision"] == 2
                with pytest.raises(HTTPException) as error:
                    await delete_event(entry, seed.owner, db, 1)
                assert error.value.status_code == 409
                await delete_event(entry, seed.owner, db, 2)
                for hour in (0, 24):
                    midnight = start.replace(hour=0, minute=0) + timedelta(hours=hour)
                    await create_event(EventInput(title=str(hour), starts_at=midnight,
                        ends_at=midnight + timedelta(days=1), all_day=True), seed.owner, db)
                assert [e["title"] for e in (await window())["personal"]] == ["0"]
                for hours in (None, 1, 24):
                    db.add(ResearchTask(
                        lab_id=seed.lab.id, project_id=seed.project.id,
                        title=str(hours), status="review_required", goal="Synthetic",
                        deadline_at=start + timedelta(hours=hours) if hours else None,
                        owner_user_id=seed.owner.id, created_by_user_id=seed.owner.id,
                    ))
                await db.flush()
                selected = await window(project_ids=str(seed.project.id))
                assert not selected["personal"]
                assert [e["title"] for e in selected["todos"]] == ["1"]
                assert not (await window(seed.recorder))["todos"]
                with pytest.raises(HTTPException) as error:
                    await window(project_ids=f"{seed.project.id},{uuid4()}")
                assert error.value.status_code == 404
                with pytest.raises(HTTPException) as error:
                    await work_calendar(seed.owner, db, day, day + timedelta(days=65))
                assert error.value.status_code == 422

    asyncio.run(run())
