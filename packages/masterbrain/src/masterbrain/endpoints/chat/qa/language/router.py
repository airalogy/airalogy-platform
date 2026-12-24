__all__ = ["chat_qa_language_router"]

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from masterbrain.endpoints.chat.qa.language.logic import generate_stream
from masterbrain.utils.llm import ensure_model_api_key, preflight_text_stream

from .types import ChatInput

chat_qa_language_router = APIRouter()


async def language_stream(chat_input: ChatInput):
    """Shared preflight for embedded calls and the public HTTP endpoint."""
    ensure_model_api_key(chat_input.model.name)
    return await preflight_text_stream(
        generate_stream(chat_input=chat_input),
        model_name=chat_input.model.name,
    )


@chat_qa_language_router.post(
    "/chat/qa/language",
    summary="Chat w/o injected Airalogy Protocols, Records, and Discussions",
)
async def chat_qa_language(chat_input: ChatInput):
    stream = await language_stream(chat_input)
    return StreamingResponse(
        stream,
        media_type="text/plain; charset=utf-8",
    )
