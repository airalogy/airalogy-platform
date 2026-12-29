from types import SimpleNamespace

from aira_engine.context_window import conversation_turns, resolve_window
from app.services.aira_context import measure_turn, observe_input


def test_per_model_limits_and_deployment_overrides():
    profiles = {"a": {"window": 10000, "max_input": 9000, "max_output": 5000, "reserve": 500}}
    assert resolve_window("a", profiles).capacity == 9000
    profiles["a"]["deployment_limit"] = 4000
    assert resolve_window("a", profiles).capacity == 3500
    assert resolve_window("a-variant", profiles) is None
    assert resolve_window("b", {}) is None
    profiles["a"]["reserve"] = 4000
    assert resolve_window("a", profiles) is None


def test_only_final_input_is_occupancy_and_scopes_do_not_leak():
    def sample(n):
        observe_input(SimpleNamespace(requested_model="unconfigured", resolved_model="other", input_tokens=n))
    with measure_turn() as outer:
        sample(10)
        with measure_turn() as inner:
            sample(30)
        sample(20)
    assert outer[0]["input"] == 20 and inner[0]["input"] == 30
    assert outer[0]["capacity"] is None


def test_compaction_keeps_recent_turns_and_tool_groups():
    messages = [{"role": "user", "content": "你好" * 500}, {"role": "tool", "content": "x"}]
    messages.extend({"role": "user", "content": str(i)} for i in range(3))
    pair = [
        {"role": "assistant", "tool_calls": [{"function": {"name": "processing_user_uploaded_pdf_file"}}]},
        {"role": "tool", "content": "file contents"},
    ]
    turns = conversation_turns([*messages[:2], *pair, *messages[2:]])
    assert turns[0] == messages[:2]
    assert turns[1] == [*pair, messages[2]]
    assert turns[2:] == [[m] for m in messages[3:]]


def test_general_chat_summarizes_only_the_request_copy_and_keeps_actual_usage(monkeypatch):
    import asyncio
    from copy import deepcopy

    from app.libs import aira_engine as ai

    model = "test-compact"
    profile = {"window": 5000, "max_input": 4000, "max_output": 1000, "reserve": 1000}
    monkeypatch.setattr(ai.config, "AIRA_MODEL_WINDOWS", {model: profile})
    original = [{"role": "user", "content": "前" * 3000}]
    original.extend({"role": "user", "content": str(i) * 850} for i in range(3))
    chat = SimpleNamespace(model={"name": model}, messages=deepcopy(original))
    calls = []

    async def summary(prompt, name, **kwargs):
        assert name == model and "前前" in prompt
        observe_input(SimpleNamespace(requested_model=name, input_tokens=3080))
        return {"summary": "summary text"}

    async def answer(path, body, **kwargs):
        calls.append(body["messages"])
        observe_input(SimpleNamespace(requested_model=model, input_tokens=730))
        yield "answer"

    monkeypatch.setattr(ai, "aira_structured_proposal", summary)
    monkeypatch.setattr(ai, "stream_request", answer)

    async def run():
        with measure_turn() as receipt:
            assert [part async for part in ai.chat_qa_language(chat)] == ["answer"]
        return receipt[0]

    result = asyncio.run(run())
    assert result["compacted"] and result["input"] == 730
    assert "summary text" in calls[0][1]["content"]
    assert calls[0][-3:] == original[-3:]
    assert chat.messages == original

    async def invalid(*args, **kwargs):
        raise ValueError("malformed output")

    monkeypatch.setattr(ai, "aira_structured_proposal", invalid)
    assert not asyncio.run(run())["compacted"]
    assert calls[-1][1:] == original


def test_incremental_summary_batches_and_cache_isolation(monkeypatch):
    import asyncio
    from app.services import aira_history as memory
    from aira_engine.context_window import estimate_text

    saved = {}
    calls = []

    async def read(key):
        return saved.get(key, {})

    async def write(key, value):
        saved[key] = value
        return True

    async def summarize(prompt, limit):
        calls.append(prompt)
        assert estimate_text(prompt) < 4000
        return {"summary": f"keep decisions {len(calls)}"}

    async def run():
        model = "tiny"
        monkeypatch.setattr(memory.config, "AIRA_MODEL_WINDOWS", {model: dict(
            window=5000, max_input=4000, max_output=1000, reserve=1000,
        )})
        monkeypatch.setattr(memory, "_read", read)
        monkeypatch.setattr(memory, "_write", write)
        rows = [{"user": "初" * 8000}, {"user": "second"}, {"user": "third"}]
        summary, recent = await memory.working_history(rows, model, summarize, scope="a")
        assert len(calls) >= 3 and recent == rows[-2:]
        assert "keep decisions 1" in calls[1]
        count = len(calls)
        again, last = await memory.working_history(rows + [{"user": "fourth"}], model, summarize, scope="a")
        assert len(calls) == count and again == summary and last[0] == rows[1]
        assert (await memory.working_history(rows[1:] + [{"user": "x"}], model, summarize, scope="a"))[0] == ""
        assert (await memory.working_history(rows[1:] + [{"user": "x"}], model, summarize, scope="b"))[0] == ""
        assert len(rows[0]["user"]) == 8000

    asyncio.run(run())
