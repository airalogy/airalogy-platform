import asyncio
import json

from fastapi import HTTPException

from app.services.aira_progress import turn_events


def test_stream_only_reports_public_stages_and_safe_failures():
    async def exercise():
        async def fail(report):
            report("searching")
            raise HTTPException(403, "private title")

        events = [part async for part in turn_events(fail)]
        assert events[-1] == "data: [DONE]\n\n"
        assert [json.loads(part[6:])["data"] for part in events[:-1]] == [
            {"stage": "searching"}, {"status": 403}
        ]

    asyncio.run(exercise())


def test_disconnect_awaits_worker_cleanup_before_releasing_session():
    async def exercise():
        cleaned = asyncio.Event()

        async def generate(report):
            try:
                report("planning")
                await asyncio.Event().wait()
            finally:
                cleaned.set()

        stream = turn_events(generate)
        assert "planning" in await anext(stream)
        await stream.aclose()
        assert cleaned.is_set()

    asyncio.run(exercise())
