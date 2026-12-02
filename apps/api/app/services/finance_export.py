"""Portable reconciliation package with protected originals and allocation detail."""

import csv
import json
from datetime import date
from uuid import UUID
from fastapi import HTTPException
from io import StringIO
from pathlib import PurePath
import re
from tempfile import SpooledTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile

from fastapi.encoders import jsonable_encoder
from sqlalchemy import select

from app.models.organization_finance import (
    ExpenseClaim,
    ExpenseFile,
    FinanceBankBalance,
)


def csv_data(headers, rows):
    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(headers)
    for row in rows:
        # Neutralize spreadsheet formulas in user text without corrupting numeric amounts.
        writer.writerow(
            [
                "'" + v
                if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@"))
                else v
                for v in row
            ]
        )
    return output.getvalue().encode("utf-8-sig")


async def export_package(db, org, view):
    output = SpooledTemporaryFile(max_size=8 * 1024 * 1024)
    try:
        claim_numbers = {c["id"]: c["number"] for c in view["claims"]}
        paths = {}
        for claim in view["claims"]:
            for evidence in claim["files"]:
                suffix = PurePath(evidence["name"]).suffix
                suffix = suffix if re.fullmatch(r"\.[a-zA-Z0-9]{1,10}", suffix) else ""
                path = f"attachments/{claim['number']}/{evidence['id']}{suffix}"
                evidence["archive_path"] = paths[evidence["id"]] = path
        with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
            archive.writestr(
                "finance.json", json.dumps(jsonable_encoder(view), ensure_ascii=False)
            )
            balances = await db.execute(
                select(FinanceBankBalance.day, FinanceBankBalance.amount)
                .where(FinanceBankBalance.org_id == org)
                .order_by(FinanceBankBalance.day)
            )
            archive.writestr(
                "bank-balances.csv",
                csv_data(["对账日期", "银行日终余额(分)"], balances),
            )
            archive.writestr(
                "claims.csv",
                csv_data(
                    [
                        "申请单号",
                        "申请人",
                        "收款人",
                        "申请日期",
                        "事由",
                        "审批状态",
                        "明细编号",
                        "费用日期",
                        "费用说明",
                        "发票号",
                        "项目编号",
                        "项目名称",
                        "经费编号",
                        "申请金额(分)",
                        "核准金额(分)",
                        "处理中(分)",
                        "实付金额(分)",
                        "核准未付(分)",
                        "记账日期",
                        "凭证号",
                    ],
                    (
                        (
                            c["number"],
                            c["applicant_name"],
                            c["supplier"] or c["applicant_name"],
                            c["created_at"],
                            c["title"],
                            c["status"],
                            line["id"],
                            line["day"],
                            line["title"],
                            line["invoice"],
                            line["project_id"],
                            line["project"],
                            line["fund_id"],
                            line["requested"],
                            line["approved"],
                            line["processing"],
                            line["paid"],
                            line["approved"] - line["paid"]
                            if line["approved"] is not None
                            else None,
                            c["booked_on"],
                            c["voucher"],
                        )
                        for c in view["claims"]
                        for line in c["lines"]
                    ),
                ),
            )
            archive.writestr(
                "payments.csv",
                csv_data(
                    [
                        "付款单号",
                        "状态",
                        "银行日期",
                        "流水号",
                        "申请单号",
                        "明细编号",
                        "分配金额(分)",
                    ],
                    (
                        (
                            p["number"],
                            p["status"],
                            p["day"],
                            p["reference"],
                            claim_numbers[a["claim_id"]],
                            a["line_id"],
                            a["amount"],
                        )
                        for p in view["payments"]
                        for a in p["allocations"]
                    ),
                ),
            )
            archive.writestr(
                "bookings.csv",
                csv_data(
                    ["单据ID", "申请单号", "事由", "记账日期", "凭证号"],
                    (
                        (c["id"], c["number"], c["title"], c["booked_on"], c["voucher"])
                        for c in view["claims"]
                        if c["status"] in ("approved", "archived")
                    ),
                ),
            )
            originals = await db.stream(
                select(ExpenseFile.id, ExpenseFile.content)
                .join(ExpenseClaim)
                .where(ExpenseClaim.org_id == org)
                .execution_options(yield_per=1)
            )
            async for fid, data in originals:
                # The manifest preserves original filenames and their safe archive paths.
                archive.writestr(paths[fid], data)
        output.seek(0)
        return output
    except BaseException:
        output.close()
        raise


def chunks(file):
    try:
        while chunk := file.read(128 * 1024):
            yield chunk
    finally:
        file.close()


def returned_bookings(data):
    result = {}
    try:
        rows = csv.DictReader(StringIO(data.decode("utf-8-sig")), strict=True)
        required = {"单据ID", "申请单号", "记账日期", "凭证号"}
        if (
            not rows.fieldnames
            or not required.issubset(rows.fieldnames)
            or len(rows.fieldnames) != len(set(rows.fieldnames))
        ):
            raise ValueError("Missing or duplicate columns")
        for index, row in enumerate(rows, 2):
            voucher = (row["凭证号"] or "").strip()
            day = (row["记账日期"] or "").strip()
            if not voucher and not day:
                continue
            cid = UUID(row["单据ID"])
            if not voucher or len(voucher) > 255 or cid in result or None in row:
                raise ValueError(f"Invalid entry on row {index}")
            result[cid] = (row["申请单号"], date.fromisoformat(day), voucher)
    except (ValueError, TypeError, csv.Error) as exc:
        raise HTTPException(
            422, "Check the booking CSV columns, dates and voucher numbers"
        ) from exc
    if not result:
        raise HTTPException(
            422, "Enter a booking date and voucher in the exported bookings.csv"
        )
    return result
