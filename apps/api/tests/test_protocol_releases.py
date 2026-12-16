"""Exercise release reads against isolated storage, never a live bucket."""

import asyncio
import os
import zipfile
from datetime import UTC, datetime, timedelta
from importlib import import_module
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import httpx
import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi import FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.cli import protocol_archives as archives
from app.cli import protocol_sources as maintenance
from app.database import get_db_session
from app.libs import file_storage, protocol_agent
from app.models.project import ProjectRole, ProjectType
from app.models.protocol_version import ProtocolVersion
from app.routers import protocol_versions as api
from app.routers.depends import get_current_user, get_optional_current_user
from app.services import protocol_releases as releases
from app.services import protocol_sources as sources


@pytest.fixture()
def bucket(monkeypatch):
    objects = {}

    async def upload(key, file, **kwargs):
        objects[key] = Path(file).read_bytes()

    async def download(key, path):
        Path(path).write_bytes(objects[key])

    async def copy(src, dst):
        objects[dst] = objects[src]

    async def exists(key):
        return key in objects

    async def listing(prefix, **kwargs):
        return [
            SimpleNamespace(
                object_name=key, last_modified=datetime.now(UTC) - timedelta(days=10)
            )
            for key in objects
            if key.startswith(prefix)
        ]

    async def remove(key):
        del objects[key]

    for method, impl in {
        "object_exists": exists,
        "upload_file": upload,
        "download_file": download,
        "copy_file": copy,
        "list_dir": listing,
        "delete_file": remove,
    }.items():
        monkeypatch.setattr(file_storage, method, impl)
    return objects


def release(protocol, version, manifest=None):
    return ProtocolVersion(
        id=uuid4(),
        protocol_id=protocol,
        version=version,
        source_manifest=manifest,
        meta_data={"id": "demo"},
        aimd="Test",
        fields={},
        json_schema={},
        assigners={},
        assigner_graph={},
    )


def test_source_download_retries_only_interrupted_reads(tmp_path, monkeypatch):
    download = AsyncMock(side_effect=[RuntimeError("Connection closed."), None])
    monkeypatch.setattr(file_storage, "download_file", download)
    path = tmp_path / "file"
    asyncio.run(sources.download_source("source", path))
    assert download.await_count == 2
    download.reset_mock(side_effect=True)
    download.side_effect = RuntimeError("Missing object")
    with pytest.raises(RuntimeError, match="Missing object"):
        asyncio.run(sources.download_source("source", path))
    assert download.await_count == 1
    download.reset_mock(side_effect=True)
    download.side_effect = ConnectionResetError()
    with pytest.raises(ConnectionResetError):
        asyncio.run(sources.download_source("source", path))
    assert download.await_count == 3


def test_snapshot_reuse_reassembly_integrity_and_fork(tmp_path, bucket):
    async def exercise():
        db, project, protocol = AsyncMock(), uuid4(), uuid4()
        root = tmp_path / "source"
        root.mkdir()
        photo = root / "example.png"
        photo.write_bytes(b"\x89PNG" * 1024)
        rows = []
        for i, (aimd, model) in enumerate(
            [("first", "a"), ("second", "a"), ("second", "b")]
        ):
            (root / "protocol.aimd").write_text(aimd)
            (root / "model.py").write_text(model)
            manifest = await sources.store_directory(db, project, root)
            rows.append(release(protocol, f"1.{i}.0", manifest))
        assert len(bucket) == 5
        assert (
            len({x.source_manifest["files"]["example.png"]["sha256"] for x in rows})
            == 1
        )
        rows[0].lab_uid, rows[0].project_uid = "sample_org", "sample_project"
        assert "source_manifest" not in rows[0].as_dict()
        target = tmp_path / "v1.zip"
        await rows[0].download_package(str(target))
        with zipfile.ZipFile(target) as archive:
            assert archive.read("protocol.aimd") == b"first"
            assert archive.read("example.png") == photo.read_bytes()
        delta = await releases.file_changes(rows[0], rows[-1])
        assert delta["unchanged"] == 1
        assert [x["path"] for x in delta["changes"]] == ["model.py", "protocol.aimd"]
        assert "+second" in delta["changes"][1]["diff"]
        # Even if an old ZIP exists there is no runtime fallback.
        legacy = release(protocol, "0.9.0")
        archive_key = archives.archive_key(protocol, legacy.version, legacy.uid)
        bucket[archive_key] = target.read_bytes()
        with pytest.raises(ValueError, match="manifest missing"):
            await legacy.download_package(str(target))
        legacy.source_manifest = await archives.migrate_archive(project, archive_key)
        assert await releases.file_changes(legacy, rows[-1]) == delta
        assert await sources.reuse_sources(db, project, manifest) == manifest
        fork = await sources.reuse_sources(db, uuid4(), manifest)
        assert fork["project"] != manifest["project"] and len(bucket) == 9
        key = next(iter(sources.entries(manifest)))[2]
        bucket[key] = b"broken"
        with pytest.raises(ValueError, match="integrity"):
            await rows[-1].download_package(str(target))
        await sources.assemble(fork, target)

    asyncio.run(exercise())


def test_release_notes_publish_and_download_via_http(tmp_path, bucket, monkeypatch):
    """Exercise the public multipart and archive responses without running uploaded code."""
    app = FastAPI()
    app.include_router(api.router)
    actor = SimpleNamespace(id=uuid4(), api_key="")
    project = SimpleNamespace(
        id=uuid4(), uid="project", lab_id=uuid4(), deleted_at=None
    )
    lab = SimpleNamespace(uid="org")
    db = AsyncMock()
    created = []

    def add(row):
        row.id = uuid4()
        created.append(row)

    db.add = Mock(side_effect=add)
    app.dependency_overrides[get_db_session] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: actor
    app.dependency_overrides[get_optional_current_user] = lambda: actor
    monkeypatch.setattr(api.config, "PROTOCOL_DIR", str(tmp_path))
    monkeypatch.setattr(api.Project, "find", AsyncMock(return_value=project))
    monkeypatch.setattr(api.Lab, "find", AsyncMock(return_value=lab))
    monkeypatch.setattr(api.Protocol, "find_by", AsyncMock(return_value=None))
    monkeypatch.setattr(api.ProtocolVersion, "exists", AsyncMock(return_value=False))
    monkeypatch.setattr(api.Embedding, "add_resource", AsyncMock())
    monkeypatch.setattr(
        api, "check_user_permission", AsyncMock(return_value=ProjectRole.OWNER)
    )
    monkeypatch.setattr(
        api,
        "protocol_exec",
        AsyncMock(
            return_value={
                "success": True,
                "data": {
                    "meta_data": {"id": "demo", "version": "1.0.0", "name": "Demo"},
                    "json_schema": {},
                    "assigners": {},
                    "assigner_graph": {},
                    "fields": {},
                    "aimd": "# Demo",
                },
            }
        ),
    )
    stream = BytesIO()
    with zipfile.ZipFile(stream, "w") as z:
        z.writestr("protocol.aimd", "# Demo")
        z.writestr("image.png", b"image")
        z.writestr(".env", "excluded")
    files = {"file": ("demo.zip", stream.getvalue(), "application/zip")}

    async def exercise():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            form = {"project_id": str(project.id), "release_notes": "x" * 301}
            assert (
                await client.post("/protocols", files=files, data=form)
            ).status_code == 422
            assert not created
            form["release_notes"] = "  Notes  "
            response = await client.post("/protocols", files=files, data=form)
            assert response.status_code == 200, response.text
            protocol, version = created
            assert version.meta_data["release_notes"] == "Notes"
            assert version.source_manifest["project"] == str(project.id)
            assert set(version.source_manifest["files"]) == {
                "protocol.aimd",
                "image.png",
            }
            assert len(bucket) == 2 and all(
                k.startswith(sources.PREFIX) for k in bucket
            )
            work = tmp_path / version.package_name
            assert not work.exists()
            await asyncio.gather(
                *(protocol_agent.download_package(version) for _ in range(2))
            )
            assert (work / "image.png").read_bytes() == b"image"
            assert (work / "protocol.aimd").read_text() == "# Demo"
            monkeypatch.setattr(api.Protocol, "find", AsyncMock(return_value=protocol))
            monkeypatch.setattr(
                api.ProtocolVersion, "find_by", AsyncMock(return_value=version)
            )
            path = (
                f"/protocols/{protocol.id}/download_package?download=true&version=1.0.0"
            )
            result = await client.get(path)
            assert result.status_code == 200
            assert "no-store" in result.headers["cache-control"]
            with zipfile.ZipFile(BytesIO(result.content)) as z:
                assert z.read("protocol.aimd") == b"# Demo"
                assert z.read("image.png") == b"image"
            link = (await client.get(path.replace("true", "false"))).json()["url"]
            assert f"/source-download/{version.id}?" in link
            signed = link.split("/api")[1]
            assert (await client.get(signed)).content == result.content
            assert (await client.get(signed + "0")).status_code == 403
            assert (
                await client.get(signed.replace(str(version.id), str(uuid4())))
            ).status_code == 403
            assert len(bucket) == 2
            bucket[next(iter(bucket))] = b"corrupt"
            assert (await client.get(path)).status_code == 503
            work.rename(tmp_path / "previous")
            with pytest.raises(ValueError):
                await protocol_agent.prepare_protocol_package(version)
            assert not work.exists()

    asyncio.run(exercise())


def test_presigned_download_is_short_lived_and_bound_to_a_single_version(monkeypatch):
    from urllib.parse import parse_qs, urlparse

    row = release(uuid4(), "1.0.0")
    params = parse_qs(urlparse(sources.temporary_url(row)).query)
    expires, signature = int(params["expires"][0]), params["signature"][0]
    assert sources.valid_download(row.protocol_id, row.id, expires, signature)
    assert not sources.valid_download(uuid4(), row.id, expires, signature)
    assert not sources.valid_download(row.protocol_id, row.id, expires + 1, signature)
    monkeypatch.setattr(sources.time, "time", lambda: expires)
    assert not sources.valid_download(row.protocol_id, row.id, expires, signature)


@pytest.mark.parametrize(
    "name", ["../escape", "folder/../other", ".env", "outside.txt", "links/alias"]
)
def test_archive_migration_never_drops_or_follows_members(name, bucket):
    payload = BytesIO()
    with zipfile.ZipFile(payload, "w") as raw:
        raw.writestr("folder/protocol.aimd", b"# Test")
        member = zipfile.ZipInfo(name if name == "outside.txt" else "folder/" + name)
        if name == "links/alias":
            member.external_attr = 0o120777 << 16
        raw.writestr(member, b"original")
    bucket["old.zip"] = payload.getvalue()
    with pytest.raises(ValueError):
        asyncio.run(archives.migrate_archive(uuid4(), "old.zip"))
    assert bucket == {"old.zip": payload.getvalue()}


def test_historical_roundtrip_preserves_source_bytes_and_nested_paths(tmp_path, bucket):
    payload = BytesIO()
    expected = {
        "protocol.aimd": b"old\r\n",
        "images/a.png": bytes(range(256)),
        "tmp_aimd_model.py": b"historical generated model",
    }
    with zipfile.ZipFile(payload, "w") as archive:
        for key, data in expected.items():
            archive.writestr(f"wrapped/{key}", data)
    bucket["old.zip"] = payload.getvalue()
    project = uuid4()
    manifest = asyncio.run(archives.migrate_archive(project, "old.zip"))
    assert asyncio.run(archives.migrate_archive(project, "old.zip")) == manifest
    assert len(bucket) == len(expected) + 1
    destination = tmp_path / "new.zip"
    asyncio.run(sources.assemble(manifest, destination))
    with zipfile.ZipFile(destination) as archive:
        assert {key: archive.read(key) for key in archive.namelist()} == expected
    key = next(iter(sources.entries(manifest)))[2]
    bucket[key] = b"bad"
    with pytest.raises(ValueError, match="integrity"):
        asyncio.run(archives.migrate_archive(project, "old.zip"))
    assert bucket["old.zip"] == payload.getvalue()


def test_concurrent_executor_reads_wait_for_complete_source(monkeypatch):
    async def exercise():
        events = []

        async def download(version):
            events.append("start")
            await asyncio.sleep(0)
            events.append("ready")

        monkeypatch.setattr(protocol_agent, "download_package", download)
        version = release(uuid4(), "1.0.0")
        await asyncio.gather(
            *(protocol_agent.prepare_protocol_package(version) for _ in range(2))
        )
        assert events == ["start", "ready", "start", "ready"]

    asyncio.run(exercise())


@pytest.mark.parametrize(
    "name", ["", "../x", "/foo", ".env", "a/../b", "a//b", "a/.key", "a\\b"]
)
def test_reject_unsafe_sources(name):
    with pytest.raises(ValueError):
        sources.checked_path(name)


def test_comparison_never_bypasses_protocol_access(monkeypatch):
    db = AsyncMock()
    monkeypatch.setattr(releases, "context", AsyncMock(side_effect=HTTPException(403)))
    with pytest.raises(HTTPException):
        asyncio.run(releases.compare_releases(db, None, uuid4(), "1.0.0", "1.0.1"))
    with pytest.raises(HTTPException):
        asyncio.run(releases.source_usage(db, None, uuid4()))
    db.execute.assert_not_awaited()
    db.scalars.assert_not_awaited()


@pytest.mark.skipif(
    not os.getenv("RESOURCE_TEST_DATABASE_URL"), reason="Isolated PostgreSQL required"
)
def test_publish_with_executor_and_real_project_roles(monkeypatch, tmp_path, bucket):
    from fastapi import BackgroundTasks, UploadFile
    from starlette.datastructures import Headers

    from tests.test_record_analysis_postgres import add_record, database, seed_analysis

    monkeypatch.setattr(api.config, "LAB_STRUCTURE_MODE", "flat")
    monkeypatch.setattr(api.config, "PROTOCOL_RUN_ENV", "local")
    monkeypatch.setattr(api.config, "PROTOCOL_DIR", str(tmp_path))
    monkeypatch.chdir(Path(__file__).resolve().parents[1])

    def package(uid, version):
        content = BytesIO()
        with zipfile.ZipFile(content, "w") as archive:
            archive.writestr(
                "protocol.aimd", "# Test " + version + "\n\n{{var|note: str}}\n"
            )
            archive.writestr(
                "protocol.toml",
                f'[airalogy_protocol]\nid="{uid}"\nversion="{version}"\nname="Example"\n',
            )
            archive.writestr("image.png", b"synthetic image")
        content.seek(0)
        return UploadFile(
            content,
            filename="test.zip",
            headers=Headers({"Content-Type": "application/zip"}),
        )

    async def exercise():
        async with database() as sessions:
            scope = await seed_analysis(sessions)
            await add_record(sessions, scope, 1, author=scope.recorder)
            await add_record(sessions, scope, 2, number=2)
            protocol_id = scope.protocol.id
            actor = SimpleNamespace(id=scope.owner.id, api_key="")
            async with sessions() as db:
                first = await db.get(ProtocolVersion, scope.version.id)
                first.source_manifest = await sources.store_files(
                    db, scope.project.id, {"protocol.aimd": first.aimd}
                )
                await db.commit()
                for version in ("2.0.0", "2.1.0"):
                    await api.save_protocol_package(
                        actor,
                        db,
                        package(scope.protocol.uid, version),
                        BackgroundTasks(),
                        scope.project.id,
                        protocol_id=protocol_id,
                        release_notes=version,
                    )
            async with sessions() as db:
                history = await releases.release_history(db, scope.owner, protocol_id)
                assert history["can_edit"] and history["versions"][-1]["records"] == 2
                assert history["versions"][0]["notes"] == "2.1.0"
                restricted = await releases.release_history(
                    db, scope.recorder, protocol_id
                )
                assert (
                    not restricted["can_edit"]
                    and restricted["versions"][-1]["records"] == 1
                )
                with pytest.raises(HTTPException) as denied:
                    await releases.source_usage(db, scope.recorder, protocol_id)
                assert denied.value.status_code == 403
                usage = await releases.source_usage(db, scope.owner, protocol_id)
                assert usage["versions"] == 3 and "archives" not in usage
                assert usage["logical_bytes"] - usage["unique_bytes"] == len(
                    b"synthetic image"
                )
                delta = await releases.compare_releases(
                    db, actor, protocol_id, "2.0.0", "2.1.0"
                )
                assert [c["path"] for c in delta["files"]["changes"]] == [
                    "protocol.aimd",
                    "protocol.toml",
                ]
                for endpoint in (releases.release_history, releases.source_usage):
                    with pytest.raises(HTTPException):
                        await endpoint(db, scope.outsider, protocol_id)
                with pytest.raises(HTTPException):
                    await releases.compare_releases(
                        db, scope.outsider, protocol_id, "2.0.0", "2.1.0"
                    )
                row = await ProtocolVersion.find_by(
                    db,
                    [
                        ProtocolVersion.protocol_id == protocol_id,
                        ProtocolVersion.version == "2.0.0",
                    ],
                )
                await protocol_agent.prepare_protocol_package(row)
                validation = await protocol_agent.protocol_exec(
                    "var_validate", row.package_name, {"note": "ok"}
                )
                assert validation["success"], validation.get("message")

    asyncio.run(exercise())


@pytest.mark.skipif(
    not os.getenv("RESOURCE_TEST_DATABASE_URL"), reason="Isolated PostgreSQL required"
)
def test_migration_counts_comparison_and_recovery(monkeypatch, tmp_path, bucket):
    async def exercise():
        engine = create_async_engine(os.environ["RESOURCE_TEST_DATABASE_URL"])
        migration = import_module("migrations.versions.0116_protocol_sources")
        schema = "releases_" + uuid4().hex
        try:
            async with engine.connect() as conn:
                txn = await conn.begin()
                try:
                    await conn.execute(text(f"CREATE SCHEMA {schema}"))
                    await conn.execute(text(f"SET LOCAL search_path TO {schema}"))

                    async def run(operation):
                        def apply(sync):
                            with Operations.context(MigrationContext.configure(sync)):
                                getattr(migration, operation)()

                        await conn.run_sync(apply)

                    await conn.execute(
                        text("""CREATE TABLE protocol_versions(
                        id UUID PRIMARY KEY, protocol_id UUID, version TEXT, meta_data JSON,
                        created_at TIMESTAMP, created_at_utc TIMESTAMPTZ, created_by_user_id UUID,
                        json_schema JSON, fields JSON, aimd TEXT, assigners JSON, assigner_graph JSON,
                        compatibility_report JSON, migration_manifest JSON)""")
                    )
                    await conn.execute(
                        text("CREATE TABLE users(id UUID, name TEXT, username TEXT)")
                    )
                    await conn.execute(
                        text(
                            "CREATE TABLE lab_users(lab_id UUID, user_id UUID, alias TEXT)"
                        )
                    )
                    await conn.execute(
                        text(
                            "CREATE TABLE records(id UUID, protocol_id UUID, user_id UUID, protocol_version TEXT, deleted_at TIMESTAMP)"
                        )
                    )
                    await conn.execute(
                        text(
                            "CREATE TABLE protocols(id UUID PRIMARY KEY, project_id UUID)"
                        )
                    )
                    await run("upgrade")
                    await run("downgrade")
                    await run("upgrade")
                    project = SimpleNamespace(
                        id=uuid4(), type=ProjectType.PRIVATE, lab_id=uuid4()
                    )
                    user, protocol = (
                        SimpleNamespace(id=uuid4()),
                        SimpleNamespace(id=uuid4()),
                    )
                    await conn.execute(
                        text("INSERT INTO users VALUES (:id, 'Example','example')"),
                        {"id": user.id},
                    )
                    await conn.execute(
                        text("INSERT INTO lab_users VALUES (:lab,:id,'Alias')"),
                        {"lab": project.lab_id, "id": user.id},
                    )
                    await conn.execute(
                        text("INSERT INTO protocols VALUES (:id, :project)"),
                        {"id": protocol.id, "project": project.id},
                    )
                    record = uuid4()
                    await conn.execute(
                        text("INSERT INTO records VALUES (:id,:p,:u,'1.10.0',null)"),
                        [
                            {"id": record, "p": protocol.id, "u": user.id},
                            {"id": record, "p": protocol.id, "u": user.id},
                            {"id": uuid4(), "p": protocol.id, "u": uuid4()},
                        ],
                    )
                    monkeypatch.setattr(
                        releases, "context", AsyncMock(return_value=(project, protocol))
                    )
                    access = AsyncMock(return_value=ProjectRole.OWNER)
                    monkeypatch.setattr(releases, "check_user_permission", access)
                    async with AsyncSession(
                        bind=conn,
                        expire_on_commit=False,
                        join_transaction_mode="create_savepoint",
                    ) as db:
                        (tmp_path / "example.png").write_bytes(b"image" * 10)
                        for i in [2, 10]:
                            (tmp_path / "protocol.aimd").write_text(f"# version {i}")
                            version = release(
                                protocol.id,
                                f"1.{i}.0",
                                await sources.store_directory(db, project.id, tmp_path),
                            )
                            version.created_by_user_id = user.id
                            version.json_schema = {
                                "vars": {
                                    "type": "object",
                                    "properties": {"x": {"type": "string"}}
                                    if i == 10
                                    else {},
                                }
                            }
                            db.add(version)
                            protocol.latest_version = version.version
                        await db.commit()
                        with pytest.raises(RuntimeError, match="Materialize"):
                            await run("downgrade")
                        history = await releases.release_history(db, user, protocol.id)
                        assert history["versions"][0]["publisher"] == "Alias"
                        assert history["versions"][0]["version"] == "1.10.0"
                        assert history["versions"][0]["records"] == 2
                        usage = await releases.source_usage(db, user, protocol.id)
                        assert usage["versions"] == 2 and "archives" not in usage
                        assert usage["entries"] == 4 and len(usage["files"]) == 3
                        assert usage["logical_bytes"] - usage["unique_bytes"] == 50
                        assert usage["files"][0]["uses"] == [
                            {"path": "example.png", "version": "1.10.0"},
                            {"path": "example.png", "version": "1.2.0"},
                        ]
                        assert str(project.id) not in str(usage)
                        access.side_effect = [ProjectRole.RECORDER, HTTPException(403)]
                        own = await releases.release_history(db, user, protocol.id)
                        assert (
                            not own["can_edit"] and own["versions"][0]["records"] == 1
                        )
                        access.side_effect = HTTPException(403)
                        denied = await releases.release_history(db, user, protocol.id)
                        assert denied["versions"][0]["records"] is None
                        delta = await releases.compare_releases(
                            db, user, protocol.id, "1.10.0", "1.2.0"
                        )
                        assert delta["schema"]["changes"][0]["kind"] == "field_removed"
                        assert delta["files"]["changes"][0]["path"] == "protocol.aimd"
                        await db.commit()
                        key = sources.blob_key(project.id, "1" * 64)
                        bucket[key] = b"unreferenced"
                        assert await maintenance.collect(db, datetime.now(UTC)) == [key]
                        assert await maintenance.collect(
                            db, datetime.now(UTC), set(bucket)
                        ) == [key]
                        assert len(bucket) == 3
                        assert (await maintenance.inspect_sources(db, True))[0] == 2
                        await run("downgrade")
                        assert len(bucket) == 5
                        access.side_effect = None
                        # This is the pre-upgrade schema and original ZIP-only bucket.
                        for key in list(bucket):
                            if key.startswith(sources.PREFIX):
                                del bucket[key]
                        archive_key = archives.archive_key(protocol.id, "1.2.0", "demo")
                        assert await maintenance.preflight(db) == (2, 3, 73)
                        await db.commit()
                        original = bucket.pop(archive_key)
                        with pytest.raises(RuntimeError, match="Repair 1"):
                            await maintenance.preflight(db)
                        await db.commit()
                        with pytest.raises(RuntimeError, match="Restore the original"):
                            async with conn.begin_nested():
                                await run("upgrade")
                        bucket[archive_key] = original
                        await run("upgrade")
                        await run("upgrade")
                        assert len(bucket) == 5
                        assert (await maintenance.inspect_sources(db))[0] == 2
                        assert (
                            await releases.source_usage(db, user, protocol.id) == usage
                        )
                        await db.commit()
                        # A static file copy is retired only when its bytes also match.
                        static = archive_key.rsplit("/", 1)[0] + "/files/example.png"
                        bucket[static] = b"image" * 10
                        count, old = await maintenance.inspect_sources(
                            db, inventory=True
                        )
                        assert count == 2 and len(old) == 3
                        now = datetime.now(UTC)
                        plan = {
                            "type": "protocol-sources-plan-v1",
                            "at": (now - maintenance.GRACE).isoformat(),
                            "deployment": await maintenance.deployment(db),
                            "originals": old,
                            "unused": [],
                        }
                        with pytest.raises(ValueError, match="independent"):
                            await maintenance.apply_plan(db, now, plan)
                        restored = dict(plan, type="protocol-sources-restore-v1")
                        with pytest.raises(ValueError, match="independent"):
                            await maintenance.apply_plan(db, now, plan, restored)
                        restored["deployment"] = {
                            "database": "isolated",
                            "storage": "restored",
                        }
                        with pytest.raises(ValueError, match="seven days"):
                            await maintenance.apply_plan(
                                db, now - timedelta(days=1), plan, restored
                            )
                        bucket[static] = b"wrong"
                        with pytest.raises(ValueError, match="integrity"):
                            await maintenance.apply_plan(db, now, plan, restored)
                        assert len(bucket) == 6
                        bucket[static] = b"image" * 10
                        assert await maintenance.apply_plan(
                            db, now, plan, restored
                        ) == (3, 0)
                        assert await maintenance.apply_plan(
                            db, now, plan, restored
                        ) == (0, 0)
                        assert len(bucket) == 3
                        assert (await maintenance.inspect_sources(db))[0] == 2
                        with pytest.raises(RuntimeError, match="Materialize"):
                            await run("downgrade")
                        await maintenance.inspect_sources(db, True)
                        await run("downgrade")
                        assert bucket[archive_key] == original
                finally:
                    await txn.rollback()
        finally:
            await engine.dispose()

    asyncio.run(exercise())
