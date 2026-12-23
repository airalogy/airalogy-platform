import asyncio
import json
import os
from uuid import uuid4

import pytest
from app.routers.document_writing import WritingRequest, restore_proposal, writing_prompt
from fastapi import HTTPException
from pydantic import ValidationError


def request(**kw):
    return WritingRequest(expected_revision=1, instruction="Shorten this", **kw)


def test_selection_is_codepoint_based_and_structured_data_stays_local():
    text = "😀Hello {{var|x}} ![a](data:image/png;base64,AAAA)\n" + chr(96) * 3 + "fig\nid: name\n" + chr(96) * 3
    prompt, saved = writing_prompt(request(selection=(1, 6)), "Note", text)
    assert json.loads(prompt.splitlines()[-1])["target"] == "Hello"
    assert "base64" not in prompt and "var|x" not in prompt and "id: name" not in prompt
    with pytest.raises(HTTPException):
        writing_prompt(request(selection=(1, 10)), "Note", text)
    with pytest.raises(HTTPException):
        writing_prompt(request(selection=(-1, 4)), "Note", text)
    with pytest.raises(ValidationError):
        request(user_id=uuid4())


def test_protected_tokens_round_trip_and_discussion_cannot_write():
    text = "Old {{var|n}} [ref](/projects/test)"
    prompt, saved = writing_prompt(request(), "Note", text)
    target = json.loads(prompt.splitlines()[-1])["target"]
    raw = dict(action="replace", message="OK", replacement=target.replace("Old", "New"))
    assert restore_proposal(raw, saved, text).replacement == text.replace("Old", "New")
    for bad in ["", "⟦keep:2⟧ ⟦keep:1⟧", target + " {{var|x}}", target + "<img>", target + " https://example.org"]:
        with pytest.raises(ValueError):
            restore_proposal({**raw, "replacement": bad}, saved, text)
    assert restore_proposal({**raw, "action": "answer"}, saved, text).replacement is None


def test_oversized_context_requires_selection():
    with pytest.raises(HTTPException) as exc:
        writing_prompt(request(), "Note", "a" * 31000)
    assert exc.value.status_code == 413
    assert len(writing_prompt(request(selection=(0, 50)), "Note", "a" * 31000)[0]) < 5000


def test_short_edit_can_omit_comment_but_a_discussion_must_answer():
    for extra in ({}, {"message": ""}):
        raw = {"action": "replace", "replacement": "New", **extra}
        assert restore_proposal(raw, [], "Old").replacement == "New"
        with pytest.raises(ValueError):
            restore_proposal({**raw, "action": "answer"}, [], "Old")


def test_report_citations_cannot_be_rewritten_or_invented():
    text = "Shipping [1] and [2]"
    prompt, saved = writing_prompt(request(), "Status", text)
    assert saved == ["[1]", "[2]"]
    target = json.loads(prompt.splitlines()[-1])["target"]
    raw = dict(action="replace", replacement=target.replace("Shipping", "Shipped"))
    assert restore_proposal(raw, saved, text).replacement == "Shipped [1] and [2]"
    with pytest.raises(ValueError):
        restore_proposal({**raw, "replacement": target + " [3]"}, saved, text)


def test_period_reports_do_not_fetch_out_of_range_follow_up(monkeypatch):
    from unittest.mock import AsyncMock

    from app.routers import activity_review

    evidence = AsyncMock(return_value=[{}])
    monkeypatch.setattr(activity_review.activity, "evidence", evidence)
    data = activity_review.Question(
        lab_id=uuid4(), project_id=None, members=None, time_zone="UTC",
        date_from="2024-01-01", date_to="2024-01-07", question="后续计划",
        period_only=True,
    )
    _, later = asyncio.run(activity_review.report_sources(None, None, data, None))
    assert later == []
    evidence.assert_awaited_once()


@pytest.mark.skipif(not os.getenv("RESOURCE_TEST_DATABASE_URL"), reason="isolated PostgreSQL required")
def test_only_author_can_request_and_stale_responses_are_rejected(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from app.routers import document_writing as writing
    from app.routers import research_documents as docs
    from tests.test_record_analysis_postgres import database, seed_analysis

    generated = AsyncMock(return_value=dict(action="replace", replacement="Edited"))
    monkeypatch.setattr(writing, "enabled_chat_model_types", lambda: ["test"])
    monkeypatch.setattr(writing, "ChatModel", lambda **_: SimpleNamespace(name="demo"))
    monkeypatch.setattr(writing, "check_model_usage", AsyncMock())
    monkeypatch.setattr(writing, "aira_structured_proposal", generated)

    async def exercise():
        async with database() as sessions:
            scope = await seed_analysis(sessions)
            key = uuid4()
            async with sessions() as db:
                await docs.create_document(
                    docs.DocumentCreate(id=key, scope_type="personal", title="Note", body="Initial"),
                    scope.recorder, db,
                )
            async with sessions() as db:
                with pytest.raises(HTTPException) as denied:
                    await writing.propose(key, request(), scope.outsider, db)
                assert denied.value.status_code == 404
                generated.assert_not_awaited()
            async with sessions() as db:
                result = await writing.propose(key, request(), scope.recorder, db)
                assert result.replacement == "Edited"
                assert (await docs.get_document(key, scope.recorder, db))["body"] == "Initial"

            async def edit_in_another_window(*args, **kwargs):
                async with sessions() as db:
                    await docs.update_document(
                        key, docs.DocumentUpdate(title="Note", body="Mine", expected_revision=1),
                        scope.recorder, db,
                    )
                return dict(action="replace", replacement="Outdated")

            generated.side_effect = edit_in_another_window
            async with sessions() as db:
                with pytest.raises(HTTPException) as conflict:
                    await writing.propose(key, request(), scope.recorder, db)
                assert conflict.value.status_code == 409
            async with sessions() as db:
                assert (await docs.get_document(key, scope.recorder, db))["body"] == "Mine"

    asyncio.run(exercise())
