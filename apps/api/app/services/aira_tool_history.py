"""Private tool threads share chat storage, never the model's QA context."""
import hashlib
import json
from uuid import UUID

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel
from sqlalchemy import select

from app.models.chat import Chat, TOOL_CHAT


class ToolThread(BaseModel):
    id: UUID
    project: UUID | None = None
    parent: str | None = None

    def context(self):
        if self.parent and len(self.parent) > 100:
            raise HTTPException(422, "Invalid parent")
        return {"project": str(self.project or ""), "parent": self.parent or ""}

    def check_project(self, project):
        if self.project and self.project != project:
            raise HTTPException(403, "Project unavailable")


def evidence_digest(rows):
    # Include excerpts, scope and attribution in the comparison, never store excerpts.
    return hashlib.sha256(json.dumps(jsonable_encoder(rows), sort_keys=True).encode()).hexdigest()


async def append_turn(db, user, thread, turn):
    chat = await db.scalar(select(Chat).filter_by(id=thread.id).with_for_update())
    if chat is None:
        chat = Chat(id=thread.id, user_id=user.id, type=TOOL_CHAT, context=thread.context(),
                    model={}, model_type=1, user_message_count=0, messages=[])
        db.add(chat)
    if chat.type != TOOL_CHAT or chat.user_id != user.id or chat.context != thread.context():
        raise HTTPException(404, "Conversation unavailable")
    if chat.messages:
        last = chat.messages[-1]["kind"]
        if last == "draft" and turn["kind"] in ("draft", "research-task-draft"):
            chat.messages.pop()
        if turn.get("replace_last") and last == turn["kind"] == "activity-heatmap":
            chat.messages.pop()
    chat.messages.append(jsonable_encoder(turn))
    await db.commit()
