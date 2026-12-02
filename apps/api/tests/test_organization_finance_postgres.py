"""Exercise financial transitions through HTTP against a migrated PostgreSQL database."""

import asyncio
import csv
import json
import os
from io import BytesIO, StringIO
from uuid import uuid4
from zipfile import ZipFile

import httpx
import pytest
from fastapi import FastAPI

from sqlalchemy import select

from app.models.lab import LabRole, LabUser
from app.database import get_db_session
from app.routers import labs, organization_finance, project_operations
from tests.test_external_access_postgres import browser
from tests.test_record_analysis_postgres import database, seed_analysis

pytestmark = pytest.mark.skipif(
    not os.getenv("RESOURCE_TEST_DATABASE_URL"), reason="Isolated PostgreSQL required"
)


def test_reimbursement_and_grant_lifecycle():
    asyncio.run(lifecycle())


async def lifecycle():
    async with database() as sessions:
        seed = await seed_analysis(sessions)
        foreign = await seed_analysis(sessions)
        org, project = str(seed.lab.id), str(seed.project.id)
        owner, approver, member = seed.owner, seed.analyst, seed.recorder
        root = "/organization-finance/" + org
        app = FastAPI()
        app.include_router(organization_finance.router)
        app.include_router(project_operations.router)

        async def session():
            async with sessions() as db:
                yield db

        app.dependency_overrides[get_db_session] = session
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app), base_url="http://test"
        ) as client:

            async def call(method, path, who, body=None, status=200, absolute=False):
                response = await client.request(
                    method,
                    path if absolute else root + path,
                    headers=browser(who),
                    json=body,
                )
                assert response.status_code == status, (path, response.text)
                return response.json()

            async def post(path, who, expected=200, **values):
                return await call(
                    "POST", path, who, {"request_id": str(uuid4()), **values}, expected
                )

            async def submit(who, body, files=None, status=200):
                response = await client.post(
                    root + "/claims",
                    headers=browser(who),
                    data={"payload": json.dumps(body)},
                    files=files,
                )
                assert response.status_code == status, response.text
                return response.json().get("id")

            def line(amount, **fields):
                return {
                    "title": "Expense",
                    "amount": amount,
                    "category": "travel",
                    "day": "2026-11-10",
                    **fields,
                }

            async def approved(cid, amounts=None):
                await post(f"/claims/{cid}/review", approver, action="approve")
                await post(
                    f"/claims/{cid}/review", owner, action="verify", amounts=amounts
                )

            async def ledger():
                return await call(
                    "GET",
                    "/project-operations/projects/" + project,
                    owner,
                    absolute=True,
                )

            cfg = {
                "request_id": str(uuid4()),
                "enabled": True,
                "revision": 0,
                "roles": {str(approver.id): "approver", str(owner.id): "finance"},
            }
            assert not (await call("GET", "/settings", owner))["enabled"]
            await call("GET", "", member, status=403)
            await call("PUT", "/settings", member, cfg, 403)
            await call("PUT", "/settings", owner, cfg)
            await call("PUT", "/settings", owner, cfg)
            await call("GET", "", foreign.owner, status=403)
            assert (await call("GET", "", member))["overview"] is None
            assert (await call("GET", "", approver))["overview"] is None
            blank = (await call("GET", "", owner))["overview"]
            assert (
                blank["bank_balance"],
                blank["available"],
                blank["outstanding"],
            ) == (None, None, 0)
            snapshot = {
                "request_id": str(uuid4()),
                "day": "2000-01-01",
                "amount": 0,
                "revision": 0,
            }
            await call("POST", "/bank-balance", member, snapshot, 403)
            await call("POST", "/bank-balance", owner, snapshot)
            await call("POST", "/bank-balance", owner, snapshot)
            assert (await call("GET", "", owner))["overview"]["available"] == 0
            await call(
                "POST",
                "/bank-balance",
                owner,
                {**snapshot, "request_id": str(uuid4())},
                409,
            )
            await post(
                "/bank-balance", owner, amount=-500, revision=1, day=snapshot["day"]
            )
            assert (await call("GET", "", owner))["overview"]["available"] == -500
            await post(
                "/bank-balance", owner, amount=90000, revision=2, day="2026-11-01"
            )
            await post(
                "/bank-balance", owner, 422, amount=10, revision=3, day="2000-01-01"
            )
            await post(
                "/bank-balance", owner, 422, amount=10, revision=3, day="9999-01-01"
            )
            await call(
                "PUT",
                "/project-operations/organizations/" + org,
                owner,
                {"enabled": True, "expected_revision": 0},
                absolute=True,
            )
            await call(
                "PUT",
                "/project-operations/projects/" + project + "/settings",
                owner,
                {"enabled": True, "expected_revision": 0, "grants": {}},
                absolute=True,
            )
            fid = (
                await post(
                    "/funds",
                    owner,
                    name="Microscopy",
                    budget=100000,
                    manager_id=str(approver.id),
                )
            )["id"]
            await post(
                f"/funds/{fid}/receipts",
                owner,
                amount=70000,
                day="2026-11-01",
                reference="in-47",
            )
            await post(
                f"/funds/{fid}/receipts",
                owner,
                409,
                amount=70000,
                day="2026-11-01",
                reference="IN-47",
            )
            assert "budget" not in (await call("GET", "", member))["funds"][0]
            request = {
                "request_id": str(uuid4()),
                "title": "Supplies",
                "lines": [line(30000, project_id=project, fund_id=fid, invoice="I-1")],
            }
            evidence = [("files", ("invoice.pdf", b"test-invoice"))]
            cid = await submit(member, request, evidence)
            assert cid == await submit(member, request, evidence)
            await submit(member, {**request, "request_id": str(uuid4())}, evidence, 409)
            await submit(
                member,
                {
                    **request,
                    "request_id": str(uuid4()),
                    "lines": [line(200, project_id=str(foreign.project.id))],
                },
                status=422,
            )
            c2 = await submit(
                member,
                {
                    "request_id": str(uuid4()),
                    "title": "Hiring travel",
                    "lines": [line(5000)],
                },
            )
            c3 = await submit(
                approver,
                {
                    "request_id": str(uuid4()),
                    "title": "Own travel",
                    "lines": [line(1000)],
                },
            )
            await post(f"/claims/{c3}/review", approver, 403, action="approve")
            await post(f"/claims/{c3}/review", approver, action="withdraw")
            own = (await call("GET", "", member))["claims"]
            assert {c["id"] for c in own} == {cid, c2}
            l1 = next(c for c in own if c["id"] == cid)["lines"][0]["id"]
            l2 = next(c for c in own if c["id"] == c2)["lines"][0]["id"]
            await post("/payments", member, 403, amounts={l1: 500})
            await post("/payments", owner, 409, amounts={l1: 500})
            await approved(cid, {l1: 25000})
            await approved(c2)
            assert (await ledger())["summary"]["unpaid"] == 25000
            req = {"request_id": str(uuid4()), "amounts": {l1: 10000, l2: 5000}}
            pid = (await call("POST", "/payments", owner, req))["id"]
            assert (await call("POST", "/payments", owner, req))["id"] == pid
            await post("/payments", owner, 409, amounts={l1: 1000})
            totals = (await call("GET", "", owner))["overview"]
            assert (
                totals["outstanding"],
                totals["available"],
                totals["inflow_since"],
            ) == (30000, 60000, 0)
            await post(
                f"/funds/{fid}/receipts",
                owner,
                amount=123,
                day="2026-11-02",
                reference="in-48",
            )
            assert (await ledger())["summary"]["paid"] == 0
            await post(
                f"/payments/{pid}/result",
                owner,
                status="failed",
                day="2026-11-11",
                reference="Bank rejected",
            )
            pid = (await post("/payments", owner, amounts=req["amounts"]))["id"]
            result = {
                "request_id": str(uuid4()),
                "status": "paid",
                "day": "2026-11-12",
                "reference": "out-1",
            }
            await call("POST", f"/payments/{pid}/result", owner, result)
            await call("POST", f"/payments/{pid}/result", owner, result)
            totals = (await call("GET", "", owner))["overview"]
            assert (
                totals["outstanding"],
                totals["outflow_since"],
                totals["available"],
            ) == (15000, 15000, 60123)
            book = await ledger()
            assert (
                book["summary"]["direct"],
                book["summary"]["paid"],
                book["summary"]["unpaid"],
            ) == (25000, 10000, 15000)
            change = {
                "request_id": str(uuid4()),
                "entry_id": l1,
                "expected_revision": 1,
                "reason": "void",
                "action": "void",
            }
            await call(
                "POST",
                "/project-operations/projects/" + project + "/entries",
                owner,
                change,
                409,
                True,
            )
            await post(f"/claims/{cid}/booking", owner, day="2026-11-13", voucher="V12")
            await post(f"/claims/{cid}/archive", owner, 409)

            # Two cashiers preparing the final installment cannot both reserve it.
            async def race():
                return await client.post(
                    root + "/payments",
                    headers=browser(owner),
                    json={"request_id": str(uuid4()), "amounts": {l1: 15000}},
                )

            attempts = await asyncio.gather(race(), race())
            assert sorted(r.status_code for r in attempts) == [200, 409]
            pid2 = next(r.json()["id"] for r in attempts if r.status_code == 200)
            await call(
                "POST",
                f"/payments/{pid2}/result",
                owner,
                {**result, "request_id": str(uuid4())},
                409,
            )
            await call(
                "POST",
                f"/payments/{pid2}/result",
                owner,
                {**result, "request_id": str(uuid4()), "reference": "out-2"},
            )
            await post(f"/claims/{cid}/archive", owner)
            view = await call("GET", "", owner)
            fund = view["funds"][0]
            assert (
                fund["available_budget"],
                fund["available_cash"],
                fund["paid"],
                fund["committed"],
            ) == (75000, 45123, 25000, 0)
            assert (await ledger())["summary"]["paid"] == 25000
            audit = next(c for c in view["claims"] if c["id"] == cid)
            assert audit["status"] == "archived" and audit["voucher"] == "V12"
            assert [e["action"] for e in audit["history"]] == [
                "submit",
                "approve",
                "verify",
                "book",
                "archive",
            ]
            file = audit["files"][0]
            response = await client.get(
                root + "/files/" + file["id"], headers=browser(member)
            )
            assert response.content == b"test-invoice"
            await call("GET", "/export", member, status=403)
            response = await client.get(root + "/export", headers=browser(owner))
            assert response.status_code == 200
            with ZipFile(BytesIO(response.content)) as archive:
                assert b"90000" in archive.read("bank-balances.csv")
                assert b"OUT-2" in archive.read("payments.csv")
                assert (
                    archive.read(f"attachments/{audit['number']}/{file['id']}.pdf")
                    == b"test-invoice"
                )
            with ZipFile(BytesIO(response.content)) as archive:
                feedback = list(
                    csv.DictReader(
                        StringIO(archive.read("bookings.csv").decode("utf-8-sig"))
                    )
                )
            unbooked = next(r for r in feedback if r["单据ID"] == c2)
            unbooked.update({"记账日期": "2026-11-14", "凭证号": "V13"})
            booked = next(r for r in feedback if r["单据ID"] == cid)

            async def upload_bookings(rows, who, expected):
                buffer = StringIO()
                writer = csv.DictWriter(buffer, fieldnames=unbooked.keys())
                writer.writeheader()
                writer.writerows(rows)
                result = await client.post(
                    root + "/bookings/import",
                    headers=browser(who),
                    data={"payload": json.dumps({"request_id": str(uuid4())})},
                    files=[
                        (
                            "files",
                            ("bookings.csv", buffer.getvalue().encode("utf-8-sig")),
                        )
                    ],
                )
                assert result.status_code == expected, result.text

            await upload_bookings([unbooked], member, 403)
            await upload_bookings(
                [unbooked, {**booked, "凭证号": "conflict"}], owner, 409
            )
            view = await call("GET", "", owner)
            assert next(c for c in view["claims"] if c["id"] == c2)["voucher"] is None
            await upload_bookings(feedback, owner, 200)
            await upload_bookings(feedback, owner, 200)
            imported = next(
                c for c in (await call("GET", "", owner))["claims"] if c["id"] == c2
            )
            assert (
                imported["voucher"] == "V13" and imported["booked_on"] == "2026-11-14"
            )
            assert sum(e["action"] == "book" for e in imported["history"]) == 1
            # Give a regular organization manager totals only. The original member
            # submitted the invoice and the reviewer is responsible for its fund.
            async with sessions() as db:
                db.add(
                    LabUser(
                        lab_id=seed.lab.id,
                        user_id=seed.outsider.id,
                        role=LabRole.MANAGER,
                        create_user_id=owner.id,
                    )
                )
                await db.commit()
            manager = seed.outsider
            roles = {str(approver.id): "finance"}

            async def config_as(who, revision, status=200, **fields):
                return await call(
                    "PUT",
                    "/settings",
                    who,
                    {
                        "enabled": True,
                        "roles": roles,
                        "revision": revision,
                        "request_id": str(uuid4()),
                        **fields,
                    },
                    status,
                )

            assert (await call("GET", "", manager))["overview"] is None
            assert not (await call("GET", "/settings", manager))["can_manage_grants"]
            await config_as(
                manager, 1, 403, roles={**cfg["roles"], str(manager.id): "finance"}
            )
            await config_as(
                manager, 1, 403, roles=cfg["roles"], overview_viewers=[str(manager.id)]
            )
            await config_as(owner, 1, 422, overview_viewers=[str(foreign.owner.id)])
            await config_as(owner, 1, overview_viewers=[str(manager.id)])
            totals = (await call("GET", "", approver))["overview"]
            assert totals["available"] == 60123
            assert (await call("GET", "", owner))[
                "overview"
            ] == totals  # Owner has no business role.
            await call("POST", "/bank-balance", owner, snapshot, 403)
            await call("GET", "/export", owner, status=403)
            delegated = await call("GET", "", manager)
            assert delegated["overview"] == totals
            assert (
                delegated["role"] is None
                and not delegated["claims"]
                and not delegated["payments"]
            )
            assert set(delegated["funds"][0]) == {"id", "name"}
            await call("GET", "/files/" + file["id"], manager, status=404)
            await call("GET", "/export", manager, status=403)
            await call("POST", "/bank-balance", manager, snapshot, 403)
            await post("/payments", manager, 403, amounts={l1: 1})
            await config_as(owner, 2)  # Existing settings clients omit separate grants.
            assert (await call("GET", "", manager))["overview"] == totals
            await config_as(owner, 3, overview_viewers=[])
            assert (await call("GET", "", manager))["overview"] is None
            await config_as(
                owner,
                4,
                roles={**roles, str(manager.id): "finance"},
                overview_viewers=[str(manager.id)],
            )
            async with sessions() as db:
                membership = await db.scalar(
                    select(LabUser).where(
                        LabUser.lab_id == seed.lab.id, LabUser.user_id == manager.id
                    )
                )
                await labs.remove_membership_access(
                    db, await db.merge(seed.lab), membership, owner
                )
                db.add(
                    LabUser(
                        lab_id=seed.lab.id,
                        user_id=manager.id,
                        role=LabRole.MEMBER,
                        create_user_id=owner.id,
                    )
                )
                await db.commit()
            assert (await call("GET", "", manager))["overview"] is None
            await call(
                "PUT",
                "/settings",
                owner,
                {**cfg, "request_id": str(uuid4()), "revision": 6, "enabled": False},
            )
            await call("GET", "", member, status=403)
            await call("GET", "/files/" + file["id"], member, status=403)
