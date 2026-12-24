"""Bounded model execution. The host owns authorization, data and mutations."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import asynccontextmanager
from typing import Any

from pydantic_ai import Agent, PromptedOutput, ToolOutput, UsageLimits
from pydantic_ai.exceptions import AgentRunError
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    PartDeltaEvent,
    PartStartEvent,
    SystemPromptPart,
    TextPart,
    TextPartDelta,
    ThinkingPart,
    ThinkingPartDelta,
)
from pydantic_ai.models.deepseek import DeepSeekChatModel
from pydantic_ai.models.openai import OpenAIChatModel, OpenAIChatModelSettings
from pydantic_ai.models.wrapper import WrapperModel
from pydantic_ai.providers.alibaba import AlibabaProvider
from pydantic_ai.providers.deepseek import DeepSeekProvider
from pydantic_ai.providers.openai import OpenAIProvider

from masterbrain.configs import select_client
from masterbrain.core.usage import UsageCallTracker
from masterbrain.utils.llm import qwen_chat_extra_body


async def _record(tracker: UsageCallTracker, response: ModelResponse) -> None:
    usage = response.usage
    tokens = {}
    if usage.input_tokens or usage.output_tokens or usage.details:
        tokens = {
            "input_tokens": usage.input_tokens,
            "output_tokens": usage.output_tokens,
            "total_tokens": usage.total_tokens,
            "cached_input_tokens": usage.cache_read_tokens,
            "cache_creation_input_tokens": usage.cache_write_tokens,
            "reasoning_tokens": usage.output_reasoning_tokens,
            "audio_input_tokens": usage.input_audio_tokens,
            "audio_output_tokens": usage.output_audio_tokens,
        }
    await tracker.finish(
        status="cancelled" if response.state == "interrupted" else "succeeded",
        resolved_model=response.model_name or tracker.requested_model,
        provider_request_id=response.provider_response_id,
        raw_usage=tokens,
    )


class _MeteredModel(WrapperModel):
    """Measure each model round, including validation retries and tool follow-ups."""

    def __init__(self, model: OpenAIChatModel, provider: str):
        super().__init__(model)
        self._provider = provider

    def _tracker(self):
        return UsageCallTracker(
            provider=self._provider,
            requested_model=self.model_name,
            call_type="chat.completion",
        )

    async def request(self, messages, model_settings, model_request_parameters):
        tracker = self._tracker()
        try:
            response = await self.wrapped.request(
                messages, model_settings, model_request_parameters
            )
        except BaseException as exc:
            await tracker.fail(exc)
            raise
        await _record(tracker, response)
        return response

    @asynccontextmanager
    async def request_stream(
        self, messages, model_settings, model_request_parameters, run_context=None
    ):
        tracker = self._tracker()
        try:
            async with self.wrapped.request_stream(
                messages, model_settings, model_request_parameters, run_context
            ) as stream:
                yield stream
                response = stream.get()
        except BaseException as exc:
            await tracker.fail(exc)
            raise
        await _record(tracker, response)


@asynccontextmanager
async def _model(name: str, *, thinking: bool = False, search: bool = False):
    service = select_client(name)
    deployment = service.chat_model or name
    settings = OpenAIChatModelSettings()
    async with service.sdk() as client:
        if service.provider == "qwen":
            settings["extra_body"] = qwen_chat_extra_body(
                name, enable_thinking=thinking, enable_search=search
            )
            model = OpenAIChatModel(
                deployment, provider=AlibabaProvider(openai_client=client)
            )
        elif deployment.lower().split("/")[-1].startswith("deepseek-"):
            model = DeepSeekChatModel(
                deployment, provider=DeepSeekProvider(openai_client=client)
            )
        else:
            model = OpenAIChatModel(
                deployment, provider=OpenAIProvider(openai_client=client)
            )
        yield _MeteredModel(model, service.provider), settings


class AgentOutputError(ValueError):
    """No validated agent output. Do not forward provider payloads to the host."""


async def structured_output[T](
    name: str,
    instructions: str,
    prompt: str,
    schema: type[T],
    *,
    read_tool: Callable[..., Any] | None = None,
    read_instructions: str = "Call the supplied read tool once to retrieve evidence.",
    max_tokens: int | None = None,
) -> T:
    """Validate JSON locally, including on deployments without strict JSON schema."""
    async with _model(name) as (model, settings):
        if max_tokens is not None:
            settings["max_tokens"] = max_tokens
        try:
            if read_tool is not None:
                # The read is a terminal output of planning. A second tool call
                # cannot be triggered by evidence or by a malformed final answer.
                planner = Agent(
                    model,
                    instructions=read_instructions,
                    output_type=ToolOutput(
                        read_tool, name=read_tool.__name__, sequential=True
                    ),
                    model_settings=settings,
                    retries=1,
                )
                evidence = await planner.run(
                    prompt,
                    usage_limits=UsageLimits(request_limit=2, tool_calls_limit=1),
                )
                prompt = json.dumps(
                    {"question": prompt, "authorized_evidence": evidence.output},
                    default=str,
                    ensure_ascii=False,
                )
            writer = Agent(
                model,
                instructions=instructions,
                output_type=PromptedOutput(schema),
                model_settings=settings,
                retries=1,
            )
            result = await writer.run(
                prompt, usage_limits=UsageLimits(request_limit=2, tool_calls_limit=0)
            )
        except AgentRunError as exc:
            raise AgentOutputError("Unable to produce a validated response") from exc
        return result.output


async def stream_chat(
    name: str,
    instructions: str,
    history: Sequence[ModelMessage],
    *,
    thinking: bool = False,
    search: bool = False,
) -> AsyncIterator[str]:
    """Stream a single language response through its final usage chunk."""
    async with _model(name, thinking=thinking, search=search) as (model, settings):
        agent = Agent(model, model_settings=settings, retries=0)
        messages = [ModelRequest(parts=[SystemPromptPart(instructions)]), *history]
        reasoning = False
        async with agent.run_stream_events(
            message_history=messages,
            usage_limits=UsageLimits(request_limit=1, tool_calls_limit=0),
        ) as events:
            async for event in events:
                if isinstance(event, PartStartEvent) and isinstance(
                    event.part, (TextPart, ThinkingPart)
                ):
                    is_thinking = isinstance(event.part, ThinkingPart)
                    text = event.part.content
                elif isinstance(event, PartDeltaEvent) and isinstance(
                    event.delta, (TextPartDelta, ThinkingPartDelta)
                ):
                    is_thinking = isinstance(event.delta, ThinkingPartDelta)
                    text = event.delta.content_delta
                else:
                    continue
                if not text or (is_thinking and not thinking):
                    continue
                if reasoning != is_thinking:
                    yield "<think>\n" if is_thinking else "\n</think>\n"
                    reasoning = is_thinking
                yield text
        if reasoning:
            yield "\n</think>"
