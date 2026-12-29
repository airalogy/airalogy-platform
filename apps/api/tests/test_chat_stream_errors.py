import asyncio
import uuid
from contextlib import asynccontextmanager

import httpx
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse

from app.config import config
from app.libs import aira_engine
from app.models.chat import Chat, ChatType
from app.routers.chats.utils import build_chat_stream_error_data


def test_production_model_timeout_hides_exception_detail(monkeypatch):
    monkeypatch.setattr(config, "APP_ENV", "production")

    data = build_chat_stream_error_data(
        httpx.ReadTimeout("internal upstream timeout detail"),
        chat_id=uuid.uuid4(),
        model="qwen3.5-plus",
    )

    assert data["code"] == "MODEL_TIMEOUT"
    assert data["stage"] == "model"
    assert data["model"] == "qwen3.5-plus"
    assert data["retryable"] is True
    assert "debug" not in data


def test_development_model_error_includes_debug_detail(monkeypatch):
    monkeypatch.setattr(config, "APP_ENV", "development")

    data = build_chat_stream_error_data(
        HTTPException(status_code=401, detail="invalid upstream credential"),
        chat_id=uuid.uuid4(),
        model="gpt-4.1",
    )

    assert data["code"] == "MODEL_AUTHENTICATION_FAILED"
    assert data["http_status"] == 401
    assert data["retryable"] is False
    assert data["debug"] == {
        "exception": "HTTPException",
        "detail": "invalid upstream credential",
    }


def test_model_connection_failure_is_retryable(monkeypatch):
    monkeypatch.setattr(config, "APP_ENV", "production")
    request = httpx.Request("POST", "http://aira-engine.local/api/chat")

    data = build_chat_stream_error_data(
        httpx.ConnectError("connection refused", request=request),
        chat_id=uuid.uuid4(),
        model="qwen3.5-flash",
    )

    assert data["code"] == "MODEL_UNAVAILABLE"
    assert data["retryable"] is True


def test_protocol_generation_uses_aira_engine_single_file_endpoint(monkeypatch):
    captured: dict[str, object] = {}

    async def mock_stream_request(path, json_body, **_):
        captured["path"] = path
        captured["json"] = json_body
        yield "# Generated Protocol"

    chat = Chat(
        user_id=uuid.uuid4(),
        context={"instruction": "Create a sample protocol"},
        messages=[],
        type=ChatType.PROTOCOL_GENERATE,
        model={"name": "qwen3.5-flash"},
        model_type=1,
    )

    async def consume_stream():
        return [chunk async for chunk in aira_engine.protocol_generate_aimd(chat)]

    monkeypatch.setattr(aira_engine, "stream_request", mock_stream_request)

    assert asyncio.run(consume_stream()) == ["# Generated Protocol"]
    assert captured["path"] == "endpoints/single_protocol_file_generation"
    assert captured["json"]["prefer_client_assigners"] is True


def test_code_edit_declares_client_support_without_changing_user_files(monkeypatch):
    captured = {}
    async def mock_request(path, payload, **kwargs):
        captured.update(payload)
        return {"message": "synthetic"}
    monkeypatch.setattr(aira_engine, "json_request", mock_request)
    payload = {"model": {"name": "qwen3.5-flash"}, "prompt": "synthetic", "files": []}
    asyncio.run(aira_engine.protocol_code_edit(payload))
    assert captured["prefer_client_assigners"] is True
    assert captured["files"] == []
    assert "prefer_client_assigners" not in payload


def test_stream_request_preserves_upstream_http_error(monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            429,
            json={"detail": "upstream quota exceeded"},
            request=request,
        )

    @asynccontextmanager
    async def mock_aira_engine_client():
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://aira-engine.local",
        ) as client:
            yield client

    async def consume_stream():
        return [chunk async for chunk in aira_engine.stream_request("chat", {})]

    monkeypatch.setattr(aira_engine, "_aira_engine_client", mock_aira_engine_client)

    with pytest.raises(HTTPException) as error:
        asyncio.run(consume_stream())

    assert error.value.status_code == 429
    assert error.value.detail == "upstream quota exceeded"


def test_stream_request_reads_package_transport_error_body(monkeypatch):
    app = FastAPI()

    @app.post("/api/chat")
    async def reject_request():
        return JSONResponse(
            status_code=400,
            content={"detail": "model request was rejected"},
        )

    @asynccontextmanager
    async def mock_aira_engine_client():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://aira-engine.local",
        ) as client:
            yield client

    async def consume_stream():
        return [chunk async for chunk in aira_engine.stream_request("chat", {})]

    monkeypatch.setattr(aira_engine, "_aira_engine_client", mock_aira_engine_client)

    with pytest.raises(HTTPException) as error:
        asyncio.run(consume_stream())

    assert error.value.status_code == 400
    assert error.value.detail == "model request was rejected"
