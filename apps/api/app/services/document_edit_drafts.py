"""Private editor buffers expire independently of the shared document."""

import asyncio
import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select, tuple_

from app.database import sessionmanager
from app.models.research_document import ResearchDocumentEditDraft as Draft

LIFETIME = timedelta(days=30)
BATCH_SIZE = 200


async def expire_batch(db):
    keys = (
        select(Draft.document_id, Draft.user_id)
        .where(Draft.updated_at <= datetime.now(UTC) - LIFETIME)
        .order_by(Draft.updated_at)
        .limit(BATCH_SIZE)
        .with_for_update(skip_locked=True)
    )
    result = await db.execute(
        delete(Draft)
        .where(tuple_(Draft.document_id, Draft.user_id).in_(keys))
        .execution_options(synchronize_session=False)
    )
    await db.commit()
    return result.rowcount


async def run_draft_cleanup(stop: asyncio.Event):
    from app.services.aira_drafts import expire_aira_batch

    while not stop.is_set():
        delay = 3600
        try:
            async with sessionmanager.session() as db:
                if max(await expire_batch(db), await expire_aira_batch(db)) == BATCH_SIZE:
                    delay = 1
        except Exception:
            logging.getLogger(__name__).exception("Could not expire document drafts")
        try:
            await asyncio.wait_for(stop.wait(), timeout=delay)
        except TimeoutError:
            pass
