"""Private attendance details shared by project and organization scheduling."""
from datetime import datetime
from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Booking(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    mode: Literal["onsite", "link", "feishu"]
    ends_at: datetime
    room_id: UUID | None = Field(default=None, exclude_if=lambda v: v is None)
    location: str = Field(default="", max_length=300)
    join_url: str = Field(default="", max_length=2048)

    @model_validator(mode="after")
    def valid(self):
        if self.ends_at.tzinfo is None:
            raise ValueError("End time must include its timezone")
        if self.mode == "link":
            url = urlsplit(self.join_url)
            if (url.scheme != "https" or not url.hostname or url.username is not None
                    or url.password is not None or "\\" in self.join_url
                    or any(c.isspace() or ord(c) < 32 for c in self.join_url)):
                raise ValueError("Use an HTTPS participant link")
        else:
            self.join_url = ""
        return self

    def validate_start(self, start):
        if not start or start.tzinfo is None or self.ends_at <= start:
            raise ValueError("End must follow the scheduled start")
