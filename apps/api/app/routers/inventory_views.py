"""Inventory balances and attributed project use, read from the stock ledger."""

from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import and_, func, or_, select

from app.database import DBSession
from app.models.project import Project
from app.services.unit_scope import project_unit_filter
from app.models.protocol import Protocol
from app.models.record import Record
from app.models.research import ResearchAction, ResearchRun, ResearchTask
from app.models.research_execution import ResearchResourceReservation
from app.models.resource import (
    InventoryBalance,
    InventoryEvent,
    InventoryReservation,
    Resource,
    ResourceContainer,
    ResourceLocation,
    ResourceLot,
)
from app.services.inventory_access import (
    can_use_project,
    inventory_projects,
    project_visible,
    readable_containers,
    readable_resources,
)
from app.services.resource_units import quantity_text
from .depends import CurrentUser
from .permission import check_user_permission
from .resources import _require

router = APIRouter(prefix="/labs/{lab_id}/resource-library", tags=["resource-library"])


@router.get("/inventory/projects")
async def inventory_project_options(
    lab_id: UUID, current_user: CurrentUser, db_session: DBSession
):
    await _require(
        db_session, user_id=current_user.id, lab_id=lab_id, capability="inventory.read"
    )
    rows = await db_session.execute(
        select(Project.id, Project.name)
        .where(Project.id.in_(inventory_projects(lab_id, current_user.id)))
        .order_by(Project.name, Project.id)
    )
    return {"items": [dict(row) for row in rows.mappings()]}


@router.get("/inventory/balances")
async def inventory_balances(
    lab_id: UUID,
    current_user: CurrentUser,
    db_session: DBSession,
    q: str = Query(default="", max_length=255),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    *,
    unit_id: int | None = None,
    include_descendants: bool = True,
    include_shared: bool = False,
):
    await _require(
        db_session, user_id=current_user.id, lab_id=lab_id, capability="inventory.read"
    )
    resources = await readable_resources(db_session, lab_id, current_user.id)
    query = (
        select(
            Resource.id.label("resource_id"),
            Resource.name,
            Resource.code.label("resource_code"),
            ResourceLot.code.label("lot"),
            ResourceLot.expires_at,
            Project.name.label("project"),
            ResourceLocation.path.label("location"),
            ResourceContainer.code.label("container"),
            ResourceContainer.id.label("container_id"),
            InventoryBalance.on_hand,
            InventoryBalance.reserved,
            (InventoryBalance.on_hand - InventoryBalance.reserved).label("available"),
            InventoryBalance.unit,
        )
        .select_from(ResourceContainer)
        .join(Resource, Resource.id == ResourceContainer.resource_id)
        .join(InventoryBalance, InventoryBalance.container_id == ResourceContainer.id)
        .outerjoin(
            ResourceLocation, ResourceLocation.id == ResourceContainer.location_id
        )
        .outerjoin(ResourceLot, ResourceLot.id == ResourceContainer.lot_id)
        .outerjoin(Project, Project.id == ResourceLot.project_id)
        .where(
            Resource.id.in_(resources),
            Resource.archived_at.is_(None),
            ResourceContainer.archived_at.is_(None),
            project_visible(ResourceLot.project_id, lab_id, current_user.id),
        )
    )
    if unit_id is not None:
        condition = await project_unit_filter(
            db_session, lab_id, current_user.id, unit_id, include_descendants, include_shared
        )
        if unit_id == 0:
            condition = or_(condition, ResourceLot.project_id.is_(None))
        query = query.where(Project.deleted_at.is_(None), condition)
    if term := q.strip():
        query = query.where(
            or_(
                *(
                    col.icontains(term, autoescape=True)
                    for col in (
                        Resource.name,
                        Resource.code,
                        ResourceLot.code,
                        ResourceContainer.code,
                        ResourceLocation.path,
                        Project.name,
                    )
                )
            )
        )
    total = await db_session.scalar(select(func.count()).select_from(query.subquery()))
    rows = await db_session.execute(
        query.order_by(Resource.name, ResourceContainer.code, ResourceContainer.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = [dict(row) for row in rows.mappings()]
    for item in items:
        for field in ("available", "on_hand", "reserved"):
            item[field] = quantity_text(item[field])
    return {"items": items, "total": total}


@router.get("/inventory/projects/{project_id}/usage")
async def project_inventory_usage(
    lab_id: UUID,
    project_id: UUID,
    current_user: CurrentUser,
    db_session: DBSession,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
):
    await _require(
        db_session, user_id=current_user.id, lab_id=lab_id, capability="inventory.read"
    )
    if not await can_use_project(db_session, lab_id, current_user.id, project_id):
        raise HTTPException(404, "Project not found")
    resources = await readable_resources(db_session, lab_id, current_user.id)
    containers = readable_containers(resources, lab_id, current_user.id, project_id)
    # Older reservations carry the project through their research task.
    historical = (
        select(ResearchResourceReservation.inventory_reservation_id)
        .join(
            ResearchAction, ResearchAction.id == ResearchResourceReservation.action_id
        )
        .join(ResearchRun, ResearchRun.id == ResearchAction.run_id)
        .join(ResearchTask, ResearchTask.id == ResearchRun.task_id)
        .where(ResearchTask.project_id == project_id)
    )
    reserved = (
        select(
            InventoryReservation.resource_id,
            InventoryReservation.unit,
            func.sum(InventoryReservation.quantity).label("reserved"),
        )
        .where(
            InventoryReservation.container_id.in_(containers),
            InventoryReservation.status == "active",
            or_(
                InventoryReservation.project_id == project_id,
                InventoryReservation.id.in_(historical),
            ),
        )
        .group_by(InventoryReservation.resource_id, InventoryReservation.unit)
    )
    usage = (
        select(InventoryEvent, Resource.name, Record, Protocol)
        .select_from(InventoryEvent)
        .join(Resource, Resource.id == InventoryEvent.resource_id)
        .outerjoin(
            Record,
            and_(
                Record.id == InventoryEvent.record_id,
                Record.version == InventoryEvent.record_version,
            ),
        )
        .outerjoin(Protocol, Protocol.id == Record.protocol_id)
        .where(
            InventoryEvent.container_id.in_(containers),
            InventoryEvent.kind == "consumption",
            or_(
                InventoryEvent.project_id == project_id,
                Protocol.project_id == project_id,
            ),
        )
    )
    used = usage.with_only_columns(
        InventoryEvent.resource_id,
        InventoryEvent.unit,
        func.sum(InventoryEvent.quantity),
    ).group_by(InventoryEvent.resource_id, InventoryEvent.unit)
    totals = {}
    for query, field in ((reserved, "reserved"), (used, "consumed")):
        for rid, unit, qty in await db_session.execute(query):
            row = totals.setdefault(
                (rid, unit),
                {
                    "resource_id": rid,
                    "unit": unit,
                    "reserved": Decimal(0),
                    "consumed": Decimal(0),
                },
            )
            row[field] = qty
    names = dict(
        (
            await db_session.execute(
                select(Resource.id, Resource.name).where(
                    Resource.id.in_([k[0] for k in totals])
                )
            )
        ).all()
    )
    summary = sorted(
        (dict(row, name=names[rid]) for (rid, _), row in totals.items()),
        key=lambda row: (row["name"], row["unit"]),
    )
    for row in summary:
        for field in ("reserved", "consumed"):
            row[field] = quantity_text(row[field])
    project = await db_session.get(Project, project_id)
    history = []
    for event, name, record, protocol in await db_session.execute(
        usage.order_by(InventoryEvent.created_at.desc(), InventoryEvent.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ):
        link = None
        if record and record.deleted_at is None and protocol.project_id == project_id:
            try:
                await check_user_permission(
                    db_session,
                    project,
                    current_user,
                    "read_record",
                    protocol=protocol,
                    record=record,
                )
            except HTTPException as error:
                if error.status_code not in (400, 403, 404):
                    raise
            else:
                link = {
                    "id": record.id,
                    "version": record.version,
                    "protocol_uid": protocol.uid,
                    "protocol_version": record.protocol_version,
                }
        history.append(
            {
                "id": event.id,
                "name": name,
                "quantity": quantity_text(event.quantity),
                "unit": event.unit,
                "created_at": event.created_at,
                "record": link,
            }
        )
    total = await db_session.scalar(
        select(func.count()).select_from(
            usage.with_only_columns(InventoryEvent.id).subquery()
        )
    )
    return {"summary": summary, "items": history, "total": total}
