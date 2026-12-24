"""One scoped OpenAI SDK transport for compatible model services."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

from openai import AsyncOpenAI, DefaultAsyncHttpxClient

from masterbrain.core.usage import UsageCallTracker

from .registry import DEFAULT_PROVIDER_BASE_URL, ProviderName


@dataclass(frozen=True)
class ModelClient:
    """Configuration only. SDK connections belong to one operation or agent run."""

    provider: ProviderName
    api_key: str = field(repr=False)
    base_url: str = ""
    chat_model: str | None = None

    def sdk(self) -> AsyncOpenAI:
        if not self.api_key.strip():
            raise ValueError("No API key configured for this model service")
        return AsyncOpenAI(
            api_key=self.api_key,
            base_url=self.base_url or DEFAULT_PROVIDER_BASE_URL[self.provider],
            http_client=DefaultAsyncHttpxClient(follow_redirects=False),
            max_retries=0,
        )

    async def complete(self, *, model: str, stream: bool = False, **kwargs: Any):
        model = self.chat_model or model
        if stream:
            return self._stream(model, kwargs)
        return await self._request("chat.completion", model, kwargs)

    async def embed(self, *, model: str, **kwargs: Any):
        return await self._request("embedding", model, kwargs)

    async def transcribe(self, *, model: str, **kwargs: Any):
        return await self._request("audio.transcription", model, kwargs)

    async def _request(self, kind: str, model: str, kwargs: dict[str, Any]):
        tracker = UsageCallTracker(
            provider=self.provider, requested_model=model, call_type=kind
        )
        try:
            async with self.sdk() as sdk:
                if kind == "embedding":
                    result = await sdk.embeddings.create(model=model, **kwargs)
                elif kind == "audio.transcription":
                    result = await sdk.audio.transcriptions.create(
                        model=model, **kwargs
                    )
                else:
                    result = await sdk.chat.completions.create(model=model, **kwargs)
        except BaseException as exc:
            await tracker.fail(exc)
            raise
        await tracker.succeed(
            resolved_model=getattr(result, "model", None) or model,
            raw_usage=getattr(result, "usage", None),
            provider_request_id=getattr(result, "_request_id", None)
            or getattr(result, "id", None),
        )
        return result

    async def _stream(self, model: str, kwargs: dict[str, Any]) -> AsyncIterator[Any]:
        tracker = UsageCallTracker(
            provider=self.provider, requested_model=model, call_type="chat.completion"
        )
        kwargs["stream_options"] = {
            **(kwargs.get("stream_options") or {}),
            "include_usage": True,
        }
        usage = request_id = None
        resolved = model
        try:
            async with self.sdk() as sdk:
                async with await sdk.chat.completions.create(
                    model=model, stream=True, **kwargs
                ) as stream:
                    async for chunk in stream:
                        usage = chunk.usage or usage
                        request_id = chunk.id or request_id
                        resolved = chunk.model or resolved
                        yield chunk
        except GeneratorExit:
            await tracker.finish(
                status="cancelled", raw_usage=usage, provider_request_id=request_id
            )
            raise
        except BaseException as exc:
            await tracker.fail(exc)
            raise
        await tracker.succeed(
            resolved_model=resolved, raw_usage=usage, provider_request_id=request_id
        )
