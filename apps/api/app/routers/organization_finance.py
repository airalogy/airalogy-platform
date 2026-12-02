"""Organization-controlled funding, payables and bank reconciliation."""

from hashlib import sha256
from typing import Annotated
from urllib.parse import quote
from uuid import UUID, uuid4

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import Response, StreamingResponse
from pydantic import ValidationError
from sqlalchemy import exists, select

from app.database import DBSession
from app.models.lab import LabRole
from app.models.organization_finance import (
    ExpenseClaim,
    ExpenseFile,
    ExpenseLine,
    FinanceSettings,
    Fund,
    FundReceipt,
)
from app.routers.depends import CurrentUser
from app.services import finance_forms as forms
from app.services import finance_overview
from app.services import organization_finance as finance
from app.services.finance_workspace import workspace
from app.services.finance_export import chunks, export_package, returned_bookings
from app.services.project_people import organization_accounts

router = APIRouter(prefix="/organization-finance/{org}", tags=["organization-finance"])


@router.get("/settings")
async def settings(
    org: UUID, current_user: CurrentUser, db_session: DBSession, response: Response
):
    response.headers["Cache-Control"] = "private, no-store"
    cfg, _ = await finance.access(db_session, current_user, org, settings=True)
    people = await db_session.execute(organization_accounts(org))
    owners = {
        m.user_id
        for m in await db_session.scalars(finance_overview.members(org))
        if m.role == LabRole.OWNER
    }
    return {
        "enabled": bool(cfg and cfg.enabled),
        "revision": cfg.revision if cfg else 0,
        "roles": cfg.roles if cfg else {},
        "can_manage_grants": current_user.id in owners,
        "owner_ids": owners,
        "overview_viewers": await finance_overview.grants(db_session, org),
        "people": [{"id": u.id, "name": name} for u, name in people],
    }


@router.put("/settings")
async def configure(
    org: UUID, form: forms.Configure, current_user: CurrentUser, db_session: DBSession
):
    cfg, _ = await finance.access(
        db_session, current_user, org, settings=True, write=True
    )
    digest, prev = await finance.replay(
        db_session, org, current_user, form, "configure"
    )
    if prev:
        return prev
    if form.revision != (cfg.revision if cfg else 0):
        raise HTTPException(409, "Settings changed. Reload and try again")
    roles = {str(uid): role for uid, role in form.roles.items()}
    org_role, _ = await finance_overview.access_info(db_session, org, current_user)
    if org_role == LabRole.OWNER:
        await finance.require_members(db_session, org, form.roles.keys())
        if form.overview_viewers is not None:
            await finance_overview.replace_grants(
                db_session, org, set(form.overview_viewers)
            )
    elif roles != (cfg.roles if cfg else {}) or (
        form.overview_viewers is not None
        and set(form.overview_viewers) != await finance_overview.grants(db_session, org)
    ):
        raise HTTPException(
            403, "Only the organization owner can change finance access"
        )
    if not cfg:
        cfg = FinanceSettings(org_id=org)
        db_session.add(cfg)
    cfg.enabled, cfg.revision = form.enabled, form.revision + 1
    cfg.roles = roles
    return await finance.finish(
        db_session, org, current_user, form, "configure", org, digest
    )


@router.get("")
async def view(
    org: UUID, current_user: CurrentUser, db_session: DBSession, response: Response
):
    response.headers["Cache-Control"] = "private, no-store"
    _, role = await finance.access(db_session, current_user, org)
    data = await workspace(db_session, org, current_user, role)
    data["overview"] = await finance_overview.visible_overview(
        db_session, org, current_user, role
    )
    return data


@router.post("/bank-balance")
async def bank_balance(
    org: UUID, form: forms.BankBalance, current_user: CurrentUser, db_session: DBSession
):
    return await finance_overview.record_balance(db_session, org, current_user, form)


@router.get("/export")
async def export(org: UUID, current_user: CurrentUser, db_session: DBSession):
    _, role = await finance.access(db_session, current_user, org, permission="finance")
    view = await workspace(db_session, org, current_user, role)
    file = await export_package(db_session, org, view)
    return StreamingResponse(
        chunks(file),
        media_type="application/zip",
        headers={
            "Cache-Control": "private, no-store",
            "Content-Disposition": 'attachment; filename="finance.zip"',
        },
    )


MAX_FILES = 8
MAX_BYTES = 16 * 1024 * 1024


@router.post("/claims")
async def submit(
    org: UUID,
    current_user: CurrentUser,
    db_session: DBSession,
    payload: Annotated[str, Form()],
    files: Annotated[list[UploadFile] | None, File()] = None,
):
    await finance.access(db_session, current_user, org, write=True)
    try:
        form = forms.Submit.model_validate_json(payload)
    except ValidationError as exc:
        raise HTTPException(
            422, "Check the expense dates, descriptions and amounts"
        ) from exc
    if len(files or []) > MAX_FILES:
        raise HTTPException(422, "Up to eight attachments per claim")
    evidence = []
    remaining = MAX_BYTES
    for file in files or []:
        content = await file.read(remaining + 1)
        remaining -= len(content)
        if remaining < 0 or not content:
            raise HTTPException(
                422, "Attachments must be nonempty and total at most 16 MiB"
            )
        evidence.append(
            (file.filename or "receipt", sha256(content).hexdigest(), content)
        )
    digest, prev = await finance.replay(
        db_session,
        org,
        current_user,
        form,
        "submit",
        files=[(n, h) for n, h, _ in evidence],
    )
    if prev:
        return prev
    projects = await finance.eligible_projects(db_session, org, current_user)
    if any(line.project_id and line.project_id not in projects for line in form.lines):
        raise HTTPException(422, "Choose an accessible organization project")
    for fid in {line.fund_id for line in form.lines if line.fund_id}:
        await finance.item(db_session, Fund, org, fid)
    active = select(ExpenseClaim.id).where(
        ExpenseClaim.org_id == org,
        ExpenseClaim.status.not_in(("rejected", "withdrawn")),
    )
    invoices = {line.invoice.upper() for line in form.lines if line.invoice}
    checksums = [h for _, h, _ in evidence]
    if (
        len(set(checksums)) != len(checksums)
        or await db_session.scalar(
            select(
                exists().where(
                    ExpenseLine.claim_id.in_(active), ExpenseLine.invoice.in_(invoices)
                )
            )
        )
        or await db_session.scalar(
            select(
                exists().where(
                    ExpenseFile.claim_id.in_(active),
                    ExpenseFile.checksum.in_(checksums),
                )
            )
        )
    ):
        raise HTTPException(409, "Invoice number or attachment already submitted")
    claim = ExpenseClaim(
        number=await finance.next_number(db_session, ExpenseClaim, org),
        id=uuid4(),
        org_id=org,
        applicant=current_user.id,
        title=form.title,
        status="submitted",
        supplier=form.supplier,
    )
    db_session.add(claim)
    await db_session.flush()
    for line in form.lines:
        db_session.add(
            ExpenseLine(
                claim_id=claim.id,
                requested=line.amount,
                invoice=line.invoice.upper(),
                **line.model_dump(exclude={"amount", "invoice"}),
            )
        )
    for name, checksum, data in evidence:
        db_session.add(
            ExpenseFile(
                claim_id=claim.id, name=name[:255], checksum=checksum, content=data
            )
        )
    return await finance.finish(
        db_session, org, current_user, form, "submit", claim.id, digest
    )


@router.get("/files/{fid}")
async def attachment(
    org: UUID, fid: UUID, current_user: CurrentUser, db_session: DBSession
):
    _, role = await finance.access(db_session, current_user, org)
    query = (
        select(ExpenseFile.name, ExpenseFile.content)
        .join(ExpenseClaim)
        .where(ExpenseClaim.org_id == org, ExpenseFile.id == fid)
    )
    if not role:
        query = query.where(ExpenseClaim.applicant == current_user.id)
    row = (await db_session.execute(query)).first()
    if not row:
        raise HTTPException(404, "Attachment unavailable")
    return Response(
        content=row.content,
        media_type="application/octet-stream",
        headers={
            "Cache-Control": "private, no-store",
            "Content-Disposition": "attachment; filename*=UTF-8''"
            + quote(row.name, safe=""),
        },
    )


@router.post("/claims/{cid}/review")
async def decide(
    org: UUID,
    cid: UUID,
    form: forms.Decision,
    current_user: CurrentUser,
    db_session: DBSession,
):
    return await finance.review(db_session, current_user, org, cid, form)


@router.post("/payments")
async def prepare(
    org: UUID, form: forms.Prepare, current_user: CurrentUser, db_session: DBSession
):
    return await finance.prepare(db_session, current_user, org, form)


@router.post("/payments/{pid}/result")
async def result(
    org: UUID,
    pid: UUID,
    form: forms.PaymentResult,
    current_user: CurrentUser,
    db_session: DBSession,
):
    return await finance.settle(db_session, current_user, org, pid, form)


@router.post("/claims/{cid}/booking")
async def book(
    org: UUID,
    cid: UUID,
    form: forms.Booking,
    current_user: CurrentUser,
    db_session: DBSession,
):
    await finance.access(
        db_session, current_user, org, write=True, permission="finance"
    )
    digest, prev = await finance.replay(
        db_session, org, current_user, form, "book", target=cid
    )
    if prev:
        return prev
    claim = await finance.item(db_session, ExpenseClaim, org, cid)
    if claim.status != "approved" or claim.voucher:
        raise HTTPException(409, "Claim must be approved and unbooked")
    claim.voucher, claim.booked_on = form.voucher, form.day
    return await finance.finish(
        db_session, org, current_user, form, "book", cid, digest, form.voucher
    )


@router.post("/bookings/import")
async def import_bookings(
    org: UUID,
    current_user: CurrentUser,
    db_session: DBSession,
    payload: Annotated[str, Form()],
    files: Annotated[list[UploadFile], File()],
):
    await finance.access(
        db_session, current_user, org, write=True, permission="finance"
    )
    try:
        form = forms.Command.model_validate_json(payload)
    except ValidationError as exc:
        raise HTTPException(422, "Invalid request number") from exc
    if len(files) != 1:
        raise HTTPException(422, "Choose one booking CSV")
    data = await files[0].read(4 * 1024 * 1024 + 1)
    if len(data) > 4 * 1024 * 1024:
        raise HTTPException(422, "Booking CSV exceeds 4 MiB")
    digest, prev = await finance.replay(
        db_session,
        org,
        current_user,
        form,
        "import_bookings",
        files=[sha256(data).hexdigest()],
    )
    if prev:
        return prev
    for cid, (number, day, voucher) in returned_bookings(data).items():
        claim = await finance.item(db_session, ExpenseClaim, org, cid)
        if f"BX-{claim.number:06d}" != number or claim.status not in (
            "approved",
            "archived",
        ):
            raise HTTPException(409, "Claim number or approval status does not match")
        if claim.voucher:
            if (claim.voucher, claim.booked_on) != (voucher, day):
                raise HTTPException(409, "Booking conflicts with an existing voucher")
            continue
        claim.voucher, claim.booked_on = voucher, day
        finance.add_event(
            db_session, org, current_user, uuid4(), "book", cid, digest, voucher
        )
    return await finance.finish(
        db_session, org, current_user, form, "import_bookings", org, digest
    )


@router.post("/claims/{cid}/archive")
async def archive(
    org: UUID,
    cid: UUID,
    form: forms.Command,
    current_user: CurrentUser,
    db_session: DBSession,
):
    await finance.access(
        db_session, current_user, org, write=True, permission="finance"
    )
    digest, prev = await finance.replay(
        db_session, org, current_user, form, "archive", target=cid
    )
    if prev:
        return prev
    claim = await finance.item(db_session, ExpenseClaim, org, cid)
    lines = await finance.claim_lines(db_session, cid)
    sums = await finance.balances(db_session, [line.id for line in lines])
    if (
        not claim.voucher
        or claim.status != "approved"
        or any(line.approved != sums[line.id]["paid"] for line in lines)
    ):
        raise HTTPException(
            409, "Reconcile payment and record the accounting voucher before archiving"
        )
    claim.status = "archived"
    return await finance.finish(
        db_session, org, current_user, form, "archive", cid, digest
    )


@router.post("/funds")
async def fund(
    org: UUID, form: forms.FundDetails, current_user: CurrentUser, db_session: DBSession
):
    await finance.access(
        db_session, current_user, org, write=True, permission="finance"
    )
    digest, prev = await finance.replay(db_session, org, current_user, form, "fund")
    if prev:
        return prev
    if form.manager_id:
        await finance.require_members(db_session, org, [form.manager_id])
    row = Fund(id=uuid4(), org_id=org, **form.model_dump(exclude={"request_id"}))
    db_session.add(row)
    return await finance.finish(
        db_session, org, current_user, form, "fund", row.id, digest
    )


@router.post("/funds/{fid}/receipts")
async def receive(
    org: UUID,
    fid: UUID,
    form: forms.Receipt,
    current_user: CurrentUser,
    db_session: DBSession,
):
    await finance.access(
        db_session, current_user, org, write=True, permission="finance"
    )
    digest, prev = await finance.replay(
        db_session, org, current_user, form, "receipt", target=fid
    )
    if prev:
        return prev
    await finance.item(db_session, Fund, org, fid)
    ref = form.reference.upper()
    if await db_session.scalar(
        select(FundReceipt.id).where(
            FundReceipt.org_id == org, FundReceipt.reference == ref
        )
    ):
        raise HTTPException(409, "Receipt already recorded")
    db_session.add(
        FundReceipt(
            org_id=org, fund_id=fid, day=form.day, amount=form.amount, reference=ref
        )
    )
    return await finance.finish(
        db_session, org, current_user, form, "receipt", fid, digest, ref
    )
