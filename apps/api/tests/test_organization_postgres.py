"""Real legacy-schema recovery and Organization/Lab API parity; synthetic data only."""

import asyncio
import os
from contextlib import asynccontextmanager
from importlib import import_module
from uuid import uuid4

import httpx
import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from app.config import config
from app.database import get_db_session
from app.models.base import Base
from app.models.lab import Lab, LabUser
from app.models.project import Project
from app.models.user import User
from app.routers import instance, labs, login, organizations, project_guests
from app.routers.depends import create_access_token
from app.services.single_lab import ensure_default_project
from fastapi import FastAPI
from migrations.model_registry import import_models
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from tests.test_record_analysis_postgres import database, seed_analysis

import_models()
pytestmark = pytest.mark.skipif(
    not os.getenv("RESOURCE_TEST_DATABASE_URL"), reason="Isolated PostgreSQL required"
)


@asynccontextmanager
async def client(sessions, *additional_routers):
    app = FastAPI()
    for router in (instance.router, labs.router, organizations.router, *additional_routers):
        app.include_router(router)

    async def session():
        async with sessions() as db:
            yield db

    app.dependency_overrides[get_db_session] = session
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app), base_url="http://test"
    ) as http:
        yield http


def test_historical_upgrade_identity_foreign_keys_and_recovery():
    async def run():
        engine = create_async_engine(os.environ["RESOURCE_TEST_DATABASE_URL"])
        migration = import_module("migrations.versions.0085_organization_foundation")
        try:
            async with engine.connect() as connection:
                tx = await connection.begin()
                try:
                    schema = "org_migration_" + uuid4().hex
                    await connection.execute(text(f"CREATE SCHEMA {schema}"))
                    await connection.execute(
                        text(f"SET LOCAL search_path TO {schema}, public")
                    )
                    await connection.execute(
                        text(
                            "CREATE TABLE labs (id UUID PRIMARY KEY, name TEXT NOT NULL)"
                        )
                    )
                    await connection.execute(
                        text(
                            "CREATE TABLE projects (id UUID PRIMARY KEY, lab_id UUID REFERENCES labs(id))"
                        )
                    )
                    identity, project = uuid4(), uuid4()
                    await connection.execute(
                        text("INSERT INTO labs VALUES (:id,'Existing laboratory')"),
                        {"id": identity},
                    )
                    await connection.execute(
                        text("INSERT INTO projects VALUES (:id,:lab)"),
                        {"id": project, "lab": identity},
                    )

                    async def apply(direction):
                        def migrate(sync):
                            with Operations.context(MigrationContext.configure(sync)):
                                getattr(migration, direction)()

                        await connection.run_sync(migrate)

                    await apply("upgrade")
                    await apply(
                        "upgrade"
                    )  # Also accepts current metadata on fresh installation.
                    assert (
                        await connection.execute(
                            text("SELECT id, organization_type FROM labs")
                        )
                    ).one() == (identity, "laboratory")
                    assert (
                        await connection.execute(
                            text("SELECT id, lab_id FROM projects")
                        )
                    ).one() == (project, identity)
                    await apply("downgrade")
                    await apply("upgrade")
                    await connection.execute(
                        text("UPDATE labs SET organization_type='company'")
                    )
                    with pytest.raises(RuntimeError, match="Organization types exist"):
                        await apply("downgrade")
                    assert (
                        await connection.scalar(
                            text("SELECT organization_type FROM labs")
                        )
                        == "company"
                    )
                finally:
                    await tx.rollback()
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_invitation_migration_preserves_private_notes_and_blocks_loss_of_names():
    migration = import_module("migrations.versions.0095_invitation_display_name")

    def rehearse(connection):
        connection.execute(
            text("CREATE TEMP TABLE account_tokens (invitation_note text)")
        )
        connection.execute(
            text("INSERT INTO account_tokens VALUES ('Private legacy note')")
        )
        snapshot = text(
            "SELECT invitation_note, invitation_display_name FROM account_tokens"
        )
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()
            assert connection.execute(snapshot).one() == ("Private legacy note", None)
            migration.downgrade()
            migration.upgrade()
            connection.execute(
                text(
                    "UPDATE account_tokens SET invitation_display_name = 'Sample member'"
                )
            )
            with pytest.raises(RuntimeError, match="Preserve invitation display names"):
                migration.downgrade()
            assert connection.execute(snapshot).one() == (
                "Private legacy note",
                "Sample member",
            )

    async def run():
        engine = create_async_engine(os.environ["RESOURCE_TEST_DATABASE_URL"])
        try:
            async with engine.connect() as connection:
                await connection.run_sync(rehearse)
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_canonical_and_legacy_apis_share_permissions_and_identity(monkeypatch):
    async def run():
        async with database() as sessions:
            seed = await seed_analysis(sessions)
            lab = seed.lab
            users = {name: getattr(seed, name) for name in ("owner", "outsider")}
            monkeypatch.setattr(config, "DEPLOYMENT_MODE", "single_organization")
            monkeypatch.setattr(config, "SINGLE_LAB_UID", lab.uid)
            async with client(sessions) as http:
                owner = {"Auth-Token": create_access_token(users["owner"])}
                outsider = {"Auth-Token": create_access_token(users["outsider"])}
                for prefix in ("labs", "organizations"):
                    assert (await http.get(f"/{prefix}/{lab.id}")).status_code == 401
                    assert (
                        await http.get(f"/{prefix}/{lab.id}", headers=outsider)
                    ).status_code == 403
                    denied = await http.put(
                        f"/{prefix}/{lab.id}",
                        headers=outsider,
                        json={"description": "", "organization_type": "university"},
                    )
                    assert denied.status_code == 403
                    read = await http.get(f"/{prefix}/{lab.id}", headers=owner)
                    assert read.status_code == 200, read.text
                    assert read.json()["data"]["id"] == str(lab.id)
                for prefix in ("labs", "organizations"):
                    for value in ("研", "公司", "  AI  "):
                        updated = await http.put(
                            f"/{prefix}/{lab.id}",
                            headers=owner,
                            json={"name": value, "description": ""},
                        )
                        assert updated.status_code == 200, updated.text
                        assert updated.json()["name"] == value.strip()
                    for value in ("", " \t\u3000 ", "研" * 65):
                        rejected = await http.put(
                            f"/{prefix}/{lab.id}",
                            headers=owner,
                            json={"name": value, "description": ""},
                        )
                        assert rejected.status_code == 422, rejected.text
                    preserved = await http.get(f"/{prefix}/{lab.id}", headers=owner)
                    assert preserved.json()["data"]["name"] == "AI"
                member_counts = []
                for path, key in (
                    (f"/labs/{lab.id}/users", "users"),
                    (f"/organizations/{lab.id}/members", "members"),
                ):
                    assert (await http.get(path, headers=outsider)).status_code == 403
                    members = await http.get(path, headers=owner)
                    assert members.status_code == 200, members.text
                    member_counts.append(members.json()["total_count"])
                    assert any(
                        user["id"] == str(users["owner"].id)
                        for user in members.json()[key]
                    )
                    # Additional direct memberships cannot bypass single-instance invitations.
                    assert (
                        await http.post(
                            path,
                            headers=owner,
                            json={"user_id": str(users["outsider"].id), "role": 3},
                        )
                    ).status_code == 403
                assert member_counts[0] == member_counts[1]
                changed = await http.put(
                    f"/organizations/{lab.id}",
                    headers=owner,
                    json={
                        "description": "Synthetic R&D",
                        "organization_type": "university",
                    },
                )
                assert changed.status_code == 200, changed.text
                old = await http.get(f"/labs/{lab.id}", headers=owner)
                assert old.json()["data"]["organization_type"] == "university"
                status = (await http.get("/instance")).json()
                assert status["organization"] == status["lab"]
                assert status["single_organization"] and status["single_lab"]
                assert status["organization"]["id"] == str(lab.id)
                # The single-organization boundary applies to both create APIs.
                payload = {"name": "Another Company", "uid": "other_org", "members": []}
                for prefix in ("labs", "organizations"):
                    assert (
                        await http.post(f"/{prefix}", headers=owner, json=payload)
                    ).status_code == 403
            async with sessions() as db:
                assert (
                    await db.get(Project, seed.project.id)
                ).organization_id == lab.id

    asyncio.run(run())


@pytest.mark.parametrize(
    "confirmed_uid,project_name,expected_name",
    [
        (None, None, "Team Workspace"),  # Older clients keep deployment defaults.
        ("company", "", "General"),
        ("company", " \t\u3000 ", "General"),
        ("company", "  眼镜研发  ", "眼镜研发"),
        ("company", "通用项目", "通用项目"),
        ("company", "General", "General"),
    ],
)
def test_company_bootstrap_private_project_and_legacy_invitation_default(
    monkeypatch, confirmed_uid, project_name, expected_name
):
    async def run():
        url = os.environ["RESOURCE_TEST_DATABASE_URL"]
        admin = create_async_engine(url)
        schema = "org_bootstrap_" + uuid4().hex
        async with admin.begin() as db:
            await db.execute(text(f"CREATE SCHEMA {schema}"))
        engine = create_async_engine(
            url, connect_args={"server_settings": {"search_path": f"{schema},public"}}
        )
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        try:
            async with engine.begin() as db:
                await (
                    await db.execution_options(schema_translate_map={None: schema})
                ).run_sync(Base.metadata.create_all)
            monkeypatch.setattr(config, "DEPLOYMENT_MODE", "single_organization")
            monkeypatch.setattr(config, "INITIAL_ADMIN_TOKEN", "synthetic-setup-code")
            monkeypatch.setattr(config, "SINGLE_LAB_UID", "company")
            monkeypatch.setattr(config, "SINGLE_LAB_DEFAULT_PROJECT_UID", "workspace")
            monkeypatch.setattr(
                config, "SINGLE_LAB_DEFAULT_PROJECT_NAME", "Team Workspace"
            )
            async with client(sessions, login.router) as http:
                status = await http.get("/instance")
                assert status.status_code == 200, status.text
                assert status.json()["default_organization_uid"] == "company"
                assert status.json()["initialized"] is False
                params = {
                    "setup_token": "wrong",
                    "organization_name": "  研  ",
                    "organization_type": "company",
                    "username": "owner",
                    "email": "owner@example.org",
                    "name": "Synthetic Owner",
                    "password": "Synthetic123!",
                    "confirm_password": "Synthetic123!",
                }
                assert (
                    await http.post("/instance/bootstrap", json=params)
                ).status_code == 403
                params["setup_token"] = "synthetic-setup-code"
                for invalid_name in ("AB", "研" * 65):
                    rejected = await http.post(
                        "/instance/bootstrap", json={**params, "project_name": invalid_name}
                    )
                    assert rejected.status_code == 422, rejected.text
                    assert (await http.get("/instance")).json()["initialized"] is False
                stale = await http.post(
                    "/instance/bootstrap",
                    json={**params, "organization_uid": "old_company"},
                )
                assert stale.status_code == 409, stale.text
                assert "identifier has changed" in stale.json()["detail"]
                assert (await http.get("/instance")).json()["initialized"] is False
                same_username = await http.post(
                    "/instance/bootstrap", json={**params, "username": "company"}
                )
                assert same_username.status_code == 400, same_username.text
                assert (await http.get("/instance")).json()["initialized"] is False
                if confirmed_uid is not None:
                    params["organization_uid"] = confirmed_uid
                    del params["email"]
                if project_name is not None:
                    params["project_name"] = project_name
                created = await http.post("/instance/bootstrap", json=params)
                assert created.status_code == 200, created.text
                data = created.json()
                signed_in = await http.post("/signin_by_password", json={
                    "identifier": params["username"], "password": params["password"],
                })
                assert signed_in.status_code == 200, signed_in.text
                assert signed_in.json()["user"]["id"] == data["user"]["id"]
                assert signed_in.json()["user"].get("email") == params.get("email")
                assert (
                    data["organization"]["name"] == params["organization_name"].strip()
                )
                assert data["organization"]["organization_type"] == "company"
                assert data["organization"]["uid"] == "company"
                status = (await http.get("/instance")).json()
                assert status["initialized"] is True
                assert status["organization"]["uid"] == "company"
                assert (
                    await http.post(
                        "/instance/bootstrap", json={**params, "project_name": "Do not rename"}
                    )
                ).status_code == 409
                invitation = instance.CreateInvitationParams(
                    display_name="Member", email="member@example.org"
                )
                assert invitation.project_role.value == 30
                monkeypatch.setattr(config, "DEPLOYMENT_MODE", "single_lab")
                assert (
                    instance.CreateInvitationParams(
                        display_name="Member", email="member@example.org"
                    ).project_role.value
                    == 40
                )
            async with sessions() as db:
                project = (await db.execute(select(Project))).scalar_one()
                assert project.type == 1 and project.uid == "workspace"
                assert project.name == expected_name
                member = (await db.execute(select(LabUser))).scalar_one()
                assert project.organization_id == member.organization_id
                # Reusing the helper with a new default must never rename an existing project.
                preserved = await ensure_default_project(
                    db,
                    await db.get(Lab, project.lab_id),
                    await db.get(User, project.create_user_id),
                    project_name="Another suggested name",
                )
                assert preserved.id == project.id and preserved.name == expected_name
        finally:
            await engine.dispose()
            async with admin.begin() as db:
                await db.execute(text(f"DROP SCHEMA {schema} CASCADE"))
            await admin.dispose()

    asyncio.run(run())


def test_private_invitations_claim_history_and_revocation(monkeypatch):
    from datetime import timedelta
    from urllib.parse import parse_qs, urlsplit
    from uuid import UUID

    from app.models.account_token import AccountToken
    from app.models.lab import LabRole
    from app.services.single_lab import utcnow

    async def run():
        async with database() as sessions:
            seed = await seed_analysis(sessions)
            monkeypatch.setattr(config, "DEPLOYMENT_MODE", "single_organization")
            monkeypatch.setattr(config, "SINGLE_LAB_UID", seed.lab.uid)
            monkeypatch.setattr(
                config, "SINGLE_LAB_DEFAULT_PROJECT_UID", seed.project.uid
            )
            owner = {"Auth-Token": create_access_token(seed.owner)}
            recipient = {"Auth-Token": create_access_token(seed.outsider)}
            member = {"Auth-Token": create_access_token(seed.analyst)}
            async with client(sessions) as http:
                base = "/instance/invitations"

                async def issue(**fields):
                    result = await http.post(
                        base, headers=owner, json={"display_name": "Member", **fields}
                    )
                    assert result.status_code == 200, result.text
                    invite = result.json()
                    token = parse_qs(urlsplit(invite["url"]).query)["token"][0]
                    return invite["id"], base + "/" + token

                for invalid in [
                    {},
                    {"display_name": ""},
                    {"display_name": "　 "},
                    {"display_name": "a" * 256},
                ]:
                    assert (
                        await http.post(base, headers=owner, json=invalid)
                    ).status_code == 422
                first, first_url = await issue(
                    display_name="  合成成员  ", note="Private admin note"
                )
                second, second_url = await issue()
                old, old_url = await issue(email="future@example.org")
                await issue(email="future@example.org")
                expired, expired_url = await issue()
                legacy, _ = await issue()
                old_private, old_private_url = await issue(note="Internal legacy note")
                async with sessions() as db:
                    (await db.get(AccountToken, UUID(expired))).expires_at = (
                        utcnow() - timedelta(seconds=1)
                    )
                    (await db.get(AccountToken, UUID(legacy))).consumed_at = utcnow()
                    (
                        await db.get(AccountToken, UUID(old_private))
                    ).invitation_display_name = None
                    await db.commit()

                for fields in [{"lab_role": 2}, {"project_role": 20}]:
                    assert (
                        await http.post(
                            base, headers=owner, json={"display_name": "Lead", **fields}
                        )
                    ).status_code == 422
                elevated, elevated_url = await issue(
                    lab_role=2, email="lead@example.org"
                )
                assert (
                    await http.post(elevated_url + "/accept", headers=recipient)
                ).status_code == 403
                assert (await http.get(base, headers=member)).status_code == 403
                assert (
                    await http.post(
                        base, headers=member, json={"display_name": "Member"}
                    )
                ).status_code == 403
                assert (
                    await http.post(base + "/" + second + "/revoke", headers=member)
                ).status_code == 403
                for _ in range(2):
                    preview = await http.get(first_url)
                    assert (
                        preview.status_code == 200
                        and "Private admin note" not in preview.text
                        and preview.json()["has_display_name"] is True
                        and "合成成员" not in preview.text
                    )
                assert (
                    await http.post(first_url + "/accept", headers=owner)
                ).status_code == 409
                claims = await asyncio.gather(
                    *(
                        http.post(first_url + "/accept", headers=recipient)
                        for _ in range(2)
                    )
                )
                assert sorted(r.status_code for r in claims) == [200, 404]
                assert (await http.get(second_url)).status_code == 200
                assert (await http.get(old_url)).status_code == 404
                assert (await http.get(expired_url)).status_code == 404
                async with sessions() as db:
                    lab_member = await LabUser.find_by(
                        db,
                        [
                            LabUser.user_id == seed.analyst.id,
                            LabUser.lab_id == seed.lab.id,
                        ],
                    )
                    lab_member.role = LabRole.MANAGER
                    await db.commit()
                assert (
                    await http.post(base + "/" + elevated + "/revoke", headers=member)
                ).status_code == 403
                for _ in range(2):
                    assert (
                        await http.post(base + "/" + second + "/revoke", headers=member)
                    ).status_code == 200
                assert (await http.get(second_url)).status_code == 404
                assert (
                    await http.post(second_url + "/accept", headers=recipient)
                ).status_code == 404
                rows = (await http.get(base, headers=owner)).json()["items"]
                history = {r["id"]: r for r in rows}
                assert history[first]["display_name"] == "合成成员"
                assert history[old_private]["display_name"] is None
                assert history[old_private]["note"] == "Internal legacy note"
                assert history[first]["status"] == "claimed"
                assert history[first]["claimed_by"] == seed.outsider.username
                assert history[first]["note"] == "Private admin note"
                assert history[old]["status"] == history[second]["status"] == "revoked"
                assert history[expired]["status"] == "expired"
                assert (
                    history[legacy]["status"] == "closed"
                    and history[legacy]["claimed_by"] is None
                )
                assert all("url" not in row and "token_hash" not in row for row in rows)

                async with sessions() as db:
                    membership = await LabUser.find_by(
                        db,
                        [
                            LabUser.user_id == seed.outsider.id,
                            LabUser.lab_id == seed.lab.id,
                        ],
                    )
                    assert membership.alias == "合成成员"
                    assert (
                        await db.get(User, seed.outsider.id)
                    ).name == seed.outsider.name
                # Losing a race for membership cannot overwrite the winning alias.
                assert (
                    await http.post(old_private_url + "/accept", headers=recipient)
                ).status_code == 409
                other = await seed_analysis(sessions)
                other_account = {"Auth-Token": create_access_token(other.outsider)}
                assert (
                    await http.post(old_private_url + "/accept", headers=other_account)
                ).status_code == 200
                async with sessions() as db:
                    membership = await LabUser.find_by(
                        db,
                        [
                            LabUser.user_id == other.outsider.id,
                            LabUser.lab_id == seed.lab.id,
                        ],
                    )
                    assert membership.alias is None
                    original = await LabUser.find_by(
                        db,
                        [
                            LabUser.user_id == seed.outsider.id,
                            LabUser.lab_id == seed.lab.id,
                        ],
                    )
                    assert original.alias == "合成成员"

    asyncio.run(run())


def test_external_guest_single_use_link_or_bound_email(monkeypatch):
    from urllib.parse import parse_qs, urlsplit
    from app.models.project_guest import ProjectGuest

    async def run():
        async with database() as sessions:
            seed = await seed_analysis(sessions)
            monkeypatch.setattr(config, "DEPLOYMENT_MODE", "single_organization")
            monkeypatch.setattr(config, "SINGLE_LAB_UID", seed.lab.uid)
            owner = {"Auth-Token": create_access_token(seed.owner)}
            outsider = {"Auth-Token": create_access_token(seed.outsider)}
            path = f"/project-guests/projects/{seed.project.id}/invitations"

            async with client(sessions, login.router, project_guests.router) as http:

                async def issue(**kwargs):
                    result = await http.post(
                        path, headers=owner, json={"display_name": "Visitor", **kwargs}
                    )
                    assert result.status_code == 200, result.text
                    data = result.json()
                    raw = parse_qs(urlsplit(data["url"]).query)["token"][0]
                    return data, raw

                assert (
                    await http.post(
                        path,
                        headers=owner,
                        json={"display_name": "Visitor", "email": "invalid"},
                    )
                ).status_code == 422
                _, bound = await issue(email="designated@example.org")
                assert (
                    await http.post(
                        f"/instance/invitations/{bound}/accept", headers=outsider
                    )
                ).status_code == 403
                invitation, raw = await issue()
                assert invitation["delivery"] == "link"
                info = await http.get(f"/instance/invitations/{raw}")
                assert info.json()["email"] == "" and info.json()["project"][
                    "id"
                ] == str(seed.project.id)
                result = await http.post(
                    f"/instance/invitations/{raw}/accept", headers=outsider
                )
                assert result.status_code == 200, result.text
                assert (
                    await http.post(
                        f"/instance/invitations/{raw}/accept", headers=outsider
                    )
                ).status_code == 404
                another, raw = await issue(email="  ")
                assert (
                    await http.post(
                        f"/instance/invitations/{raw}/accept", headers=outsider
                    )
                ).status_code == 409
                assert (
                    await http.delete(path + "/" + another["id"], headers=owner)
                ).status_code == 200
                assert (
                    await http.get(f"/instance/invitations/{raw}")
                ).status_code == 404

                _, raw = await issue()
                fresh = "guest_" + uuid4().hex[:12]
                signup = await http.post(
                    "/signup",
                    json=dict(
                        invite_token=raw,
                        username=fresh,
                        name="Test collaborator",
                        password="MeetingsTest42!",
                        confirm_password="MeetingsTest42!",
                    ),
                )
                assert signup.status_code == 200, signup.text
                async with sessions() as db:
                    user = await db.scalar(select(User).where(User.username == fresh))
                    assert user.project_guest and user.email is None
                    assert await db.get(ProjectGuest, (user.id, seed.project.id))
                    assert not await db.scalar(
                        select(LabUser.user_id).where(LabUser.user_id == user.id)
                    )

                _, pending = await issue()
                revoked = await http.delete(
                    f"/project-guests/projects/{seed.project.id}/people/{user.id}", headers=owner
                )
                assert revoked.status_code == 200, revoked.text
                assert (await http.get(f"/instance/invitations/{pending}")).status_code == 200

    asyncio.run(run())


def test_single_organization_password_accounts_and_recovery(monkeypatch):
    from urllib.parse import parse_qs, urlsplit

    from app.cli.create_password_reset import create_operator_reset_link

    def raw_token(url):
        return parse_qs(urlsplit(url).query)["token"][0]

    async def run():
        async with database() as sessions:
            seed = await seed_analysis(sessions)
            monkeypatch.setattr(config, "DEPLOYMENT_MODE", "single_organization")
            monkeypatch.setattr(config, "SINGLE_LAB_UID", seed.lab.uid)
            monkeypatch.setattr(config, "SINGLE_LAB_DEFAULT_PROJECT_UID", seed.project.uid)
            owner = {"Auth-Token": create_access_token(seed.owner)}
            password = "Synthetic123!"
            new_password = "Synthetic456!"
            async with client(sessions, login.router) as http:
                async def sign_in(identifier, secret=password):
                    return await http.post("/signin_by_password", json={
                        "identifier": identifier, "password": secret,
                    })

                async def register(invited_email=None, **fields):
                    invitation = await http.post("/instance/invitations", headers=owner, json={
                        "display_name": "Test member", "email": invited_email,
                    })
                    assert invitation.status_code == 200, invitation.text
                    payload = {
                        "username": "member_" + uuid4().hex[:12],
                        "password": password, "confirm_password": password,
                        "invite_token": raw_token(invitation.json()["url"]),
                    }
                    if invited_email:
                        for email_fields in ({}, {"email": "different@example.org"}):
                            assert (await http.post("/signup", json={**payload, **email_fields})).status_code == 403
                    response = await http.post("/signup", json={**payload, **fields})
                    assert response.status_code == 200, response.text
                    return response.json()["user"]

                first = await register()
                assert first["name"] == "Test member"
                second = await register(email="  ", name="Personal name")
                assert second["name"] == "Personal name"
                assert (await sign_in(second["username"])).json()["display_name"] == "Test member"
                assert first["id"] != second["id"]
                for account in (first, second):
                    assert account.get("email") is None
                    response = await sign_in(account["username"])
                    assert response.status_code == 200, response.text
                    assert response.json()["user"]["id"] == account["id"]
                address = f"{uuid4().hex}@example.org"
                linked = await register(invited_email=address, email=address.upper())
                for identifier in (linked["username"], address.upper()):
                    assert (await sign_in(identifier)).json()["user"]["id"] == linked["id"]
                legacy = await http.post("/signin_by_email", json={"email": address, "password": password})
                assert legacy.json()["user"]["id"] == linked["id"]

                reset = await http.post("/instance/password-reset-links", headers=owner, json={"user_id": first["id"]})
                assert reset.status_code == 200, reset.text
                reset_path = "/instance/password-resets/" + raw_token(reset.json()["url"])
                change = {"password": new_password, "confirm_password": new_password}
                assert (await http.post(reset_path, json=change)).status_code == 200
                assert (await http.post(reset_path, json=change)).status_code == 404
                assert (await sign_in(first["username"])).status_code == 400
                assert (await sign_in(first["username"], new_password)).status_code == 200

                async with sessions() as db:
                    owner_account = await db.get(User, seed.owner.id)
                    owner_account.email = None
                    await db.commit()
                operator_url = await create_operator_reset_link(seed.owner.username)
                reset_path = "/instance/password-resets/" + raw_token(operator_url)
                assert (await http.post(reset_path, json=change)).status_code == 200
                assert (await sign_in(seed.owner.username, new_password)).status_code == 200
                with pytest.raises(RuntimeError, match="member not found"):
                    await create_operator_reset_link(seed.outsider.username)

                monkeypatch.setattr(config, "DEPLOYMENT_MODE", "community")
                assert (await sign_in(linked["username"])).status_code == 404
                signup = await http.post("/signup", json={
                    "username": "community_user", "name": "Community member",
                    "password": password, "confirm_password": password,
                })
                assert signup.status_code == 422

    asyncio.run(run())


def test_single_owner_transfer_and_verified_host_recovery(monkeypatch):
    from datetime import timedelta
    from uuid import UUID

    from app.cli.recover_organization_owner import issue
    from app.models.lab import LabRole
    from app.models.organization_ownership import OrganizationOwnerTransfer
    from app.services.account_security import get_auth_version
    from app.services.organization_ownership import membership
    from app.services.single_lab import utcnow

    async def run():
        async with database() as sessions:
            seed = await seed_analysis(sessions)
            monkeypatch.setattr(config, "DEPLOYMENT_MODE", "single_organization")
            monkeypatch.setattr(config, "SINGLE_LAB_UID", seed.lab.uid)
            owner, manager, employee = seed.owner, seed.analyst, seed.recorder
            secret = "SyntheticPass123!"
            async with sessions() as db:
                for user in [owner, manager, employee, seed.outsider]:
                    (await db.get(User, user.id)).password = secret
                (await membership(db, seed.lab.id, manager.id)).role = LabRole.MANAGER
                await db.commit()

            async def auth(user):
                async with sessions() as db:
                    return {"Auth-Token": create_access_token(user, await get_auth_version(db, user.id))}

            original, recipient, ordinary = await auth(owner), await auth(manager), await auth(employee)
            base = "/instance/ownership"
            async with client(sessions) as http:
                async def start(headers, successor, password=secret):
                    return await http.post(base, headers=headers, json={"password": password, "successor_id": str(successor.id)})

                async def accept(id_, headers, password=secret):
                    return await http.post(f"{base}/{id_}/accept", headers=headers, json={"password": password})

                assert (await http.get(base, headers=await auth(seed.outsider))).status_code == 403
                assert (await start(ordinary, manager)).status_code == 403
                assert (await start(original, manager, "incorrect")).status_code == 403
                assert (await start(original, employee)).status_code == 400
                overview = (await http.get(base, headers=original)).json()
                assert [r["id"] for r in overview["candidates"]] == [str(manager.id)]
                assert not (await http.get(base, headers=ordinary)).json()["can_start"]
                result = await start(original, manager)
                assert result.status_code == 200, result.text
                first = result.json()["id"]
                assert (await start(original, manager)).status_code == 409
                assert (await accept(first, original)).status_code == 403
                assert (await accept(first, ordinary)).status_code == 403
                assert (await accept(first, recipient, "incorrect")).status_code == 403
                assert (await http.post(f"{base}/{first}/cancel", headers=recipient)).status_code == 200
                assert (await accept(first, recipient)).status_code == 409

                stale = (await start(original, manager)).json()["id"]
                member_url = f"/organizations/{seed.lab.id}/members/{manager.id}"
                for role in (LabRole.MEMBER, LabRole.MANAGER):
                    changed = await http.put(member_url, headers=original, json={"user_id": str(manager.id), "role": role})
                    assert changed.status_code == 200, changed.text
                assert (await accept(stale, recipient)).status_code == 409

                expired = (await start(original, manager)).json()["id"]
                async with sessions() as db:
                    (await db.get(OrganizationOwnerTransfer, UUID(expired))).expires_at = utcnow() - timedelta(seconds=1)
                    await db.commit()
                assert (await accept(expired, recipient)).status_code == 409
                current = (await start(original, manager)).json()["id"]
                assert (await http.get(base, headers=recipient)).json()["transfers"][0]["is_recipient"]
                attempts = await asyncio.gather(accept(current, recipient), accept(current, recipient))
                assert sum(r.status_code == 200 for r in attempts) == 1
                assert (await http.get(base, headers=original)).status_code in (401, 403)
                assert (await http.get(base, headers=recipient)).status_code in (401, 403)
                former, active = await auth(owner), await auth(manager)
                path = f"/organizations/{seed.lab.id}"
                assert (await http.put(path, headers=former, json={"description": "Former"})).status_code == 403
                assert (await http.put(path, headers=active, json={"description": "New owner"})).status_code == 200
                assert (await http.put(member_url, headers=active, json={"user_id": str(manager.id), "role": LabRole.MEMBER})).status_code == 403
                assert (await http.delete(member_url, headers=active)).status_code == 403
                async with sessions() as db:
                    assert (await db.get(Lab, seed.lab.id)).create_user_id == owner.id
                    assert (await membership(db, seed.lab.id, owner.id)).role == LabRole.MEMBER
                    assert (await membership(db, seed.lab.id, manager.id)).role == LabRole.OWNER

                case = str(await issue(employee.username, "SYNTHETIC-CASE-01"))
                offer = (await http.get(base, headers=ordinary)).json()["transfers"][0]
                assert offer["recovery"] and offer["is_recipient"]
                assert (await accept(case, ordinary)).status_code == 200
                async with sessions() as db:
                    owners = (await db.scalars(select(LabUser.user_id).where(
                        LabUser.lab_id == seed.lab.id, LabUser.role == LabRole.OWNER,
                    ))).all()
                    assert owners == [employee.id]
                    audit = await db.get(OrganizationOwnerTransfer, UUID(case))
                    assert audit.recovery_reference == "SYNTHETIC-CASE-01"
                    assert audit.previous_owner_id == manager.id and audit.closed_by_id == employee.id
                    assert audit.closed_at and audit.status == "accepted"
                monkeypatch.setattr(config, "DEPLOYMENT_MODE", "community")
                assert (await http.get(base, headers=await auth(employee))).status_code == 404
    asyncio.run(run())
