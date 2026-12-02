"""Permission-filtered statement for the organization workspace and its exports."""

from collections import defaultdict

from sqlalchemy import select
from app.models.organization_finance import (
    ExpenseClaim,
    ExpenseFile,
    ExpenseLine,
    FinanceEvent,
    Fund,
    FundReceipt,
    Payment,
    PaymentAllocation,
)
from app.models.project import Project
from app.services.organization_finance import balances, eligible_projects
from app.services.project_people import organization_accounts, organization_names


async def workspace(db, org, user, role):
    claims_query = select(ExpenseClaim).where(ExpenseClaim.org_id == org)
    if not role:
        claims_query = claims_query.where(ExpenseClaim.applicant == user.id)
    claims = (
        await db.scalars(claims_query.order_by(ExpenseClaim.created_at.desc()))
    ).all()
    claim_ids = [c.id for c in claims]
    lines = (
        await db.scalars(
            select(ExpenseLine)
            .where(ExpenseLine.claim_id.in_(claim_ids))
            .order_by(ExpenseLine.day, ExpenseLine.id)
        )
    ).all()
    sums = await balances(db, [line.id for line in lines])
    projects = await eligible_projects(db, org, user)
    project_names = dict(
        (
            await db.execute(
                select(Project.id, Project.name).where(
                    Project.lab_id == org,
                    Project.id.in_(
                        [line.project_id for line in lines if line.project_id]
                    ),
                )
            )
        ).all()
    )
    grouped, files, history = defaultdict(list), defaultdict(list), defaultdict(list)
    for line in lines:
        grouped[line.claim_id].append(
            {
                **line.as_dict(),
                **sums[line.id],
                "project": project_names.get(line.project_id),
            }
        )
    for cid, fid, name in await db.execute(
        select(ExpenseFile.claim_id, ExpenseFile.id, ExpenseFile.name).where(
            ExpenseFile.claim_id.in_(claim_ids)
        )
    ):
        files[cid].append({"id": fid, "name": name})
    payments = {}
    for payment, line, amount in await db.execute(
        select(Payment, ExpenseLine, PaymentAllocation.amount)
        .join(PaymentAllocation, PaymentAllocation.payment_id == Payment.id)
        .join(ExpenseLine, ExpenseLine.id == PaymentAllocation.line_id)
        .where(Payment.org_id == org, ExpenseLine.claim_id.in_(claim_ids))
        .order_by(Payment.created_at.desc())
    ):
        view = payments.setdefault(
            payment.id,
            {
                **payment.as_dict(),
                "number": f"FK-{payment.number:06d}",
                "allocations": [],
            },
        )
        view["allocations"].append(
            {"line_id": line.id, "claim_id": line.claim_id, "amount": amount}
        )
    funds = (
        await db.scalars(select(Fund).where(Fund.org_id == org).order_by(Fund.name))
    ).all()
    allowed = [
        f.id for f in funds if role in ("finance", "both") or f.manager_id == user.id
    ]
    receipts = defaultdict(list)
    for receipt in await db.scalars(
        select(FundReceipt)
        .where(FundReceipt.fund_id.in_(allowed))
        .order_by(FundReceipt.day)
    ):
        receipts[receipt.fund_id].append(receipt.as_dict())
    fund_lines = (
        await db.execute(
            select(ExpenseLine.id, ExpenseLine.fund_id, ExpenseLine.approved).where(
                ExpenseLine.fund_id.in_(allowed), ExpenseLine.approved.is_not(None)
            )
        )
    ).all()
    fund_balances = await balances(db, [line.id for line in fund_lines])
    totals = defaultdict(lambda: {"approved": 0, "paid": 0})
    for lid, fid, approved in fund_lines:
        totals[fid]["approved"] += approved
        totals[fid]["paid"] += fund_balances[lid]["paid"]
    fund_views = []
    for fund in funds:
        view = {"id": fund.id, "name": fund.name}
        if fund.id in allowed:
            approved, paid = totals[fund.id]["approved"], totals[fund.id]["paid"]
            received = sum(r["amount"] for r in receipts[fund.id])
            view.update(
                **fund.as_dict(excludes=["id", "name"]),
                received=received,
                paid=paid,
                committed=approved - paid,
                available_budget=fund.budget - approved,
                available_cash=received - approved,
                receipts=receipts[fund.id],
            )
        fund_views.append(view)
    subjects = [*claim_ids, *payments, *allowed]
    events = (
        await db.scalars(
            select(FinanceEvent)
            .where(FinanceEvent.org_id == org, FinanceEvent.subject.in_(subjects))
            .order_by(FinanceEvent.at, FinanceEvent.request_id)
        )
    ).all()
    people = await organization_names(
        db, org, {c.applicant for c in claims} | {e.actor for e in events}
    )
    for e in events:
        history[e.subject].append(
            {
                "at": e.at,
                "actor": people.get(e.actor, str(e.actor)),
                "action": e.action,
                "reason": e.reason,
            }
        )
    for payment in payments.values():
        payment["history"] = history[payment["id"]]
    members = (
        [
            {"id": u.id, "name": n}
            for u, n in await db.execute(organization_accounts(org))
        ]
        if role in ("finance", "both")
        else []
    )
    return {
        "members": members,
        "role": role,
        "user_id": user.id,
        "projects": [{"id": k, "name": v} for k, v in projects.items()],
        "funds": fund_views,
        "payments": list(payments.values()),
        "claims": [
            {
                **c.as_dict(),
                "number": f"BX-{c.number:06d}",
                "applicant_name": people.get(c.applicant, str(c.applicant)),
                "lines": grouped[c.id],
                "files": files[c.id],
                "history": history[c.id],
            }
            for c in claims
        ],
    }
