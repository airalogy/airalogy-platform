"""Capture only the last real model input of this request, without replacing accounting."""
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from aira_engine.context_window import resolve_window

from app.config import config

_compacted: ContextVar[bool] = ContextVar("aira_compacted", default=False)
_current: ContextVar[list[dict] | None] = ContextVar("aira_window", default=None)


def window_info(model: str) -> dict:
    spec = resolve_window(model, config.AIRA_MODEL_WINDOWS)
    return {"model": model, "capacity": spec.capacity if spec else None, "reserve": spec.reserve if spec else None}


@contextmanager
def measure_turn():
    result: list[dict] = []
    compacted = _compacted.set(False)
    token = _current.set(result)
    try:
        yield result
    finally:
        _current.reset(token)
        _compacted.reset(compacted)


def observe_input(usage: Any) -> None:
    result = _current.get()
    if result is None:
        return
    model = usage.requested_model or usage.resolved_model
    if not model:
        return
    compacted = _compacted.get()
    result[:] = [{**window_info(model), "input": usage.input_tokens or None, "compacted": compacted}]


def mark_compacted() -> None:
    result = _current.get()
    if result is not None:
        _compacted.set(True)
    if result:
        result[0]["compacted"] = True
