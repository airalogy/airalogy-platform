"""Organization purchase requests from application through receipt."""

from datetime import UTC, date, datetime
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.services.organization_modules import require_module
from app.database import DBSession
from app.models.procurement import PurchaseRequest
from app.routers.depends import CurrentUser
from app.services.knowledge import canonical_digest
from app.services.project_operations import organization
from app.services.project_people import organization_names
from app.services.unit_scope import scoped_unit_ids, validate_responsibility

router = APIRouter(tags=["organization-procurement"])


class PurchaseForm(BaseModel):
    id: UUID
    item: str = Field(min_length=1, max_length=200)
    quantity: str = Field(min_length=1, max_length=100)
    purpose: str = Field(default="", max_length=2000)
    needed_on: date | None = None
    responsible_unit_id: int | None = Field(default=None, gt=0)


class PurchaseAction(BaseModel):
    action: str
    revision: int
    request_id: UUID


@router.get("/organization-procurement/{org}")
async def purchases(
    org: UUID, current_user: CurrentUser, db_session: DBSession,
    unit_id: int | None = None, include_descendants: bool = True,
):
    _, manager, _ = await organization(db_session, current_user, org)
    query = select(PurchaseRequest).where(PurchaseRequest.org_id == org)
    if unit_id is not None:
        ids = await scoped_unit_ids(db_session, org, current_user.id, unit_id, include_descendants)
        owner = PurchaseRequest.responsible_unit_id
        query = query.where(owner.in_(ids) if unit_id else owner.is_(None))
    rows = (
        await db_session.scalars(
            query
            .order_by(
                PurchaseRequest.needed_on.asc().nulls_last(),
                PurchaseRequest.item,
                PurchaseRequest.id,
            )
        )
    ).all()
    names = await organization_names(
        db_session, org, {i for r in rows for i in (r.applicant, r.handler) if i}
    )
    return {
        "manager": manager,
        "user_id": current_user.id,
        "items": [
            {
                **{
                    key: getattr(r, key)
                    for key in (
                        "id",
                        "responsible_unit_id",
                        "applicant",
                        "handler",
                        "item",
                        "quantity",
                        "purpose",
                        "needed_on",
                        "state",
                        "revision",
                    )
                },
                "applicant_name": names.get(r.applicant),
                "handler_name": names.get(r.handler),
            }
            for r in rows
        ],
    }


@router.post("/organization-procurement/{org}")
async def request_purchase(
    org: UUID, data: PurchaseForm, current_user: CurrentUser, db_session: DBSession
):
    await organization(db_session, current_user, org, write=True)
    await require_module(db_session, org, "procurement")
    excluded = {"responsible_unit_id"} if data.responsible_unit_id is None else set()
    digest = canonical_digest(data.model_dump(mode="json", exclude=excluded))
    prior = await db_session.get(PurchaseRequest, data.id)
    if prior:
        if (
            prior.org_id != org
            or prior.applicant != current_user.id
            or prior.history[0].get("digest") != digest
        ):
            raise HTTPException(409, "Request number already used")
        return {"id": prior.id}
    if not data.item.strip() or not data.quantity.strip():
        raise HTTPException(422, "Enter an item and quantity with its unit")
    if data.responsible_unit_id is not None:
        await validate_responsibility(db_session, org, current_user.id, data.responsible_unit_id)
    row = PurchaseRequest(
        **data.model_dump(),
        org_id=org,
        applicant=current_user.id,
        handler=None,
        state="requested",
        revision=1,
        history=[
            {
                "action": "requested",
                "actor": str(current_user.id),
                "at": datetime.now(UTC).isoformat(),
                "digest": digest,
            }
        ],
    )
    db_session.add(row)
    await db_session.commit()
    return {"id": row.id}


@router.post("/organization-procurement/{org}/{identity}")
async def handle_purchase(
    org: UUID,
    identity: UUID,
    data: PurchaseAction,
    current_user: CurrentUser,
    db_session: DBSession,
):
    _, manager, _ = await organization(db_session, current_user, org, write=True)
    await require_module(db_session, org, "procurement")
    row = await db_session.get(PurchaseRequest, identity)
    if not row or row.org_id != org:
        raise HTTPException(404, "Purchase request unavailable")
    actor = str(current_user.id)
    for event in row.history:
        if event.get("request_id") == str(data.request_id):
            if event["actor"] != actor or event["action"] != data.action:
                raise HTTPException(409, "Request number already used")
            return {"id": row.id}
    if row.revision != data.revision:
        raise HTTPException(409, "Purchase request changed. Refresh it before retrying")
    transitions = {
        ("requested", "claim"): "claimed",
        ("claimed", "release"): "requested",
        ("claimed", "order"): "ordered",
        ("ordered", "receive"): "received",
        ("requested", "cancel"): "cancelled",
    }
    state = transitions.get((row.state, data.action))
    if not state:
        raise HTTPException(409, "Action unavailable at this stage")
    if data.action == "cancel" and row.applicant != current_user.id and not manager:
        raise HTTPException(403, "Only the requester or a manager can cancel")
    if (
        data.action in {"release", "order", "receive"}
        and row.handler != current_user.id
        and not manager
    ):
        raise HTTPException(
            403, "Only the handler or a manager can update this request"
        )
    if data.action == "claim":
        row.handler = current_user.id
    if data.action == "release":
        row.handler = None
    row.state = state
    row.revision += 1
    row.history = [
        *row.history,
        {
            "actor": actor,
            "action": data.action,
            "at": datetime.now(UTC).isoformat(),
            "request_id": str(data.request_id),
        },
    ]
    await db_session.commit()
    return {"id": row.id}
