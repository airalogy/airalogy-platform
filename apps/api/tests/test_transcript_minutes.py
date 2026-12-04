import asyncio
import json
from uuid import uuid4

import pytest

from app.services import transcript_minutes
from app.services.meeting_transcript import identified_cues


def test_chunked_draft_only_links_supported_decisions_and_actions(monkeypatch):
    meeting = uuid4()
    cues = identified_cues(meeting, [
        {"speaker": "Host", "text": "Friday is a review date. " + "x" * 15520},
        {"speaker": "Guest", "text": "I will circulate the list."},
    ])
    first = {"segment": 1, "quote": "Friday is a review date."}
    second = {"segment": 2, "quote": "I will circulate the list."}
    seen = []

    async def model(prompt, model_name, **kwargs):
        data = json.loads(prompt.split("\n", 1)[1])
        if prompt.startswith("Verify"):
            assert [row["claim"] for row in data] == [
                "Review on Friday.", "Deliver by Friday.", "Circulate the list."
            ]
            assert data[1]["context"].startswith("Friday is a review date.")
            return {"supported": [1, 3, 100]}
        seen.extend((row["segment"], row["text"]) for row in data["statements"])
        sections = [{"kind": "decisions", "heading": "Decisions", "points": [
            {"text": "Review on Friday.", "source": first},
            {"text": "Deliver by Friday.", "source": first},
        ]}]
        if data["previous"]:
            sections += [
                {"kind": "discussion", "heading": "Discussion", "points": [
                    {"text": "Prior discussion.", "source": first},
                ]},
                {"kind": "decisions", "heading": "Further decisions", "points": [
                    {"text": "Changed claim about last batch.", "source": first},
                    {"text": "No supporting quote.", "source": {"segment": 2, "quote": "Deadline today"}},
                    {"text": "Missing segment.", "source": {"segment": 12, "quote": "circulate"}},
                    {"text": "Malformed reference.", "source": {"segment": "unknown"}},
                    {"text": "Forged [link](#meeting-cue-forged)"},
                ]},
                {"kind": "actions", "heading": "Actions", "points": [
                    {"text": "Circulate the list.", "source": second},
                    {"text": "Check again."},
                ]},
            ]
        return {"title": "Plan", "sections": sections}

    monkeypatch.setattr(transcript_minutes, "aira_structured_proposal", model)
    result = asyncio.run(transcript_minutes.draft_transcript_minutes(cues, "test", None, "View source"))
    assert [n for n, _ in seen] == [1, 1, 2]
    assert "".join(text for n, text in seen if n == 1) == cues[0]["text"]
    assert result.actions == ["Circulate the list.", "Check again."]
    assert result.body.count("[View source]") == 2
    assert "Deliver by Friday. [View source]" not in result.body
    for text, cue in zip(("Review on Friday.", "Circulate the list."), cues, strict=True):
        assert f"{text} [View source](#meeting-cue-{cue['segment_id']})" in result.body
    assert "I will circulate the list." not in result.body
    assert "[link](#meeting-cue-forged)" not in result.body


def test_draft_without_material_is_empty(monkeypatch):
    async def model(*args, **kwargs):
        return {"title": "Greeting", "sections": []}

    monkeypatch.setattr(transcript_minutes, "aira_structured_proposal", model)
    assert asyncio.run(transcript_minutes.draft_transcript_minutes(
        identified_cues(uuid4(), [{"text": "Hello"}]), "test", None, "View source"
    )) is None


@pytest.mark.parametrize("unavailable", [False, True])
def test_unverified_evidence_does_not_block_editing(unavailable, monkeypatch):
    async def model(prompt, *args, **kwargs):
        if prompt.startswith("Verify"):
            if unavailable:
                raise TimeoutError
            return {"supported": ["1"]}
        return {"title": "Planning", "sections": [{
            "kind": "actions", "heading": "Next action", "points": [{
                "text": "Arrange review.", "source": {"segment": 1, "quote": "Arrange review."},
            }],
        }]}

    monkeypatch.setattr(transcript_minutes, "aira_structured_proposal", model)
    draft = asyncio.run(transcript_minutes.draft_transcript_minutes(
        identified_cues(uuid4(), [{"text": "Arrange review."}]), "test", None, "View source",
    ))
    assert draft.body == "## Next action\n\n- Arrange review."
    assert draft.actions == ["Arrange review."]
