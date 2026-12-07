"""Initiate a verified host recovery. Only the successor can complete it."""

import argparse
import asyncio

from fastapi import HTTPException
from sqlalchemy import select
from migrations.model_registry import import_models

from app.database import sessionmanager
from app.models.lab import LabRole, LabUser
from app.models.user import User
from app.services.organization_ownership import configured_org, propose


async def issue(username, reference):
    reference = reference.strip()
    if not 1 <= len(reference) <= 160:
        raise ValueError("Provide the institution's verification reference (1–160 characters)")
    import_models()
    async with sessionmanager.session() as db:
        lab = await configured_org(db, lock=True)
        old = (await db.execute(select(LabUser.user_id).where(
            LabUser.lab_id == lab.id, LabUser.role == LabRole.OWNER,
        ))).scalar_one()
        successor = await db.scalar(select(User.id).where(User.username == username))
        if not successor:
            raise ValueError("Unknown successor username")
        transfer = await propose(db, lab, old, successor, recovery_reference=reference)
        await db.commit()
        return transfer.id


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("username", help="Verified successor's existing organization username")
    parser.add_argument("--reference", required=True, help="Institution's verification or approval reference")
    args = parser.parse_args()
    try:
        print("Pending successor confirmation:", asyncio.run(issue(args.username, args.reference)))
    except (HTTPException, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
