"""
In this module every different-purposed prompt is stored in a separate file. Then all the prompts are loaded in the __init__.py file of the module.
"""

from typing import Literal, get_args

from aira_engine.prompts.system_message_aira_engine import SYSTEM_MESSAGE_AIRA

__all__ = [
    "SYSTEM_MESSAGE_AIRA",
    "AvailableSystemMessageNames",
    "DEFAULT_SYSTEM_MESSAGE_NAME",
    "AVAILABLE_SYSTEM_MESSAGES",
]


AvailableSystemMessageNames = Literal["aira"]
DEFAULT_SYSTEM_MESSAGE_NAME = "aira"

AVAILABLE_SYSTEM_MESSAGES = {
    "aira": SYSTEM_MESSAGE_AIRA,
}

assert set(AVAILABLE_SYSTEM_MESSAGES.keys()) == set(
    get_args(AvailableSystemMessageNames)
)
