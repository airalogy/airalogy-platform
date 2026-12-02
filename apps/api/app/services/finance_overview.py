"""Organization-wide aggregates. Viewing them grants no access to source documents."""

from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import delete, func, select

from app.models.lab import LabRole, LabUser
from app.models.organization_finance import (
    ExpenseClaim,
    ExpenseLine,
    FinanceBankBalance,
    FinanceOverviewGrant,
    FundReceipt,
    Payment,
    PaymentAllocation,
)
from app.services import organization_finance as finance


def members(org):
    return select(LabUser).where(LabUser.lab_id == org)


async def access_info(db, org, user):
    return (
        await db.execute(
            select(LabUser.role, FinanceOverviewGrant.membership_id)
            .outerjoin(
                FinanceOverviewGrant, FinanceOverviewGrant.membership_id == LabUser.id
            )
            .where(LabUser.lab_id == org, LabUser.user_id == user.id)
        )
    ).one()


async def grants(db, org):
    return set(
        await db.scalars(
            select(LabUser.user_id)
            .join(
                FinanceOverviewGrant, FinanceOverviewGrant.membership_id == LabUser.id
            )
            .where(LabUser.lab_id == org)
        )
    )


async def replace_grants(db, org, viewers):
    rows = (await db.scalars(members(org))).all()
    allowed = {m.user_id: m.id for m in rows}
    if not viewers <= allowed.keys():
        raise HTTPException(422, "Select current organization members")
    old = await grants(db, org)
    if old - viewers:
        await db.execute(
            delete(FinanceOverviewGrant).where(
                FinanceOverviewGrant.membership_id.in_(
                    [allowed[k] for k in old - viewers]
                )
            )
        )
    db.add_all(FinanceOverviewGrant(membership_id=allowed[k]) for k in viewers - old)


async def latest(db, org):
    return await db.scalar(
        select(FinanceBankBalance)
        .where(FinanceBankBalance.org_id == org)
        .order_by(FinanceBankBalance.day.desc())
        .limit(1)
    )


async def record_balance(db, org, user, form):
    await finance.access(db, user, org, write=True, permission="finance")
    digest, previous = await finance.replay(db, org, user, form, "bank_balance")
    if previous:
        return previous
    prior = await latest(db, org)
    if form.revision != (prior.revision if prior else 0):
        raise HTTPException(409, "Bank balance changed. Reload and try again")
    if form.day > datetime.now(ZoneInfo("Asia/Shanghai")).date() or (
        prior and form.day < prior.day
    ):
        raise HTTPException(
            422, "Choose a date from the latest reconciliation through today"
        )
    if prior and prior.day == form.day:
        prior.amount, prior.revision = form.amount, form.revision + 1
    else:
        db.add(
            FinanceBankBalance(
                org_id=org, day=form.day, amount=form.amount, revision=form.revision + 1
            )
        )
    return await finance.finish(
        db,
        org,
        user,
        form,
        "bank_balance",
        org,
        digest,
        f"{form.day} CNY fen {form.amount}",
    )


async def visible_overview(db, org, user, role):
    if role not in ("finance", "both"):
        org_role, grant = await access_info(db, org, user)
        if org_role != LabRole.OWNER and grant is None:
            return None
    snapshot = await latest(db, org)
    approved = await db.scalar(
        select(func.sum(ExpenseLine.approved))
        .join(ExpenseClaim)
        .where(
            ExpenseClaim.org_id == org,
            ExpenseClaim.status.in_(("approved", "archived")),
        )
    )
    paid_query = (
        select(func.sum(PaymentAllocation.amount))
        .join(Payment)
        .where(Payment.org_id == org, Payment.status == "paid")
    )
    paid = await db.scalar(paid_query)
    outstanding = int(approved or 0) - int(paid or 0)
    inflow = outflow = available = None
    if snapshot:
        inflow = int(
            await db.scalar(
                select(func.sum(FundReceipt.amount)).where(
                    FundReceipt.org_id == org, FundReceipt.day > snapshot.day
                )
            )
            or 0
        )
        outflow = int(
            await db.scalar(paid_query.where(Payment.day > snapshot.day)) or 0
        )
        available = snapshot.amount + inflow - outflow - outstanding
    return {
        "bank_balance": snapshot.amount if snapshot else None,
        "day": snapshot.day if snapshot else None,
        "revision": snapshot.revision if snapshot else 0,
        "outstanding": outstanding,
        "inflow_since": inflow,
        "outflow_since": outflow,
        "available": available,
    }
