"""Read-only release history and pairwise comparison without running Protocol code."""

import difflib
import hashlib
import tempfile
from collections import Counter
from pathlib import Path

from airalogy.schema_compatibility import compare_json_schemas
from fastapi import HTTPException
from sqlalchemy import and_, distinct, func, select
from starlette.concurrency import run_in_threadpool

from app.models.lab import LabUser
from app.models.project import Project, ProjectRole, ProjectType
from app.models.protocol import Protocol
from app.models.protocol_version import ProtocolVersion
from app.models.record import Record
from app.models.user import User
from app.routers.permission import check_user_permission
from app.services.project_people import organization_display_name
from app.services.protocol_exports import inline_assigner_source
from app.services.protocol_sources import entries, restore_file

TEXT_LIMIT = 128 * 1024
DIFF_LIMIT = 512 * 1024


async def context(db, user, protocol_id):
    protocol = await Protocol.find_by(db, [Protocol.id == protocol_id])
    project = (
        await Project.find_by(db, [Project.id == protocol.project_id])
        if protocol
        else None
    )
    if not project or project.deleted_at is not None or protocol.deleted_at is not None:
        raise HTTPException(404, "Protocol not found")
    await check_user_permission(
        db, project=project, user=user, action="read_protocol", protocol=protocol
    )
    return project, protocol


async def _optional_role(db, user, project, protocol, action):
    try:
        return await check_user_permission(
            db, project=project, user=user, action=action, protocol=protocol
        )
    except HTTPException as exc:
        if exc.status_code not in (400, 403, 404):
            raise
        return None


async def release_history(db, user, protocol_id):
    project, protocol = await context(db, user, protocol_id)
    role = await _optional_role(db, user, project, protocol, "read_record")
    editor = (
        await _optional_role(db, user, project, protocol, "update_protocol")
        if user
        else None
    )
    counts = {}
    if role is not None:
        # Match the record list, including self-only access and multiple revisions.
        query = select(Record.protocol_version, func.count(distinct(Record.id))).where(
            Record.protocol_id == protocol_id, Record.deleted_at.is_(None)
        )
        if (project.type == ProjectType.PRIVATE and role == ProjectRole.RECORDER) or (
            project.type == ProjectType.PUBLIC
            and role in (ProjectRole.RECORDER_SELF_ONLY, ProjectRole.EXPLORER_SELF_ONLY)
        ):
            query = query.where(Record.user_id == user.id)
        counts = dict((await db.execute(query.group_by(Record.protocol_version))).all())
    pv = ProtocolVersion
    query = (
        select(
            pv.version,
            pv.created_at,
            pv.created_at_utc,
            pv.compatibility_report,
            pv.meta_data["release_notes"].as_string().label("notes"),
            organization_display_name(),
        )
        .select_from(pv)
        .outerjoin(User, User.id == pv.created_by_user_id)
        .outerjoin(
            LabUser, and_(LabUser.user_id == User.id, LabUser.lab_id == project.lab_id)
        )
        .where(pv.protocol_id == protocol_id)
    )
    rows = sorted(
        (await db.execute(query)).all(),
        key=lambda row: tuple(map(int, row.version.split("."))),
        reverse=True,
    )
    versions = []
    for row in rows:
        report = row.compatibility_report or {}
        kinds = Counter(c["kind"] for c in report.get("changes", []) if "kind" in c)
        versions.append(
            {
                "version": row.version,
                "created_at": row.created_at_utc or row.created_at,
                "publisher": row.display_name,
                "notes": row.notes,
                "records": counts.get(row.version, 0) if role is not None else None,
                "changes": dict(kinds),
                "compatibility": report.get("status"),
            }
        )
    return {
        "versions": versions,
        "latest": protocol.latest_version,
        "can_edit": editor is not None,
    }


async def source_usage(db, user, protocol_id):
    """Measure only this Protocol's file contents, never other Protocols in the same Project."""
    project, protocol = await context(db, user, protocol_id)
    if (
        not user
        or await _optional_role(db, user, project, protocol, "update_protocol") is None
    ):
        raise HTTPException(403, "Protocol editor access required")
    query = select(ProtocolVersion.version, ProtocolVersion.source_manifest).where(
        ProtocolVersion.protocol_id == protocol_id
    )
    rows = sorted(
        (await db.execute(query)).all(),
        key=lambda row: tuple(map(int, row.version.split("."))),
        reverse=True,
    )
    files = {}
    logical_bytes = count = 0
    for version, manifest in rows:
        for path, item, _ in entries(manifest):
            logical_bytes += item["size"]
            count += 1
            file = files.setdefault(
                item["sha256"],
                {"sha256": item["sha256"], "size": item["size"], "uses": []},
            )
            file["uses"].append({"version": version, "path": path})
    return {
        "versions": len(rows),
        "entries": count,
        "logical_bytes": logical_bytes,
        "unique_bytes": sum(file["size"] for file in files.values()),
        "files": sorted(
            files.values(),
            key=lambda file: (file["size"] * (len(file["uses"]) - 1), file["size"]),
            reverse=True,
        ),
    }


async def _index(version):
    index = {name: (item, key) for name, item, key in entries(version.source_manifest)}
    # Ignore only the executor's exact inline extraction. Keep independent code.
    if "assigner.py" in index:
        generated = await run_in_threadpool(inline_assigner_source, version.aimd)
        if (
            generated.strip()
            and hashlib.sha256(generated.encode()).hexdigest()
            == index["assigner.py"][0]["sha256"]
        ):
            del index["assigner.py"]
    return index


async def _text(ref, path):
    if ref is None:
        return ""
    item, key = ref
    if item["size"] > TEXT_LIMIT:
        return None
    path.parent.mkdir(exist_ok=True, parents=True)
    await restore_file(key, item, path)
    data = path.read_bytes()
    if b"\x00" in data:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeError:
        return None


def _diff(name, before, after):
    # Bound worst-case diff work and preserve a change in the final newline.
    if max(before.count("\n"), after.count("\n")) > 3000:
        return ""
    return "".join(
        line if line.endswith("\n") else line + "\n\\ No newline at end of file\n"
        for line in difflib.unified_diff(
            before.splitlines(keepends=True),
            after.splitlines(keepends=True),
            fromfile=f"base/{name}",
            tofile=f"target/{name}",
        )
    )


async def file_changes(base, target):
    with tempfile.TemporaryDirectory() as directory:
        left, right = Path(directory) / "base", Path(directory) / "target"
        old, new = await _index(base), await _index(target)
        changes = []
        budget = DIFF_LIMIT
        same = 0
        for name in sorted(old.keys() | new.keys()):
            a, b = old.get(name), new.get(name)
            if a and b and a[0]["sha256"] == b[0]["sha256"]:
                same += 1
                continue
            diff = ""
            if budget > 0 and len(changes) < 60:
                before, after = (
                    await _text(a, left / name),
                    await _text(b, right / name),
                )
                if before is not None and after is not None:
                    patch = await run_in_threadpool(_diff, name, before, after)
                    if len(patch.encode()) <= budget:
                        diff = patch
                        budget -= len(diff.encode())
            changes.append(
                {
                    "path": name,
                    "status": "added" if not a else "removed" if not b else "modified",
                    "diff": diff,
                    "before": a[0] if a else None,
                    "after": b[0] if b else None,
                }
            )
        return {"changes": changes, "unchanged": same}


def record_schema(schema):
    # Older packages use standard JSON Schema. The executor also emits groups
    # such as {"vars": {...}, "steps": {...}} outside top-level properties.
    schema = schema or {}
    if "properties" in schema or "type" in schema:
        return schema
    groups = {
        name: {"type": "object", **definition}
        for name, definition in schema.items()
        if isinstance(definition, dict) and "properties" in definition
    }
    if groups:
        return {"type": "object", "properties": groups}
    return schema


async def compare_releases(db, user, protocol_id, base, target):
    await context(db, user, protocol_id)
    if base == target:
        raise HTTPException(422, "Select two distinct versions")
    rows = await db.scalars(
        select(ProtocolVersion).where(
            ProtocolVersion.protocol_id == protocol_id,
            ProtocolVersion.version.in_([base, target]),
        )
    )
    versions = {v.version: v for v in rows}
    if base not in versions or target not in versions:
        raise HTTPException(404, "Protocol version not found")
    previous, current = versions[base], versions[target]
    schema = compare_json_schemas(
        record_schema(previous.json_schema), record_schema(current.json_schema)
    ).model_dump()
    try:
        files = await file_changes(previous, current)
    except Exception:  # noqa: BLE001 - storage providers use different exceptions, never expose their details
        # A missing archival source must not be interpreted as a clean diff.
        files = None
    return {
        "base": base,
        "target": target,
        "schema": schema,
        "files": files,
        "calculations_changed": previous.assigners != current.assigners
        or previous.assigner_graph != current.assigner_graph,
        "structure_changed": [
            key
            for key in ("steps", "checks", "quizzes")
            if (previous.fields or {}).get(key) != (current.fields or {}).get(key)
        ],
    }
