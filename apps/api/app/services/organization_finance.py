"""All finance mutations serialize on the organization's existing row."""

from collections import defaultdict
from datetime import UTC, datetime
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import func, select

from app.models.lab import LabUser
from app.models.organization_finance import (
    ExpenseClaim,
    ExpenseLine,
    FinanceEvent,
    FinanceSettings,
    Payment,
    PaymentAllocation,
)
from app.models.project import Project
from app.models.project_operations import (
    OperationsBook,
    OperationsEntry,
    OperationsEvent,
)
from app.services import project_operations as ops
from app.services.knowledge import canonical_digest
from app.services.operations_contracts import Cash, Cost
from app.services.research_runtime import has_research_capability


async def access(db, user, org, *, write=False, settings=False, permission=None):
    _, admin, _ = await ops.organization(db, user, org, write=write)
    config = await db.get(FinanceSettings, org)
    role = config.roles.get(str(user.id)) if config else None
    if settings:
        if not admin:
            raise HTTPException(403, "Organization manager required")
    elif not config or not config.enabled:
        raise HTTPException(403, "Finance is disabled")
    if permission and role not in (permission, "both"):
        raise HTTPException(403, "Finance role required")
    return config, role


async def next_number(db, model, org):
    # The caller holds the exclusive organization lock until the new row commits.
    latest = await db.scalar(select(func.max(model.number)).where(model.org_id == org))
    return (latest or 0) + 1


async def replay(db, org, user, form, action, *, target=None, files=None):
    digest = canonical_digest(
        [action, str(target or ""), form.model_dump(mode="json"), files or []]
    )
    previous = await db.get(FinanceEvent, (org, form.request_id))
    if previous and (previous.actor != user.id or previous.digest != digest):
        raise HTTPException(409, "Request number already used for a different action")
    return digest, {"id": previous.subject} if previous else None


def add_event(db, org, user, request_id, action, subject, digest, reason):
    db.add(
        FinanceEvent(
            org_id=org,
            request_id=request_id,
            actor=user.id,
            action=action,
            subject=subject,
            digest=digest,
            reason=reason,
        )
    )


async def finish(db, org, user, form, action, subject, digest, reason=""):
    add_event(db, org, user, form.request_id, action, subject, digest, reason)
    await db.commit()
    return {"id": subject}


async def item(db, model, org, identity):
    row = await db.get(model, identity)
    if not row or row.org_id != org:
        raise HTTPException(404, "Finance record unavailable")
    return row


async def eligible_projects(db, org, user):
    projects = await db.scalars(
        select(Project)
        .where(Project.lab_id == org, Project.deleted_at.is_(None))
        .order_by(Project.name)
    )
    return {
        p.id: p.name
        for p in projects
        if await has_research_capability(
            db, user=user, project=p, capability="research.read"
        )
    }


async def require_members(db, org, ids):
    if ids and set(
        await db.scalars(
            select(LabUser.user_id).where(
                LabUser.lab_id == org, LabUser.user_id.in_(ids)
            )
        )
    ) != set(ids):
        raise HTTPException(422, "Select current organization members")


async def claim_lines(db, cid):
    return (
        await db.scalars(
            select(ExpenseLine)
            .where(ExpenseLine.claim_id == cid)
            .order_by(ExpenseLine.id)
        )
    ).all()


async def balances(db, ids):
    values = defaultdict(lambda: {"paid": 0, "processing": 0})
    if ids:
        rows = await db.execute(
            select(
                PaymentAllocation.line_id,
                Payment.status,
                func.sum(PaymentAllocation.amount),
            )
            .join(Payment, Payment.id == PaymentAllocation.payment_id)
            .where(
                PaymentAllocation.line_id.in_(ids),
                Payment.status.in_(["paid", "processing"]),
            )
            .group_by(PaymentAllocation.line_id, Payment.status)
        )
        for lid, status, amount in rows:
            values[lid][status] = int(amount)
    return values


async def project_posting(db, user, claim, line, *, payment=None, amount=None):
    """Post only the project's share. Invoices and bank references stay private."""
    if not line.project_id:
        return
    pid = line.project_id
    if not await db.get(OperationsBook, pid):
        db.add(OperationsBook(project_id=pid, enabled=False, revision=0))
        await db.flush()
    cost = payment is None
    title = f"{line.title} · BX-{claim.number:06d}"
    if cost:
        data = Cost(
            kind="cost",
            title=line.title,
            day=line.day,
            category=line.category,
            direct=line.approved,
            payable=line.approved,
        )
    else:
        data = Cash(
            kind="cash",
            title=line.title,
            day=payment.day,
            direction="out",
            amount=amount,
            cost_id=line.id,
        )
    values = data.model_dump(mode="json")
    values.update(finance_claim=str(claim.id), title=title)
    entry = OperationsEntry(
        id=line.id if cost else uuid4(),
        project_id=pid,
        kind=data.kind,
        status="verified",
        data=values,
        revision=1,
        created_by=user.id,
        verified_by=user.id,
        verified_at=datetime.now(UTC),
    )
    db.add(entry)
    await db.flush()
    db.add(
        OperationsEvent(
            id=uuid4(),
            project_id=pid,
            entry_id=entry.id,
            request_id=uuid4(),
            digest=canonical_digest(values),
            actor_id=user.id,
            reason=str(claim.id),
            before=None,
            after=ops.snapshot(entry),
        )
    )


async def review(db, user, org, cid, form):
    role = (await access(db, user, org, write=True))[1]
    claim = await item(db, ExpenseClaim, org, cid)
    if not role and claim.applicant != user.id:
        raise HTTPException(404, "Claim unavailable")
    digest, previous = await replay(db, org, user, form, form.action, target=cid)
    if previous:
        return previous
    if form.action == "withdraw":
        if user.id != claim.applicant:
            raise HTTPException(403, "Only the applicant may withdraw")
        if claim.status not in ("submitted", "review"):
            raise HTTPException(409, "Claim can no longer be withdrawn")
        claim.status = "withdrawn"
    else:
        if claim.status not in ("submitted", "review"):
            raise HTTPException(409, "Claim already reviewed")
        needed = "approver" if claim.status == "submitted" else "finance"
        if role not in (needed, "both") or claim.applicant == user.id:
            raise HTTPException(403, "Independent reviewer required")
        if form.action == "reject":
            if not form.reason:
                raise HTTPException(422, "Enter the reason for rejection")
            claim.status = "rejected"
        elif form.action == "approve" and claim.status == "submitted":
            claim.status = "review"
        elif form.action == "verify" and claim.status == "review":
            lines = await claim_lines(db, cid)
            amounts = (
                form.amounts
                if form.amounts is not None
                else {line.id: line.requested for line in lines}
            )
            if set(amounts) != {line.id for line in lines} or not sum(amounts.values()):
                raise HTTPException(
                    422, "Specify a positive approved total across these expense lines"
                )
            for line in lines:
                line.approved = amounts[line.id]
                if line.approved > line.requested:
                    raise HTTPException(422, "Approved amount exceeds request")
                if line.approved:
                    await project_posting(db, user, claim, line)
            claim.status = "approved"
        else:
            raise HTTPException(409, "Claim is at a different review step")
    return await finish(db, org, user, form, form.action, cid, digest, form.reason)


async def prepare(db, user, org, form):
    await access(db, user, org, write=True, permission="finance")
    digest, previous = await replay(db, org, user, form, "prepare")
    if previous:
        return previous
    rows = (
        await db.execute(
            select(ExpenseLine, ExpenseClaim)
            .join(ExpenseClaim, ExpenseClaim.id == ExpenseLine.claim_id)
            .where(
                ExpenseClaim.org_id == org,
                ExpenseClaim.status == "approved",
                ExpenseLine.id.in_(form.amounts),
            )
        )
    ).all()
    if len(rows) != len(form.amounts):
        raise HTTPException(409, "Choose approved unpaid expenses")
    payees = {
        ("supplier", c.supplier) if c.supplier else ("employee", c.applicant)
        for _, c in rows
    }
    if len(payees) != 1:
        raise HTTPException(422, "A bank transfer must have one payee")
    amounts = await balances(db, list(form.amounts))
    payment = Payment(
        id=uuid4(),
        org_id=org,
        number=await next_number(db, Payment, org),
        status="processing",
    )
    db.add(payment)
    await db.flush()
    for line, _ in rows:
        balance = amounts[line.id]
        amount = form.amounts[line.id]
        if balance["processing"] or amount > line.approved - balance["paid"]:
            raise HTTPException(
                409, "Expense is reserved or exceeds the unpaid balance"
            )
        db.add(PaymentAllocation(payment_id=payment.id, line_id=line.id, amount=amount))
    return await finish(db, org, user, form, "prepare", payment.id, digest)


async def settle(db, user, org, pid, form):
    await access(db, user, org, write=True, permission="finance")
    digest, previous = await replay(db, org, user, form, form.status, target=pid)
    if previous:
        return previous
    payment = await item(db, Payment, org, pid)
    if payment.status != "processing":
        raise HTTPException(409, "Payment already resolved")
    if form.status == "paid":
        reference = form.reference.strip().upper()
        if await db.scalar(
            select(Payment.id).where(
                Payment.org_id == org, Payment.reference == reference
            )
        ):
            raise HTTPException(409, "Bank reference already reconciled")
        payment.reference = reference
        payment.day = form.day
        for line, claim, amount in await db.execute(
            select(ExpenseLine, ExpenseClaim, PaymentAllocation.amount)
            .select_from(PaymentAllocation)
            .join(ExpenseLine, ExpenseLine.id == PaymentAllocation.line_id)
            .join(ExpenseClaim, ExpenseClaim.id == ExpenseLine.claim_id)
            .where(PaymentAllocation.payment_id == pid)
        ):
            await project_posting(db, user, claim, line, payment=payment, amount=amount)
    else:
        payment.day = form.day
    payment.status = form.status
    return await finish(db, org, user, form, form.status, pid, digest, form.reference)
