import asyncio
import os
import time

import httpx
import pytest
from app.config import config
from app.database import get_db_session
from app.models.access_control import AccessGrantAudit
from app.models.lab import LabRole, LabUser
from app.routers import instance_backup, labs
from app.services import backup_console as console
from fastapi import FastAPI
from sqlalchemy import select, update

from tests.test_external_access_postgres import browser
from tests.test_record_analysis_postgres import database, seed_analysis


@pytest.fixture
def mailbox(tmp_path, monkeypatch):
    monkeypatch.setattr(console, "STATE_FILE", tmp_path / "private/state.sqlite3")
    return {"catalog": [{"id": "disk", "name": "Backup B"}], "hour": 2,
            "date": "2026-01-01", "utc_hour": "2026010102", "timezone": "UTC"}


def test_scheduler_persistent_slots_manual_retry_and_revision(mailbox):
    with console.state() as state:
        plan = console.claim(mailbox, state)
        assert plan == {"frequency": "daily", "hour": 2, "days": 7, "weeks": 4, "targets": ["disk"]}
        with pytest.raises(console.Conflict):
            console.queue(console.BackupRequest(), state)
        console.finish({"disk": {"code": "ok", "time": 100, "success": 100}}, state)
    with console.state() as state:
        assert not console.claim(mailbox, state)["targets"]
        console.set_policy(console.PolicyChange(revision=0, frequency="off", targets=["disk"]), state)
        with pytest.raises(console.Conflict):
            console.set_policy(console.PolicyChange(revision=0, targets=["disk"]), state)
        with pytest.raises(console.Conflict):
            console.queue(console.BackupRequest(target="unknown"), state)
        console.queue(console.BackupRequest(target="disk"), state)
    with console.state() as state:
        assert console.claim(mailbox, state)["targets"] == ["disk"]
        console.finish({"disk": {"code": "capture_failed", "time": 110}}, state)
        assert state["last_result"]["disk"]["success"] == 100
        assert not console.claim({**mailbox, "date": "2026-01-02"}, state)["targets"]
        state["heartbeat"] = time.time() - 181
        with pytest.raises(console.Conflict, match="offline"):
            console.queue(console.BackupRequest(), state)


def test_policy_rejects_removed_and_duplicate_targets(mailbox):
    with console.state() as state:
        console.claim(mailbox, state)
        for targets in ([], ["unknown"], ["disk", "disk"]):
            with pytest.raises(console.Conflict):
                console.set_policy(console.PolicyChange(revision=0, targets=targets), state)


@pytest.mark.skipif(not os.getenv("RESOURCE_TEST_DATABASE_URL"), reason="Isolated PostgreSQL required")
def test_owner_and_delegated_backup_management(mailbox, monkeypatch):
    asyncio.run(exercise_backup_access(mailbox, monkeypatch))


async def exercise_backup_access(mailbox, monkeypatch):
    async with database() as sessions:
        seed = await seed_analysis(sessions)
        foreign = await seed_analysis(sessions)
        monkeypatch.setattr(config, "DEPLOYMENT_MODE", "single_organization")
        monkeypatch.setattr(config, "SINGLE_LAB_UID", seed.lab.uid)
        monkeypatch.delenv("BACKUP_OPERATOR_IDS", raising=False)
        async with sessions() as db:
            await db.execute(
                update(LabUser)
                .where(
                    LabUser.lab_id == seed.lab.id, LabUser.user_id == seed.analyst.id
                )
                .values(role=LabRole.MANAGER)
            )
            await db.commit()
        app = FastAPI()
        app.include_router(instance_backup.router)
        app.include_router(labs.router)

        async def db_session():
            async with sessions() as db:
                yield db

        app.dependency_overrides[get_db_session] = db_session
        root = "/instance/backups"
        target = root + "/operators/" + str(seed.analyst.id)
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app), base_url="http://test"
        ) as http:

            async def call(method, path, actor, status=200, data=None):
                response = await http.request(
                    method, path, headers=browser(actor), json=data
                )
                assert response.status_code == status, (path, response.text)
                return response

            assert (await call("GET", root, seed.owner)).json()[
                "access_source"
            ] == "owner"
            for actor in (seed.analyst, seed.recorder, foreign.owner, seed.outsider):
                await call("GET", root, actor, 403)
            await call("PUT", target, seed.analyst, 403, {"enabled": True})
            await call(
                "PUT",
                root + "/operators/" + str(seed.recorder.id),
                seed.owner,
                422,
                {"enabled": True},
            )
            for _ in range(2):
                await call("PUT", target, seed.owner, data={"enabled": True})
            assert (await call("GET", root, seed.analyst)).json()[
                "access_source"
            ] == "delegated"
            assert (await call("GET", root + "/operators", seed.owner)).json()[0][
                "delegated"
            ]
            with console.state() as state:
                console.claim(mailbox, state)
                console.finish(
                    {"disk": {"code": "ok", "time": 100, "success": 100}}, state
                )
            policy = {"revision": 0, "frequency": "off", "targets": ["disk"]}
            await call("PUT", root + "/policy", seed.analyst, data=policy)
            await call("POST", root + "/requests", seed.owner, 202, {})
            await call("PUT", target, seed.owner, data={"enabled": False})
            await call("PUT", root + "/policy", seed.analyst, 403, policy)
            await call("POST", root + "/requests", seed.analyst, 403, {})
            async with sessions() as db:
                actions = list(
                    await db.scalars(
                        select(AccessGrantAudit.action)
                        .where(AccessGrantAudit.lab_id == seed.lab.id)
                        .order_by(AccessGrantAudit.created_at)
                    )
                )
                assert actions == ["created", "revoked"]
            await call("PUT", target, seed.owner, data={"enabled": True})
            member_path = f"/labs/{seed.lab.id}/users/{seed.analyst.id}"
            for role in (LabRole.MEMBER, LabRole.MANAGER):
                await call(
                    "PUT",
                    member_path,
                    seed.owner,
                    data={"user_id": str(seed.analyst.id), "role": role},
                )
                await call("GET", root, seed.analyst, 403)
            monkeypatch.setenv("BACKUP_OPERATOR_IDS", str(seed.analyst.id))
            assert (await call("GET", root, seed.analyst)).json()[
                "access_source"
            ] == "deployment"
            await call("PUT", target, seed.owner, 409, {"enabled": False})
            monkeypatch.setattr(config, "DEPLOYMENT_MODE", "community")
            await call("GET", root, seed.owner, 404)
