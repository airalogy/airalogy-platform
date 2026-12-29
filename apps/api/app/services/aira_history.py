"""Short-lived working context. Always reauthorize the source before loading it."""
import asyncio
import hashlib
from uuid import UUID, uuid4

from aira_engine.context_window import history_size, resolve_window, serialized, summarize_history
from redis.exceptions import RedisError

from app.config import config
from app.libs.redis import get_cache, set_cache
from app.services.aira_context import mark_compacted


def digest(data) -> str:
    return hashlib.sha256(serialized(data).encode()).hexdigest()


async def _read(key: str) -> dict:
    try:
        async with asyncio.timeout(0.75):
            value = await get_cache(key)
            return value if isinstance(value, dict) else {}
    except (RedisError, TimeoutError, ValueError, OSError, RuntimeError):
        return {}


async def _write(key: str, data: dict) -> bool:
    try:
        async with asyncio.timeout(0.75):
            await set_cache(key, data, ex=3600)
        return True
    except (RedisError, TimeoutError, OSError, RuntimeError):
        return False


class Continuation:
    """Opaque, immutable handoff for document and task previews without a stored chat."""

    def __init__(self, *scope):
        self.key = "aira:continuation:1:" + digest([str(x) for x in scope]) + ":"

    async def load(self, token: UUID | None) -> dict:
        return await _read(self.key + str(token)) if token else {}

    async def save(self, data: dict) -> str | None:
        token = str(uuid4())
        return token if await _write(self.key + token, data) else None


async def working_history(rows: list, model: str, ask, *, scope=None, budget=12000,
                          previous="", keep=2) -> tuple[str, list]:
    """Rows are whole turns, including associated tool messages. Never alter stored rows."""
    window = resolve_window(model, config.AIRA_MODEL_WINDOWS)
    capacity = window.capacity if window else 24000
    limit = min(budget, int(capacity * 0.85))
    key = "aira:summary:1:" + digest([str(scope), model]) if scope and len(rows) > keep else None
    start = 0
    # No cache round-trip for short conversations that cannot yet have a checkpoint.
    size = history_size([previous, *rows])
    if key and size >= limit and (saved := await _read(key)):
        n = saved.get("count")
        if (isinstance(n, int) and 0 < n <= len(rows) - keep and saved.get("prefix") == digest(rows[:n])
                and isinstance(saved.get("summary"), str)):
            previous, start = saved["summary"], n
    recent = rows[start:]
    if len(recent) > keep and history_size([previous, *recent]) >= limit:
        # Leave headroom for several turns before the next compaction.
        split = len(recent) - keep
        tail = history_size(recent[split:])
        while split > 1:
            tail += history_size(recent[split - 1])
            if tail >= limit // 3:
                break
            split -= 1
        try:
            summary = await summarize_history(ask, recent[:split], capacity, previous)
            if history_size([summary]) < history_size([previous, *recent[:split]]):
                previous = summary
                recent = recent[split:]
                if key:
                    count = start + split
                    await _write(key, {"prefix": digest(rows[:count]), "count": count, "summary": summary})
        except ValueError:
            # Keep the original when the provider fails to return a usable summary.
            if history_size([previous, *recent]) > capacity:
                raise
    if previous:
        mark_compacted()
    return previous, recent


class PreviewHistory:
    """For read-only responses and editable proposals, advance only on success."""

    def __init__(self, model: str, *scope):
        self.model = model
        self.cache = Continuation(model, *scope)
        self.turns = []
        self.summary = ""
        self.state = {}

    async def resume(self, token, ask):
        self.state = await self.cache.load(token)
        if self.state:
            self.summary, self.turns = await working_history(
                self.state["turns"], self.model, ask,
                previous=self.state["summary"], budget=8000,
            )
        return self.state

    def messages(self):
        return [
            *([{"role": "summary", "text": self.summary}] if self.summary else []),
            *(message for turn in self.turns for message in turn),
        ]

    async def advance(self, question, reply, **extra):
        turn = [{"role": "user", "text": question}, {"role": "assistant", "text": reply}]
        return await self.cache.save({
            "summary": self.summary, "turns": [*self.turns, turn], **extra,
        })
