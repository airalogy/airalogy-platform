"""Roll up visible work by the current responsible unit. Never join shared grants to totals."""

from collections import Counter, defaultdict

from fastapi import HTTPException
from sqlalchemy import func, select

from app.models.group import Group
from app.models.project import Project
from app.models.project_operations import OperationsEntry
from app.services import activity_review as activity
from app.services.project_operations import granted_projects
from app.services.unit_scope import branch_ids, unit_membership


def breakdown(parents, owners, root, descendants):
    """Partition the visible projects into direct projects and immediate child branches."""
    direct = root or None
    buckets = {0: set()}
    by_owner = {}
    if root != 0 and descendants:
        for key, parent in parents.items():
            if parent == direct:
                buckets[key] = set()
                for unit_id in branch_ids(parents, key, True):
                    by_owner[unit_id] = key
    for pid, owner in owners.items():
        if owner == direct:
            buckets[0].add(pid)
        elif owner in by_owner:
            buckets[by_owner[owner]].add(pid)
    return buckets


def aggregate(ids, work, cash):
    activity_counts = Counter()
    amounts = Counter()
    for pid in ids:
        activity_counts.update(work.get(pid, {}))
        if pid in cash:
            amounts.update(cash[pid])
            amounts["books"] += 1
    return {
        "projects": len(ids),
        "records": activity_counts["record"],
        "meetings": activity_counts["meeting"],
        "work": activity_counts["work"],
        "finance": {
            "books": amounts["books"],
            "inflow": amounts["in"],
            "outflow": amounts["out"],
        } if amounts["books"] else None,
    }


async def overview(db, user, window):
    if window.project_id or window.members is not None:
        raise HTTPException(422, "Choose a workspace without individual filters")
    await unit_membership(db, window.lab_id, user.id)
    ctx = await activity.context(db, user, window)
    units = (await db.execute(
        select(Group.id, Group.parent_group_id, Group.name)
        .where(Group.lab_id == window.lab_id).order_by(Group.name, Group.id)
    )).all()
    names = {u.id: u.name for u in units}
    buckets = breakdown(
        {u.id: u.parent_group_id for u in units},
        {p.id: p.responsible_unit_id for p in ctx.projects.values()},
        window.unit_id, window.include_descendants,
    )
    # Multiple attendees or assignees on the same event count only once.
    events = await activity.event_query(db, ctx, user, window)
    cols = events.c
    rows = await db.execute(
        select(cols.project_id, cols.kind, func.count(func.distinct(cols.identity)))
        .where(cols.project_id.in_(ctx.projects))
        .group_by(cols.project_id, cols.kind)
    )
    work = defaultdict(dict)
    for pid, kind, count in rows:
        work[pid][kind] = count

    # The project ledger's own discovery query requires both enabled books and a
    # grant or ownership. The activity context additionally enforces research.read.
    books = granted_projects(window.lab_id, user.id).where(Project.id.in_(ctx.projects))
    cash = {project.id: Counter() for project in await db.scalars(books)}
    if cash:
        start, end = window.date_from.isoformat(), window.date_to.isoformat()
        entries = await db.execute(
            select(OperationsEntry.project_id, OperationsEntry.data)
            .where(
                OperationsEntry.project_id.in_(cash),
                OperationsEntry.kind == "cash", OperationsEntry.status == "verified",
                OperationsEntry.data["day"].as_string().between(start, end),
            )
        )
        for pid, entry in entries:
            cash[pid][entry["direction"]] += entry["amount"]
    return {
        "team": ctx.manager,
        "total": aggregate(set(ctx.projects), work, cash),
        "rows": [
            {"id": key, "name": names.get(key), **aggregate(ids, work, cash)}
            for key, ids in buckets.items() if key or ids
        ],
    }
