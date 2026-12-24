"""Translate the public chat history once; never execute tool calls from history."""

import asyncio
from contextlib import aclosing, suppress
from datetime import datetime
from pathlib import Path
from string import Template

from masterbrain.agents import stream_chat
from masterbrain.endpoints.chat.qa.language.types import ChatInput
from masterbrain.utils.llm import llm_http_exception
from pydantic_ai.exceptions import AgentRunError
from pydantic_ai.messages import (
    ImageUrl,
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)

PROMPT_TEMPLATE = Template(
    Path(__file__).with_name("prompt.md").read_text(encoding="utf-8")
)


def _history(chat_input: ChatInput) -> list[ModelMessage]:
    history: list[ModelMessage] = []
    calls = {}
    for msg in chat_input.messages:
        content = msg.get("content") or ""
        if msg["role"] == "user":
            if isinstance(content, list):
                parts = []
                for part in content:
                    if part["type"] == "text":
                        parts.append(part["text"])
                    elif part["type"] == "image_url":
                        parts.append(
                            ImageUrl(url=part["image_url"]["url"], force_download=False)
                        )
                    else:
                        raise ValueError("Unsupported input for language chat")
                content = parts
            history.append(ModelRequest(parts=[UserPromptPart(content)]))
        elif msg["role"] == "assistant":
            if isinstance(content, list):
                content = "".join(part.get("text", "") for part in content)
            parts = [TextPart(content)] if content else []
            for call in msg.get("tool_calls") or []:
                function = call["function"]
                calls[call["id"]] = function["name"]
                parts.append(
                    ToolCallPart(function["name"], function["arguments"], call["id"])
                )
            if parts:
                history.append(ModelResponse(parts=parts))
        else:
            identity = msg["tool_call_id"]
            name = calls.pop(identity, None)
            if not name:
                raise ValueError("Unmatched tool response in chat history")
            history.append(
                ModelRequest(parts=[ToolReturnPart(name, content, identity)])
            )
    return history


async def generate_stream(chat_input: ChatInput, debug: bool = False):
    instructions = PROMPT_TEMPLATE.substitute(
        current_time=datetime.now().strftime("%Y-%m-%d %H:%M:%S %a")
    )
    history = _history(chat_input)
    # Preflight and Starlette response iteration may run in different tasks.
    # Keep the agent event context and its exit in one task with bounded buffering.
    queue: asyncio.Queue[str | BaseException | None] = asyncio.Queue(maxsize=4)
    closing = False

    async def produce():
        try:
            async with aclosing(
                stream_chat(
                    chat_input.model.name,
                    instructions,
                    history,
                    thinking=chat_input.model.enable_thinking,
                    search=chat_input.model.enable_search,
                )
            ) as stream:
                async for text in stream:
                    await queue.put(text)
        except asyncio.CancelledError as exc:
            # A cancelled upstream must also wake the waiting HTTP consumer.
            # Consumer-initiated shutdown must never wait on a full queue.
            if not closing:
                await queue.put(exc)
            raise
        except AgentRunError as exc:
            await queue.put(llm_http_exception(exc, chat_input.model.name))
        except Exception as exc:
            await queue.put(exc)
        else:
            await queue.put(None)

    task = asyncio.create_task(produce())
    try:
        while (item := await queue.get()) is not None:
            if isinstance(item, BaseException):
                raise item
            yield item
    finally:
        closing = True
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
