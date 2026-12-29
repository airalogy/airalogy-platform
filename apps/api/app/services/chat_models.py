from fastapi import HTTPException
from pydantic import BaseModel, computed_field

from app.config import config
from app.services.aira_context import window_info
from app.libs.ai_scope import active_ai_scope
from app.models.chat import ChatModel, ChatModelType

DEFAULT_CHAT_MODEL_TYPES = (
    ChatModelType.BASIC,
    ChatModelType.PLUS,
    ChatModelType.PRO,
)


class OrganizationModelOption(BaseModel):
    value: str
    model: str
    service: str
    is_default: bool


class ChatCapabilities(BaseModel):
    ai_enabled: bool
    enabled_chat_models: list[ChatModelType]

    @computed_field
    @property
    def context_windows(self) -> dict[str, dict]:
        names = set(self.chat_model_names.values())
        names.update(o.model for o in getattr(self, "organization_models", None) or [])
        return {name: window_info(name) for name in names}

    @computed_field
    @property
    def chat_model_names(self) -> dict[ChatModelType, str]:
        return {kind: ChatModel(model_type=kind).name for kind in self.enabled_chat_models}


class OrganizationChatCapabilities(ChatCapabilities):
    organization_models: list[OrganizationModelOption] | None = None


def enabled_chat_model_types() -> tuple[ChatModelType, ...]:
    if not config.effective_ai_enabled:
        return ()

    scope = active_ai_scope.get()
    if scope and scope.upstream_model:
        return (ChatModelType.BASIC,)
    if scope:
        return tuple(kind for kind in ChatModelType if ChatModel(model_type=kind).routing_name == scope.model)

    enabled_models: tuple[ChatModelType, ...] = ()
    if config.qwen_chat_configured:
        enabled_models = DEFAULT_CHAT_MODEL_TYPES
    if config.gpt_chat_configured:
        enabled_models = (*enabled_models, ChatModelType.GPT)
    return enabled_models


def is_chat_model_enabled(model_type: ChatModelType) -> bool:
    return model_type in enabled_chat_model_types()


def require_ai_enabled() -> None:
    if not enabled_chat_model_types():
        raise HTTPException(status_code=503, detail="AI features are disabled")
