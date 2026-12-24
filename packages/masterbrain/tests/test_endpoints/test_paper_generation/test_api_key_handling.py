"""Paper sections must use the active service, without copying credentials to state."""

import json

import httpx2
import pytest
from masterbrain import configs
from masterbrain.endpoints.paper_generation.logic.generate_paper import generate_paper
from masterbrain.endpoints.paper_generation.types import SupportedModels
from masterbrain.providers import ModelClient
from masterbrain.providers.scoped import ProviderCredential, bind_credential
from masterbrain.usage import InMemoryUsageSink, bind_usage_sinks


@pytest.mark.asyncio
async def test_missing_key_fails_before_request(monkeypatch):
    monkeypatch.setattr(configs, "DASHSCOPE_CLIENT", ModelClient("qwen", ""))
    with bind_credential(None), pytest.raises(ValueError, match="API key"):
        await generate_paper(["example"], SupportedModels(name="qwen3.5-flash"), False)


@pytest.mark.asyncio
@pytest.mark.parametrize("scoped", [True, False])
async def test_all_sections_use_one_service_and_meter_each_call(monkeypatch, scoped):
    calls = []

    async def send(self, request, **kwargs):
        calls.append(request)
        return httpx2.Response(
            200,
            request=request,
            json={
                "id": "paper",
                "model": "paper-deployment",
                "created": 1234,
                "object": "chat.completion",
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {
                            "role": "assistant",
                            "content": json.dumps({"content": f"section {len(calls)}"}),
                        },
                    }
                ],
                "usage": {
                    "prompt_tokens": 6,
                    "completion_tokens": 4,
                    "total_tokens": 10,
                },
            },
        )

    monkeypatch.setattr(httpx2.AsyncClient, "send", send)
    monkeypatch.setattr(configs, "DASHSCOPE_CLIENT", ModelClient("qwen", "default-key"))
    credential = (
        ProviderCredential(
            "qwen", "tenant-key", "https://synthetic.test/v1", "team/writer"
        )
        if scoped
        else None
    )
    sink = InMemoryUsageSink()
    with bind_credential(credential), bind_usage_sinks(sink):
        paper = await generate_paper(
            ["example"], SupportedModels(name="qwen3.5-flash"), False
        )
    assert len(sink.events) == len(calls) == 6
    assert all(f"section {i}" in paper for i in range(1, 7))
    assert all(event.usage.total_tokens == 10 for event in sink.events)
    for request in calls:
        assert request.url.host == (
            "synthetic.test" if scoped else "dashscope.aliyuncs.com"
        )
        assert request.headers["authorization"] == (
            "Bearer tenant-key" if scoped else "Bearer default-key"
        )
        assert json.loads(request.content)["model"] == (
            "team/writer" if scoped else "qwen3.5-flash"
        )
        assert (
            b"tenant-key" not in request.content
            and b"default-key" not in request.content
        )
