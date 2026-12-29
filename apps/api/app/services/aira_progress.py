"""Small UI data events for host tools. Never stream model/guard payloads."""

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from typing import Literal

from app.services.aira_context import measure_turn
from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field


class ReadingProgress(BaseModel):
    stage: Literal["outline", "planning", "searching", "reading", "read", "synthesizing", "checking"]
    total: int
    completed: int
    batch: int
    batches: int
    title: str = Field(max_length=120)


Stage = Literal["planning", "searching", "research", "literature", "composing", "verifying", "drafting"]
Report = Callable[[Stage | ReadingProgress], None]


def _event(kind: str, data: dict) -> str:
    payload = {"type": f"data-{kind}", "data": data, "transient": True}
    return "data: " + json.dumps(payload, ensure_ascii=False) + "\n\n"


async def turn_events(run: Callable[[Report], Awaitable[dict]]):
    # A single worker owns the request's DB session through commit. Await its
    # cancellation before FastAPI releases that session on disconnect.
    events: asyncio.Queue[str | None] = asyncio.Queue()

    def report(stage: Stage | ReadingProgress):
        if isinstance(stage, ReadingProgress):
            events.put_nowait(_event("reading", stage.model_dump()))
            return
        events.put_nowait(_event("progress", {"stage": stage}))

    async def worker():
        try:
            with measure_turn() as measured:
                result = await run(report)
            if measured:
                events.put_nowait(_event("context", measured[0]))
            events.put_nowait(_event("conversation", jsonable_encoder(result)))
        except HTTPException as exc:
            error = {"status": exc.status_code}
            if exc.detail == "Reload conversation before continuing":
                error["detail"] = exc.detail
            events.put_nowait(_event("failure", error))
        except Exception as exc:
            logging.getLogger(__name__).error("Aira turn failed (%s)", type(exc).__name__)
            events.put_nowait(_event("failure", {"status": 500}))
        finally:
            events.put_nowait(None)

    task = asyncio.create_task(worker())
    try:
        while True:
            try:
                event = await asyncio.wait_for(events.get(), 12)
            except TimeoutError:
                yield ": keepalive\n\n"
                continue
            if event is None:
                break
            yield event
        yield "data: [DONE]\n\n"
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


def stream_turn(run: Callable[[Report], Awaitable[dict]]):
    return StreamingResponse(
        turn_events(run),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-store, no-transform",
            "X-Accel-Buffering": "no",
            "x-vercel-ai-ui-message-stream": "v1",
        },
    )
