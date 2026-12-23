"""Organization policy. Module availability never grants access to a resource."""

from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select

from app.models.lab import Lab, OrganizationModuleChange as Change
from app.models.organization_finance import FinanceSettings
from app.models.project_operations import OperationsOrganization


@dataclass(frozen=True)
class Module:
    key: str
    group: str
    permission: str
    entries: tuple[str, ...] = ()
    layer: Literal["core", "module", "kit", "integration"] = "module"
    control: Literal["switch", "fixed", "settings"] = "switch"
    requires: tuple[str, ...] = ()


# Entries identify existing UI surfaces. They are not routes or grants supplied by users.
CATALOG = (
    Module("workspace", "core", "member", layer="core", control="fixed"),
    Module("work", "collaboration", "project", ("project-work", "project-planning")),
    Module("meetings", "collaboration", "participant", ("project-meetings", "my-meetings", "meeting-room", "meeting-transcript-draft")),
    Module("literature", "collaboration", "library", ("project-literature", "paper-library")),
    Module("inventory", "resources", "stock", ("project-inventory", "stock")),
    Module("procurement", "resources", "member", ("purchases",)),
    Module("finance", "business", "finance", ("lab-finance",), control="settings"),
    Module("operations", "business", "book", ("project-operations",), control="settings"),
    Module("aira", "intelligence", "model", control="settings"),
    Module("automation", "intelligence", "research", ("project-research", "project-workflows", "research-tasks", "research-task-draft")),
    Module("reports", "scenarios", "review", ("work-reports",), layer="kit"),
    Module("kits", "scenarios", "project", layer="kit", control="settings"),
    Module("feishu", "integrations", "connection", layer="integration", requires=("meetings",)),
)
REGISTRY = {item.key: item for item in CATALOG}


async def switches(db, lab_id: UUID, keys=None):
    # Latest decision for each key, including the revision used for optimistic editing.
    query = select(Change).where(Change.lab_id == lab_id)
    if keys is not None:
        query = query.where(Change.module.in_(keys))
    rows = await db.scalars(query.distinct(Change.module).order_by(Change.module, Change.revision.desc()))
    return {row.module: row for row in rows}


def enabled(key, changes):
    item = REGISTRY[key]
    return (key not in changes or changes[key].enabled) and all(
        enabled(parent, changes) for parent in item.requires
    )


async def module_enabled(db, lab_id, key):
    item = REGISTRY[key]
    if item.control != "switch":
        raise ValueError("Use the module's own settings service")
    return enabled(key, await switches(db, lab_id, (key, *item.requires)))


def enabled_for(lab_column, key):
    """Apply the latest explicit choice before counting or paginating a mixed feed."""
    if REGISTRY[key].control != "switch" or REGISTRY[key].requires:
        raise ValueError("Expected a standalone switch")
    latest = (
        select(Change.lab_id, Change.enabled)
        .where(Change.module == key)
        .distinct(Change.lab_id)
        .order_by(Change.lab_id, Change.revision.desc())
        .subquery()
    )
    return lab_column.not_in(select(latest.c.lab_id).where(latest.c.enabled.is_(False)))


async def require_module(db, lab_id, key):
    if not await module_enabled(db, lab_id, key):
        raise HTTPException(403, f"Organization module disabled: {key}")


async def catalog(db, lab_id, *, user_id, manager, ai_enabled):
    from app.services.access_control import resolve_resource_access
    from app.services.feishu_meeting import configured

    lab = await db.get(Lab, lab_id)
    changes = await switches(db, lab_id)
    settings = {
        "finance": bool(await db.scalar(select(FinanceSettings.enabled).where(FinanceSettings.org_id == lab_id))),
        "operations": bool(await db.scalar(select(OperationsOrganization.enabled).where(OperationsOrganization.organization_id == lab_id))),
        "aira": ai_enabled,
    }
    resources = await resolve_resource_access(db, user_id, lab_id)
    # The global stock shortcut additionally requires organization-wide read access.
    # Individual project grants are evaluated separately by the project response.
    unavailable = [] if "inventory.read" in resources.capabilities else ["stock"]
    items = []
    for item in CATALOG:
        ready = item.key != "feishu" or configured(lab.uid)
        requested = settings.get(item.key, item.key not in changes or changes[item.key].enabled)
        missing = [parent for parent in item.requires if not enabled(parent, changes)]
        items.append({
            "key": item.key, "group": item.group, "layer": item.layer,
            "control": item.control, "permission": item.permission,
            "entries": item.entries, "ready": ready, "missing": missing,
            "requested": requested, "enabled": ready and requested and not missing,
        })
    return {
        "organization_id": str(lab.id), "uid": lab.uid, "can_manage": manager,
        "unavailable_entries": unavailable,
        "revision": max((c.revision for c in changes.values()), default=0), "items": items,
    }


async def set_module(db, lab_id, actor_id, key, value, revision):
    item = REGISTRY.get(key)
    if not item or item.control != "switch":
        raise HTTPException(422, "Unknown or externally managed module")
    # Serialize the first change too. Never replace another administrator's decisions.
    lab = await db.scalar(select(Lab).where(Lab.id == lab_id).with_for_update())
    if not lab:
        raise HTTPException(404, "Organization unavailable")
    changes = await switches(db, lab_id)
    if revision != max((c.revision for c in changes.values()), default=0):
        raise HTTPException(409, "Module settings have changed")
    if value and not all(enabled(parent, changes) for parent in item.requires):
        raise HTTPException(409, "Required module is disabled")
    if key == "feishu" and value:
        from app.services.feishu_meeting import configured

        if not configured(lab.uid):
            raise HTTPException(409, "Integration is not configured")
    if (key not in changes or changes[key].enabled) != value:
        db.add(Change(lab_id=lab_id, revision=revision + 1, module=key, enabled=value, changed_by=actor_id))
    await db.commit()
