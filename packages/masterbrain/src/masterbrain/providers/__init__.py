"""Concrete model provider adapters and provider selection helpers."""

from .openai import ModelClient
from .registry import (
    AvailableModel,
    AvailableOpenAIModel,
    AvailableQwenModel,
    DEFAULT_PROVIDER_BASE_URL,
    ProviderName,
    detect_model_provider,
)

__all__ = [
    "ModelClient",
    "AvailableModel",
    "AvailableOpenAIModel",
    "AvailableQwenModel",
    "DEFAULT_PROVIDER_BASE_URL",
    "ProviderName",
    "detect_model_provider",
]
