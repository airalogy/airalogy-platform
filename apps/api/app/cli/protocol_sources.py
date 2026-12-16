"""Verify sources, rebuild rollback archives or retire verified redundant objects."""

import argparse
import asyncio
import hashlib
import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

from sqlalchemy import select, text

from app.cli.protocol_archives import (
    archive_key,
    inspect_archive,
    redundant_objects,
    verify_version,
)
from app.config import config
from app.database import sessionmanager
from app.libs import file_storage as store
from app.models.protocol import Protocol
from app.models.protocol_version import ProtocolVersion
from app.services.protocol_sources import PREFIX, entries, lock_sources

GRACE = timedelta(days=7)


async def preflight(db):
    """Read the pre-0116 schema directly. Report all failures before cutover."""
    rows = (
        await db.execute(
            text("""
        SELECT v.id, v.protocol_id, v.version, v.meta_data->>'id' AS uid, p.project_id
        FROM protocol_versions v LEFT JOIN protocols p ON p.id = v.protocol_id
        ORDER BY v.id
    """)
        )
    ).all()
    seen = set()
    total = failed = 0
    for row in rows:
        try:
            if row.project_id is None:
                raise ValueError("Protocol has no project")
            files, _ = await inspect_archive(
                archive_key(row.protocol_id, row.version, row.uid)
            )
            for item in files.values():
                unique = (row.project_id, item["sha256"])
                if unique not in seen:
                    seen.add(unique)
                    total += item["size"]
        except Exception as exc:  # noqa: BLE001 - list every blocker without printing provider credentials
            failed += 1
            print(f"Unavailable Protocol version {row.id} ({type(exc).__name__})")
    if failed:
        raise RuntimeError(f"Repair {failed} source archives before upgrading")
    return len(rows), len(seen), total


async def referenced(db, project):
    # Include soft-deleted Protocols and all historical versions.
    rows = await db.scalars(
        select(ProtocolVersion.source_manifest).where(
            ProtocolVersion.source_manifest["project"].astext == str(project)
        )
    )
    return {key for m in rows for _, _, key in entries(m)}


async def candidates(now):
    groups = {}
    for obj in await store.list_dir(PREFIX, recursive=True):
        key = getattr(obj, "object_name", None) or obj.key
        if not obj.last_modified or obj.last_modified > now - GRACE:
            continue
        if re.fullmatch(PREFIX + r"[\da-f-]{36}/sha256/[\da-f]{2}/[\da-f]{64}", key):
            project = str(UUID(key.split("/")[1]))
            groups.setdefault(project, set()).add(key)
    return groups


async def collect(db, now, approved=None):
    unused = []
    for project, keys in (await candidates(now)).items():
        async with db.begin():
            await lock_sources(db, project)
            keys -= await referenced(db, project)
            for key in sorted(keys):
                if approved is None:
                    unused.append(key)
                elif key in approved:
                    await store.delete_file(key)
                    unused.append(key)
    return unused


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


async def deployment(db):
    backend = store.default_storage_backend()
    endpoint = config.MINIO_ENDPOINT if backend == "minio" else config.OSS_ENDPOINT
    async with db.begin():
        database = await db.scalar(
            text("SELECT current_database() || '/' || current_schema()")
        )
    return {
        "storage": fingerprint([backend, endpoint, store.default_storage_namespace()]),
        "database": fingerprint(
            [db.get_bind().engine.url.host, db.get_bind().engine.url.port, database]
        ),
    }


async def inspect_sources(db, materialize=False, *, inventory=False):
    async with db.begin():
        ids = (await db.scalars(select(ProtocolVersion.id))).all()
    originals = {}
    for identity in ids:
        async with db.begin():
            version, project = (
                await db.execute(
                    select(ProtocolVersion, Protocol.project_id)
                    .join(Protocol, ProtocolVersion.protocol_id == Protocol.id)
                    .where(ProtocolVersion.id == identity)
                    .execution_options(populate_existing=True)
                )
            ).one()
            await verify_version(version, project, materialize=materialize)
            if inventory:
                for key, sha in (await redundant_objects(version)).items():
                    originals[key] = {
                        "sha256": sha,
                        "version": str(version.id),
                        "manifest": fingerprint(version.source_manifest),
                    }
    return len(ids), originals


def save_report(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, indent=2)


async def apply_plan(db, now, plan, restored=None):
    if (
        plan["type"] != "protocol-sources-plan-v1"
        or plan["deployment"] != await deployment(db)
        or datetime.fromisoformat(plan["at"]) > now - GRACE
    ):
        raise ValueError("Use a plan from this deployment at least seven days old")
    originals = plan["originals"]
    if originals and (
        not restored
        or restored["type"] != "protocol-sources-restore-v1"
        or any(
            restored["deployment"][k] == plan["deployment"][k]
            for k in ("storage", "database")
        )
        or any(
            restored["originals"].get(key) != item for key, item in originals.items()
        )
    ):
        raise ValueError(
            "Verify the same archives in an independent restored database and bucket first"
        )
    # Maintenance window: complete the full readback before deleting anything.
    # Never use paths from a plan directly. Missing objects allow safe resumption.
    _, current = await inspect_sources(db, inventory=bool(originals))
    eligible = current.keys() & originals.keys()
    if any(current[key] != originals[key] for key in eligible):
        raise ValueError("Originals changed since planning")
    for key in sorted(eligible):
        await store.delete_file(key)
    unused = await collect(db, now, set(plan["unused"]))
    return len(eligible), len(unused)


async def run(args):
    from migrations.model_registry import import_models

    import_models()
    now = datetime.now(UTC)
    async with sessionmanager.session() as db:
        if args.preflight:
            versions, objects, size = await preflight(db)
            print(
                f"{versions} archives, {objects} unique project files, {size} source bytes. No writes."
            )
            return
        if args.apply:
            plan = json.loads(args.apply.read_text())
            restored = json.loads(args.restored.read_text()) if args.restored else None
            archives, unused = await apply_plan(db, now, plan, restored)
            print(
                f"Removed {archives} verified redundant objects and {unused} unused files."
            )
            return
        total, originals = await inspect_sources(
            db, args.materialize, inventory=bool(args.plan or args.restore_report)
        )
        print(f"Verified {total} Protocol versions.")
        if args.plan or args.restore_report:
            report = {
                "type": "protocol-sources-plan-v1"
                if args.plan
                else "protocol-sources-restore-v1",
                "deployment": await deployment(db),
                "at": now.isoformat(),
                "originals": originals,
            }
            if args.plan:
                report["unused"] = await collect(db, now)
            save_report(args.plan or args.restore_report, report)
            print(
                f"{len(originals)} old objects, {len(report.get('unused', []))} unused files. No deletions."
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--preflight", action="store_true")
    group.add_argument("--plan", type=Path)
    group.add_argument("--restore-report", type=Path)
    group.add_argument("--apply", type=Path)
    group.add_argument("--materialize", action="store_true")
    parser.add_argument("--restored", type=Path)
    args = parser.parse_args()
    if args.restored and not args.apply:
        parser.error("--restored requires --apply")
    asyncio.run(run(args))
