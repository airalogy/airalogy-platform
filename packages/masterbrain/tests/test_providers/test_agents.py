"""Exercise actual SDK serialization and Pydantic AI loops without a remote model."""

import asyncio
import json

import httpx2
import pytest
from masterbrain.agents import structured_output
from masterbrain.endpoints.chat.qa.language.logic import generate_stream
from masterbrain.endpoints.chat.qa.language.types import ChatInput
from masterbrain.providers import ModelClient
from masterbrain.providers.scoped import ProviderCredential, bind_credential
from masterbrain.usage import InMemoryUsageSink, bind_usage_sinks
from openai import AuthenticationError
from pydantic import BaseModel

DEPLOYMENT = "team/qwen3.8-flash"
QWEN = ProviderCredential(
    "qwen", "local-synthetic", "https://example.test/v1", DEPLOYMENT
)
USAGE = {"prompt_tokens": 9, "completion_tokens": 3, "total_tokens": 12}


class Answer(BaseModel):
    answer: str


def reply(content=None, *, calls=None):
    message = {"role": "assistant", "content": content}
    if calls:
        message["tool_calls"] = calls
    return {
        "id": "req-123",
        "model": "actual",
        "created": 12345,
        "object": "chat.completion",
        "usage": USAGE,
        "choices": [
            {
                "index": 0,
                "message": message,
                "finish_reason": "tool_calls" if calls else "stop",
            }
        ],
    }


def chunks(*deltas):
    events = []
    for delta in (*deltas, {}):
        payload = {
            "object": "chat.completion.chunk",
            "model": "actual",
            "id": "chat123",
            "created": 12345,
            "choices": [
                {"index": 0, "delta": delta, "finish_reason": None if delta else "stop"}
            ],
        }
        events.append(json.dumps(payload))
    events.append(json.dumps({**payload, "choices": [], "usage": USAGE}))
    return "".join(f"data: {e}\n\n" for e in [*events, "[DONE]"])


@pytest.fixture
def upstream(monkeypatch):
    requests = []
    responses = []

    async def send(self, request, **kwargs):
        requests.append(request)
        status, payload = responses.pop(0)
        if isinstance(payload, str):
            return httpx2.Response(
                status,
                request=request,
                text=payload,
                headers={"content-type": "text/event-stream"},
            )
        return httpx2.Response(status, request=request, json=payload)

    monkeypatch.setattr(httpx2.AsyncClient, "send", send)
    sink = InMemoryUsageSink()
    with bind_usage_sinks(sink), bind_credential(QWEN):
        yield requests, responses, sink.events


@pytest.mark.asyncio
async def test_agent_stream_replays_tool_history_and_meters_final_usage(upstream):
    requests, responses, events = upstream
    responses.append(
        (
            200,
            chunks(
                {"role": "assistant", "reasoning_content": "checking"},
                {"content": "Good"},
                {"content": " morning"},
            ),
        )
    )
    messages = [
        {"role": "user", "content": "Prior question"},
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": "t1",
                    "type": "function",
                    "function": {
                        "name": "inject_airalogy_protocols",
                        "arguments": "{}",
                    },
                }
            ],
        },
        {"role": "tool", "content": "Existing result", "tool_call_id": "t1"},
        {"role": "assistant", "content": "Prior answer"},
        {"role": "user", "content": "And now?"},
    ]
    chat = ChatInput(
        model={"name": "qwen3.8-flash", "enable_thinking": True}, messages=messages
    )
    output = "".join([x async for x in generate_stream(chat)])
    assert output == "<think>\nchecking\n</think>\nGood morning"
    assert len(events) == len(requests) == 1
    payload = json.loads(requests[0].content)
    assert payload["model"] == DEPLOYMENT
    # The SDK may append a notice about retired history tools.
    conversation = [msg for msg in payload["messages"] if msg["role"] != "system"]
    assert any(msg["content"] == "And now?" for msg in conversation)
    assert (
        next(msg for msg in conversation if msg["role"] == "tool")["tool_call_id"]
        == "t1"
    )
    assert payload["enable_thinking"] and not payload["enable_search"]
    assert payload["stream_options"]["include_usage"]
    assert not payload.get("tools")
    assert events[0].usage.total_tokens == 12
    assert events[0].usage.resolved_model == "actual"
    assert events[0].provider_request_id == "chat123"


@pytest.mark.asyncio
async def test_agent_executes_scoped_reads_and_validates_each_round(upstream):
    requests, responses, events = upstream
    calls = []

    async def read_source(source: int) -> dict:
        """Read one visible source by number."""
        calls.append(source)
        return {"title": "synthetic", "source": source}

    responses.extend(
        [
            (
                200,
                reply(
                    calls=[
                        {
                            "id": "c1",
                            "type": "function",
                            "function": {
                                "name": "read_source",
                                "arguments": '{"source":2}',
                            },
                        }
                    ]
                ),
            ),
            (200, reply('{"invalid":"bad"}')),
            (200, reply('{"answer":"done"}')),
        ]
    )
    result = await structured_output(
        "qwen3.8-flash", "Find evidence", "Summarize", Answer, read_tool=read_source
    )
    assert result.answer == "done" and calls == [2]
    assert len(events) == len(requests) == 3
    assert all(event.usage.total_tokens == 12 for event in events)
    assert json.loads(requests[0].content)["tools"]
    assert all(not json.loads(req.content).get("tools") for req in requests[1:])
    second = json.loads(requests[1].content)["messages"]
    assert all(m["role"] != "tool" for m in second)
    evidence = json.loads(next(m["content"] for m in second if m["role"] == "user"))
    assert evidence["authorized_evidence"] == {"title": "synthetic", "source": 2}
    assert evidence["question"] == "Summarize"


@pytest.mark.asyncio
async def test_deepseek_alias_and_qwen_are_isolated(upstream):
    requests, responses, events = upstream
    responses.extend([(200, reply('{"answer":"ok"}'))] * 2)

    async def ask(credential, alias):
        with bind_credential(credential):
            return await structured_output(alias, "Answer", "Test", Answer)

    other = ProviderCredential(
        "openai", "second", "https://other.test/v1", "deepseek-chat"
    )
    await asyncio.gather(ask(other, "gpt-4.1"), ask(QWEN, "qwen3.8-flash"))
    assert {
        (r.url.host, r.headers["Authorization"], json.loads(r.content)["model"])
        for r in requests
    } == {
        ("other.test", "Bearer second", "deepseek-chat"),
        ("example.test", "Bearer local-synthetic", DEPLOYMENT),
    }
    assert "enable_thinking" not in json.loads(
        next(r.content for r in requests if r.url.host == "other.test")
    )
    assert len(events) == 2


@pytest.mark.asyncio
async def test_direct_transport_uses_one_attempt_and_closes_stream(upstream):
    requests, responses, events = upstream
    service = ModelClient("openai", "synthetic", "https://local.test/v1")
    responses.extend(
        [
            (200, reply("ok")),
            (401, {"error": {"message": "rejected"}}),
            (200, chunks({"content": "partial"})),
            (200, {"text": "hello"}),
        ]
    )
    await service.complete(model="gpt-4.1", messages=[])
    with pytest.raises(AuthenticationError):
        await service.complete(model="gpt-4.1", messages=[])
    stream = await service.complete(model="gpt-4.1", messages=[], stream=True)
    await anext(stream)
    await stream.aclose()
    await service.transcribe(model="whisper-1", file=("sample.wav", b"synthetic"))
    assert requests[-1].url.path.endswith("/audio/transcriptions")
    assert [event.status for event in events] == [
        "succeeded",
        "failed",
        "cancelled",
        "succeeded",
    ]
    assert events[0].usage.total_tokens == 12
    assert events[-1].usage.source == "unavailable"
    assert all(event.usage.provider_cost is None for event in events)


@pytest.mark.asyncio
async def test_agent_refuses_unsupported_claim_without_evidence(upstream):
    from masterbrain.agents import AgentOutputError

    requests, responses, events = upstream
    responses.extend([(200, reply('{"answer":"unverified"}'))] * 2)

    async def read_source(source: int) -> str:
        """Read one authorized source."""
        raise AssertionError("The provider never requested a source")

    with pytest.raises(AgentOutputError):
        await structured_output(
            "qwen3.8-flash",
            "Use authorized evidence.",
            "Question",
            Answer,
            read_tool=read_source,
        )
    assert len(requests) == len(events) == 2


@pytest.mark.asyncio
async def test_stream_rejection_is_sanitized_and_metered(upstream):
    from fastapi import HTTPException
    from masterbrain.endpoints.chat.qa.language.router import language_stream

    requests, responses, events = upstream
    responses.append((401, {"error": {"message": "PRIVATE FAILURE"}}))
    with pytest.raises(HTTPException) as caught:
        await language_stream(
            ChatInput(messages=[{"role": "user", "content": "question"}])
        )
    assert caught.value.status_code == 502
    assert "PRIVATE" not in caught.value.detail
    assert len(requests) == len(events) == 1
    assert events[0].status == "failed"


@pytest.mark.asyncio
async def test_close_chat_after_first_token_stops_provider_and_meters_cancellation(
    monkeypatch,
):
    from masterbrain.endpoints.chat.qa.language.router import language_stream

    closed = asyncio.Event()

    class BlockingStream(httpx2.AsyncByteStream):
        async def __aiter__(self):
            yield (
                chunks({"role": "assistant", "content": "first"})
                .split("\n\n")[0]
                .encode()
                + b"\n\n"
            )
            await asyncio.Event().wait()

        async def aclose(self):
            closed.set()

    async def send(self, request, **kwargs):
        return httpx2.Response(
            200,
            request=request,
            stream=BlockingStream(),
            headers={"content-type": "text/event-stream"},
        )

    monkeypatch.setattr(httpx2.AsyncClient, "send", send)
    sink = InMemoryUsageSink()
    async with asyncio.timeout(3):
        with bind_usage_sinks(sink), bind_credential(QWEN):
            stream = await language_stream(
                ChatInput(messages=[{"role": "user", "content": "question"}])
            )
            assert await anext(stream) == "first"
            await stream.aclose()
            await closed.wait()
    assert [event.status for event in sink.events] == ["cancelled"]


@pytest.mark.asyncio
async def test_failed_provider_is_not_replaced_by_another_model(upstream):
    from masterbrain.agents import AgentOutputError

    requests, responses, events = upstream
    responses.append((500, {"error": {"message": "synthetic fault"}}))
    with pytest.raises(AgentOutputError):
        await structured_output("qwen3.8-flash", "Answer", "Test", Answer)
    assert len(events) == len(requests) == 1
    assert events[0].status == "failed"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("stage", "data"),
    [
        ("goal", {"goal": "Test"}),
        ("strategy", {"researchable": True, "strategy": "Test"}),
        ("protocol", {"end_path": False, "protocol_index": 0}),
        ("values", {"thought": "", "values": {"demo": 1}}),
    ],
)
async def test_aira_step_schema_through_embedded_agent(upstream, stage, data):
    from pathlib import Path

    from masterbrain.endpoints.aira.router import post_aira
    from masterbrain.endpoints.aira.types import AiraInput

    requests, responses, events = upstream
    fixture = (
        Path(__file__).parents[1]
        / "test_endpoints/test_aira/json/aira_input"
        / f"aira_input_for_{stage}.json"
    )
    payload = json.loads(fixture.read_text())
    payload["model"] = "qwen3.8-flash"
    responses.append((200, reply(json.dumps(data))))
    result = await post_aira(AiraInput.model_validate(payload))
    assert result.mode == "ai"
    for field, value in data.items():
        assert getattr(result.data, field) == value
    assert len(events) == len(requests) == 1


@pytest.mark.asyncio
async def test_direct_stream_records_provider_usage_after_content(upstream):
    requests, responses, events = upstream
    responses.append((200, chunks({"content": "answer"})))
    client = ModelClient("openai", "synthetic", "https://example.test/v1", "team/name")
    stream = await client.complete(model="gpt-4.1", messages=[], stream=True)
    seen = [chunk async for chunk in stream]
    assert not seen[-1].choices and seen[-1].usage.total_tokens == 12
    assert json.loads(requests[0].content)["model"] == "team/name"
    assert len(events) == 1
    assert events[0].usage.total_tokens == 12 and events[0].usage.source == "provider"
    assert events[0].usage.requested_model == "team/name"
    assert events[0].status == "succeeded"


def test_slot_description_braces_are_not_reinterpreted():
    from masterbrain.endpoints.chat.field_input.logic.prompts.system import (
        create_slot_extraction_prompt,
    )

    prompt = create_slot_extraction_prompt([("test", "{input} and {{var|example}}")])
    text = prompt.format(
        history="",
        input="user",
        slots="",
        check="",
        current_datetime="",
        is_from_image="",
    )
    assert "{input} and {{var|example}}" in text


@pytest.mark.asyncio
async def test_upstream_cancellation_wakes_chat_consumer(monkeypatch):
    from masterbrain.endpoints.chat.qa.language import logic

    async def cancelled(*args, **kwargs):
        yield "first"
        raise asyncio.CancelledError()

    monkeypatch.setattr(logic, "stream_chat", cancelled)
    stream = generate_stream(
        ChatInput(messages=[{"role": "user", "content": "question"}])
    )
    async with asyncio.timeout(2):
        assert await anext(stream) == "first"
        with pytest.raises(asyncio.CancelledError):
            await anext(stream)
