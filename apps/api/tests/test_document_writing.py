import asyncio
import json
import os
from uuid import uuid4

import pytest
from app.routers.document_writing import WritingRequest, outside_selection, restore_proposal, writing_payload, writing_prompt
from fastapi import HTTPException
from pydantic import ValidationError


def request(**kw):
    return WritingRequest(expected_revision=1, instruction="Shorten this", **kw)


def test_selection_is_codepoint_based_and_structured_data_stays_local():
    text = "😀Hello {{var|x}} ![a](data:image/png;base64,AAAA)\n" + chr(96) * 3 + "fig\nid: name\n" + chr(96) * 3
    payload, saved = writing_payload(request(selection=(1, 6)), "Note", text)
    prompt = writing_prompt(payload)
    assert json.loads(prompt.splitlines()[-1])["target"] == "Hello"
    assert "base64" not in prompt and "var|x" not in prompt and "id: name" not in prompt
    with pytest.raises(HTTPException):
        writing_payload(request(selection=(1, 10)), "Note", text)
    with pytest.raises(HTTPException):
        writing_payload(request(selection=(-1, 4)), "Note", text)
    with pytest.raises(ValidationError):
        request(user_id=uuid4())


def test_protected_tokens_round_trip_and_discussion_cannot_write():
    text = "Old {{var|n}} [ref](/projects/test)"
    payload, saved = writing_payload(request(), "Note", text)
    prompt = writing_prompt(payload)
    target = json.loads(prompt.splitlines()[-1])["target"]
    raw = dict(action="replace", message="OK", replacement=target.replace("Old", "New"))
    assert restore_proposal(raw, saved, text).replacement == text.replace("Old", "New")
    for bad in ["", "⟦keep:2⟧ ⟦keep:1⟧", target + " {{var|x}}", target + "<img>", target + " https://example.org"]:
        with pytest.raises(ValueError):
            restore_proposal({**raw, "replacement": bad}, saved, text)
    assert restore_proposal({**raw, "action": "answer"}, saved, text).replacement is None


def test_long_target_can_be_planned_without_forcing_a_selection():
    payload, _ = writing_payload(request(), "Note", "a" * 31000)
    assert len(payload["target"]) == 31000
    selection, _ = writing_payload(request(selection=(0, 50)), "Note", "a" * 31000)
    assert len(writing_prompt(selection)) < 5000


def test_short_edit_can_omit_comment_but_a_discussion_must_answer():
    for extra in ({}, {"message": ""}):
        raw = {"action": "replace", "replacement": "New", **extra}
        assert restore_proposal(raw, [], "Old").replacement == "New"
        with pytest.raises(ValueError):
            restore_proposal({**raw, "action": "answer"}, [], "Old")


def test_report_citations_cannot_be_rewritten_or_invented():
    text = "Shipping [1] and [2]"
    payload, saved = writing_payload(request(), "Status", text)
    prompt = writing_prompt(payload)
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


def test_canvas_math_is_never_sliced_or_changed():
    body = "Compare $x^2$ and $$a + b$$."
    payload, saved = writing_payload(request(), "Math", body)
    assert saved == ["$x^2$", "$$a + b$$"]
    assert "x^2" not in payload["target"]
    with pytest.raises(HTTPException):
        writing_payload(request(selection=(10, 11)), "Math", body)


def test_small_selection_must_not_insert_the_surrounding_document():
    payload, _ = writing_payload(request(selection=(0, 6)), "Draft", "Review the draft.\n\nFurther evidence required.")
    assert outside_selection({"action": "replace", "replacement": "Check\nFurther evidence required."}, payload)
    assert outside_selection({"action": "replace", "replacement": "x" * 200}, payload)
    assert not outside_selection({"action": "replace", "replacement": "Check"}, payload)
    assert not outside_selection({"action": "answer", "message": "Further evidence required."}, payload)


@pytest.mark.parametrize("instruction", [
    "帮我把 资料中独立观察这个删掉", "删除「资料中的孤立观察」这一节", "把资料中的孤立观察移除",
    "Remove the 资料中的孤立观察 section.", "Delete section 资料中的孤立观察",
])
def test_canvas_section_deletion_is_bounded_and_preserves_neighboring_citations(instruction):
    from app.routers.document_writing import section_removal

    before = "## 🙂 Intro\nFirst [1]\n\n"
    section = "## 资料中的孤立观察\nDraft [2]\n\n### Details\nMore [2]\n\n"
    after = "## Other\nKeep [2]\n\n## Sources\n[1] One\n[2] Two"
    data = WritingRequest(instruction=instruction, expected_revision=1)
    proposal = section_removal(data, before + section + after)
    assert proposal.removed == (len(before), len(before + section))
    assert proposal.replacement == before + after
    assert proposal.action == "replace" and proposal.reading is None


def test_canvas_removal_cannot_bypass_protection_or_edit_ambiguous_text():
    from app.routers.document_writing import section_removal

    req = WritingRequest(instruction="Remove the Notes section", expected_revision=1)
    for text in ("{{var|n}}", "[link](/example)", "$a$", "~~~md\nexample\n~~~", "## Notes\nA"):
        proposal = section_removal(req, "## Intro\nHi\n## Notes\n" + text)
        assert proposal.action == "answer"
        assert proposal.replacement is None
    assert section_removal(req, "## Notes\nEverything").action == "answer"
    body = "## Intro\nHi\n## Notes\nA"
    for change in ({"selection": (1, 4)}, {"intent": "answer"}, {"instruction": "Should I delete the Notes section?"},
                   {"instruction": "请不要删除 Notes 这一节"}, {"instruction": "先别把 Notes 删掉"}):
        assert section_removal(req.model_copy(update=change), body) is None
    assert restore_proposal({"action": "replace", "replacement": "Hi", "removed": [0, 2]}, [], "OK").removed is None


def test_canvas_edit_retries_unusable_output_once_and_never_loses_citations():
    from unittest.mock import AsyncMock
    from app.routers.document_writing import short_proposal

    text = "A very wordy note [1]"
    payload, saved = writing_payload(request(), "Test", text)
    valid = {"action": "replace", "replacement": "A note ⟦keep:1⟧"}
    for first in ({"action": "answer", "message": "Summary"}, {"action": "replace", "replacement": payload["target"]},
                  {"action": "replace", "replacement": "Lost citation"}, {"action": "replace", "replacement": ""}):
        reader = AsyncMock()
        reader.ask.side_effect = [first, valid]
        result = asyncio.run(short_proposal(reader, payload, saved, text, edit=True, answer=False))
        assert result.replacement == "A note [1]"
        assert reader.ask.await_count == 2
    reader = AsyncMock()
    reader.ask.return_value = {"action": "answer", "message": "I edited everything"}
    result = asyncio.run(short_proposal(reader, payload, saved, text, edit=True, answer=False))
    assert result.action == "answer" and "unchanged" in result.message
    assert reader.ask.await_count == 2
    reader = AsyncMock()
    reader.ask.return_value = {"action": "replace", "replacement": "Missing marker"}
    with pytest.raises(ValueError):
        asyncio.run(short_proposal(reader, payload, saved, text, edit=True, answer=False))
    assert reader.ask.await_count == 2


@pytest.fixture
def canvas_writing(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, MagicMock
    from app.routers import document_writing as writing
    from app.services.aira_history import Continuation

    source = "## Intro\nStart [1]\n## Middle\nToo verbose [2]\n## End\nFinish"
    actor = SimpleNamespace(id=uuid4())
    db = MagicMock(get=AsyncMock(return_value=actor), rollback=AsyncMock())
    monkeypatch.setattr(writing, "writing_source", AsyncMock(return_value=("Title", source, None, None)))
    monkeypatch.setattr(writing, "enabled_chat_model_types", lambda: ["demo"])
    monkeypatch.setattr(writing, "ChatModel", lambda **_: SimpleNamespace(name="demo"))
    monkeypatch.setattr(writing, "check_model_usage", AsyncMock())
    monkeypatch.setattr(Continuation, "load", AsyncMock(return_value={"turns": [], "summary": "", "spans": [[0, 3]]}))
    monkeypatch.setattr(Continuation, "save", AsyncMock(return_value=None))

    return writing, source, actor, db


def test_canvas_shortcut_with_continuation_always_revises_current_full_target(monkeypatch, canvas_writing):
    from unittest.mock import AsyncMock

    writing, source, actor, db = canvas_writing

    async def revise(prompt, *_a, **_kw):
        target = json.loads(prompt.splitlines()[-1])["target"]
        assert "Middle" in target and "Finish" in target
        return {"action": "replace", "replacement": target.replace("Too verbose", "Brief")}

    model = AsyncMock(side_effect=revise)
    monkeypatch.setattr(writing, "aira_structured_proposal", model)
    for instruction, intent in [("Make it clearer", "edit"), ("精简表述，保留关键细节。", "auto")]:
        req = WritingRequest(instruction=instruction, expected_revision=1, intent=intent, continuation=uuid4())
        result = asyncio.run(writing.propose(uuid4(), req, actor, db, private=True))
        assert result.replacement == source.replace("Too verbose", "Brief")
        assert result.reading.full and not result.reading.reused
    assert model.await_count == 2


@pytest.mark.parametrize("instruction", [
    "请只把「Middle」这一节改成两条待办，保留负责人和时间，其余章节不要改。",
    "改写「Middle」这一节，拆成两条待办。请保留负责人和时间，其余内容保持原样。",
    "Rewrite just the “Middle” section as two tasks, do not change the rest.",
])
def test_named_rewrite_preserves_neighboring_bytes_and_uses_only_the_named_body(
    monkeypatch, canvas_writing, instruction,
):
    from unittest.mock import AsyncMock

    writing, source, actor, db = canvas_writing

    async def revise(prompt, *_a, **_kw):
        payload = json.loads(prompt.splitlines()[-1])
        assert payload["selection"] and payload["target"] == "Too verbose ⟦keep:1⟧"
        return {"action": "replace", "replacement": "- First\n- Second ⟦keep:1⟧"}

    model = AsyncMock(side_effect=revise)
    monkeypatch.setattr(writing, "aira_structured_proposal", model)
    req = WritingRequest(instruction=instruction, expected_revision=1, continuation=uuid4())
    result = asyncio.run(writing.propose(uuid4(), req, actor, db, private=True))
    assert result.action == "replace" and result.replacement == source.replace("Too verbose", "- First\n- Second")
    a, b = result.revised_section
    assert source[a:b] == "Too verbose [2]"
    assert model.await_count == 1


def test_named_rewrite_never_expands_missing_or_duplicate_heading(monkeypatch, canvas_writing):
    from unittest.mock import AsyncMock
    from app.services.document_edits import rewrite_request, rewrite_target

    writing, source, actor, db = canvas_writing
    req = WritingRequest(instruction="把「Missing」这一节改成两条待办。", expected_revision=1)
    model = AsyncMock()
    monkeypatch.setattr(writing, "aira_structured_proposal", model)
    result = asyncio.run(writing.propose(uuid4(), req, actor, db, private=True))
    assert result.action == "answer" and result.replacement is None
    model.assert_not_awaited()
    assert rewrite_target("改写 Middle 这一节", source + "\n## Middle\nMore") == (0, 0)
    body = "🙂\r\n\r\n后续核查\r\n---\r\n\r\n林澄负责\r\n\r\n## 来源\r\n"
    a, b = rewrite_target("请只把「后续核查」这一节改成一条待办", body)
    assert body[a:b] == "林澄负责"
    for instruction in ("请不要改写这一节", "怎么把这节改成待办？", "精简一下好吗？",
                        "Should I rewrite the plan?", "Don't rewrite the section", "修改建议是什么"):
        assert not rewrite_request(instruction)


def test_continuation_edit_intent_survives_the_read_planner(monkeypatch, canvas_writing):
    from unittest.mock import AsyncMock
    from app.services.aira_history import Continuation
    from app.services.document_reading import DocumentTools

    writing, source, actor, db = canvas_writing
    source_masked = writing_payload(request(), "Title", source)[0]["target"]
    spans = [(s.start, s.end) for s in DocumentTools(source_masked).sections]
    monkeypatch.setattr(Continuation, "load", AsyncMock(return_value={"turns": [], "summary": "", "spans": spans}))
    model = AsyncMock(side_effect=[
        {"intent": "edit"}, {"action": "answer", "message": "Will do"},
        {"action": "replace", "replacement": "## Intro\nStart ⟦keep:1⟧\n## Middle\nBrief ⟦keep:2⟧\n## End\nFinish"},
    ])
    monkeypatch.setattr(writing, "aira_structured_proposal", model)
    req = WritingRequest(instruction="Make that change now", expected_revision=1, continuation=uuid4())
    result = asyncio.run(writing.propose(uuid4(), req, actor, db, private=True))
    assert result.replacement == source.replace("Too verbose", "Brief")
    assert model.await_count == 3
