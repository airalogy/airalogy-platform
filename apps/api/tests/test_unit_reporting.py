import asyncio
import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.config import config
from app.models.group import Group
from app.models.project_operations import OperationsBook, OperationsEntry, OperationsOrganization
from app.routers import activity_review as api
from app.services.unit_reporting import aggregate, breakdown
from tests.test_record_analysis_postgres import add_record, database, seed_analysis


def test_partition_handles_root_and_differently_owned_children():
    parents = {1: None, 2: 1, 3: 2, 4: None}
    projects = {"direct": None, "a": 1, "b": 3, "c": 4}
    assert breakdown(parents, projects, None, True) == {0: {"direct"}, 1: {"a", "b"}, 4: {"c"}}
    assert breakdown(parents, projects, 1, True) == {0: {"a"}, 2: {"b"}}
    assert breakdown(parents, projects, 1, False) == {0: {"a"}}
    assert breakdown(parents, projects, 0, True) == {0: {"direct"}}
    assert aggregate({"a"}, {}, {"c": {"in": 999}})["finance"] is None


@pytest.mark.skipif(not os.getenv("RESOURCE_TEST_DATABASE_URL"), reason="isolated PostgreSQL required")
def test_unit_reports_and_aira_recheck_scope_and_ledger_permissions(monkeypatch):
    monkeypatch.setattr(config, "LAB_STRUCTURE_MODE", "structured")

    async def run():
        async with database() as sessions:
            seed = await seed_analysis(sessions)
            await add_record(sessions, seed, 42, author=seed.analyst)
            today = datetime.now(UTC).date()
            async with sessions() as db:
                owner = await db.merge(seed.owner)
                analyst = await db.merge(seed.analyst)
                project = await db.merge(seed.project)

                def unit(name, parent=None):
                    return Group(
                        lab_id=seed.lab.id, name=name, uid=uuid4().hex,
                        create_user_id=owner.id, parent_group_id=parent,
                    )

                root, other = unit("Department"), unit("Other")
                db.add_all([root, other])
                await db.flush()
                child = unit("Team", root.id)
                db.add(child)
                await db.flush()
                project.responsible_unit_id = child.id
                db.add(OperationsOrganization(organization_id=seed.lab.id, enabled=True, revision=1))
                db.add(OperationsBook(project_id=project.id, enabled=True, revision=1))
                await db.flush()
                for direction, amount, status, day in [
                    ("in", 12500, "verified", today), ("out", 500, "verified", today),
                    ("out", 900, "pending", today), ("in", 800, "verified", today - timedelta(days=30)),
                ]:
                    db.add(OperationsEntry(
                        id=uuid4(), project_id=project.id, kind="cash", status=status, revision=1,
                        data={"day": day.isoformat(), "direction": direction, "amount": amount},
                        created_by=owner.id,
                    ))
                await db.commit()
                question = api.Question(
                    lab_id=seed.lab.id, unit_id=root.id, question="Review activity",
                    date_from=today - timedelta(days=1), date_to=today, time_zone="UTC",
                )
                result = await api.unit_overview(question, owner, db)
                assert result["total"]["records"] == 1
                assert result["total"]["finance"] == {"books": 1, "inflow": 12500, "outflow": 500}
                assert result["rows"][0]["id"] == child.id
                personal = await api.unit_overview(question, analyst, db)
                assert personal["total"]["finance"] is None
                assert not personal["team"]
                other_question = question.model_copy(update={"unit_id": other.id})
                assert not await api.heatmap(other_question, owner, db)
                with pytest.raises(HTTPException) as denied:
                    await api.scope(other_question.model_copy(update={"project_id": project.id}), owner, db)
                assert denied.value.status_code == 404

                calls = []

                async def stub(db, user, data, feature, instructions, payload):
                    calls.append(feature)
                    assert data.unit_id == root.id
                    assert "12500" not in str(payload)
                    if feature == "activity.review.intent":
                        return {}
                    return {"findings": [{"text": "Progress", "sources": [0]}]}

                monkeypatch.setattr(api, "model_json", stub)
                await api.interpret(question, owner, db)
                review = await api.analyze(question, owner, db)
                assert review["total"] == 1
                assert review["findings"][0]["sources"][0]["project_id"] == project.id
                previous = len(calls)
                await db.refresh(owner)
                assert (await api.analyze(other_question, owner, db))["total"] == 0
                assert len(calls) == previous

    asyncio.run(run())
