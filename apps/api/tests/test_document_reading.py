"""Tests for scope selection, evidence validation, and actual streamed coverage."""

import asyncio
import json
from unittest.mock import AsyncMock

import pytest
from app.services.aira_progress import turn_events
from app.services.document_reading import BATCH_SIZE, DocumentTools, Reading
from aira_engine.document_reading import edit_batch, reduce_notes, requests_full_read

LONG = "# First\n" + "a" * 18000 + "\n## Middle\nOnly here: MX29.\n# End\n" + "z" * 17000


def test_outline_and_scoped_tools_handle_structure_and_non_bmp():
    fence = chr(96) * 3
    body = f"😀Intro\n# A\n{fence}md\n## ignore\n{fence}\n## Child\n1\n\nB\n===\ntail"
    tools = DocumentTools(body)
    assert [s.title for s in tools.sections] == ["", "A", "Child", "B"]
    assert tools.sections[-1].line == 9
    assert tools.read_section(2) == (body.index("# A"), body.index("B\n"))
    assert tools.read_section(3) == (body.index("## Child"), body.index("B\n"))
    assert tools.read_range(0, 1) == tools.read_document()
    with pytest.raises(ValueError):
        tools.read_range(-1, 3)
    with pytest.raises(ValueError):
        tools.read_section(0)
    assert tools.search_document(".*") == []
    assert tools.search_document("child") == [tools.read_document()]


def test_full_override_processes_each_character_and_validates_citations():
    async def exercise():
        seen = []
        progress = []

        async def ask(prompt, _):
            batch = json.loads(prompt.splitlines()[-1])["batch"]
            assert 0 < len(batch["text"]) <= BATCH_SIZE
            seen.append(batch["text"])
            notes = [{"section": 2, "text": "MX29"}] if "MX29" in seen[-1] else []
            return {"notes": notes}

        reader = Reading(LONG, {"instruction": "请通读全文"}, ask, progress.append)
        spans, _ = await reader.choose()
        result = await reader.context(spans)
        assert "".join(seen) == LONG
        assert result["full"] and result["batch_notes"] == [{"section": 2, "text": "MX29"}]
        assert result["sections"] == [{"id": 2, "title": "Middle"}]
        receipt = reader.finish(spans, [2, 2], "MX29")
        assert receipt.full and receipt.completed == receipt.total == 3
        assert receipt.citations == [2]
        assert progress[0].stage == "outline" and progress[0].completed == 0
        assert [e.batch for e in progress if e.stage == "read"] == [1, 2, 3]
        assert progress[-1].stage == "checking"
        with pytest.raises(ValueError, match="citation"):
            reader.finish(spans, [3], "not in evidence")

    asyncio.run(exercise())


@pytest.mark.parametrize("operation", [
    {"tool": "read_section", "section": 2},
    {"tool": "read_range", "start": 18008, "end": 18033},
    {"tool": "search_document", "query": "MX29"},
])
def test_agent_can_read_just_the_middle(operation):
    async def exercise():
        ask = AsyncMock(return_value={"operations": [operation]})
        reader = Reading(LONG, {"instruction": "Find the code"}, ask, lambda _: None)
        spans, edit = await reader.choose()
        assert not edit
        assert "get_document_outline" in ask.await_args.args[0]
        assert "MX29" not in ask.await_args.args[0]
        context = await reader.context(spans)
        assert not context["full"] and "MX29" in context["passages"][0]["text"]
        assert not reader.seen
        assert not reader.finish(spans, [2], "MX29").full
        for claim in ("我已通读全文", "通读全文后", "I've read the entire document"):
            with pytest.raises(ValueError, match="claim"):
                reader.finish(spans, [], claim)
        with pytest.raises(ValueError, match="citation"):
            reader.finish(spans, [99], "oops")

    asyncio.run(exercise())


def test_invalid_operation_or_search_miss_widens_scope():
    async def exercise():
        for op in ({"tool": "search_document", "query": "missing"}, {"tool": "read_section", "section": 30},
                   {"tool": "read_range", "start": 0, "end": 999999}, {"tool": "follow_url"}):
            ask = AsyncMock(return_value={"operations": [op]})
            reader = Reading(LONG, {"instruction": "查找编号"}, ask, lambda _: None)
            assert (await reader.choose())[0] == [(0, len(LONG))]
        assert requests_full_read("Review the whole report")
        assert requests_full_read("帮我检查全文有没有前后矛盾")
        assert requests_full_read("请重新阅读这份文档。")
        assert not requests_full_read("请重读第三节")
        assert not requests_full_read("Reread the section on costs and give the full amount")

    asyncio.run(exercise())


def test_failure_during_second_batch_never_streams_a_result_or_counts_failed_batch():
    async def exercise():
        ask = AsyncMock(side_effect=[{"notes": []}, ValueError("private")])

        async def run(report):
            reader = Reading(LONG, {"instruction": "Read this"}, ask, report)
            spans, _ = await reader.choose(full=True)
            return await reader.context(spans)

        events = [event async for event in turn_events(run)]
        stream = "".join(events)
        assert "data-reading" in stream and "data-failure" in stream
        assert "private" not in stream and "data-conversation" not in stream
        assert stream.count('"stage": "read"') == 1
        assert "MX29" not in stream

    asyncio.run(exercise())


def test_scoped_revision_preserves_markers_and_never_patches_outside_target():
    async def exercise():
        ask = AsyncMock(side_effect=[
            {"intent": "edit", "operations": [{"tool": "read_section", "section": 2}]},
            {"patches": [{"before": "MX29", "after": "MX30"}]},
        ])
        body = LONG + "\n⟦keep:1⟧"
        reader = Reading(body, {"instruction": "change code"}, ask, lambda _: None, protected=True)
        spans, edit = await reader.choose(writing=True)
        assert edit
        assert await reader.revise(spans, (0, len(body))) == body.replace("MX29", "MX30")
        assert not reader.finish(spans, [], "Changed").full
        for target, patches in [
            ("hello hello", [{"before": "hello", "after": ""}]),
            ("hello", [{"before": "hel", "after": ""}, {"before": "ell", "after": "old"}]),
        ]:
            with pytest.raises(ValueError):
                await edit_batch(AsyncMock(return_value={"patches": patches}), {}, target, {})

    asyncio.run(exercise())


def test_full_context_never_expands_the_edit_target():
    async def exercise():
        start, end = 100, 17100
        pieces = []

        async def ask(prompt, _):
            data = json.loads(prompt.splitlines()[-1])
            if "get_document_outline" in data:
                return {"intent": "edit", "operations": [{"tool": "read_section", "section": 1}]}
            if "batch" in data:
                return {"notes": [{"section": 2, "text": "MX29"}] if "MX29" in data["batch"]["text"] else []}
            assert data["context"]["batch_notes"][0]["text"] == "MX29"
            pieces.append(data["target"])
            return {"patches": []}

        reader = Reading(LONG, {"instruction": "edit"}, ask, lambda _: None)
        spans, edit = await reader.choose(writing=True, selection=(start, end), full=True)
        assert edit and spans == [(0, len(LONG))]
        assert await reader.revise(spans, (start, end)) == LONG[start:end] == "".join(pieces)
        assert reader.finish(spans, [], "").full

    asyncio.run(exercise())


def test_evidence_reduction_includes_late_batches_and_rechecks_ids():
    async def exercise():
        notes = [{"section": i, "text": "n" * 1000} for i in range(1, 42)]
        seen = []

        async def summarize(prompt, _):
            group = json.loads(prompt.splitlines()[-1])["batch"]["notes"]
            seen.extend(n["section"] for n in group)
            return {"notes": [{"section": group[-1]["section"], "text": "fact"}]}

        result = await reduce_notes(summarize, {"instruction": "summarize"}, notes)
        assert result[-1]["section"] == 41 and seen == list(range(1, 42))
        with pytest.raises(ValueError, match="evidence"):
            await reduce_notes(AsyncMock(return_value={"notes": [{"section": 41, "text": "oops"}]}), {}, notes)

    asyncio.run(exercise())


def test_one_patch_repair_is_still_validated():
    ask = AsyncMock(side_effect=[
        {"patches": [{"before": "xx", "after": "invalid"}]},
        {"patches": [{"before": "abc", "after": "xyz"}]},
    ])
    assert asyncio.run(edit_batch(ask, {}, "abc", {})) == "xyz"
    assert ask.await_count == 2


def test_selection_offsets_and_masked_source_line_location():
    async def exercise():
        reader = Reading("😀" * 2000 + "note" + "b" * 20000, {"instruction": "polish"}, AsyncMock(), lambda _: None)
        spans, _ = await reader.choose(selection=(2000, 2004))
        passage = (await reader.context(spans))["passages"][0]
        assert passage["selected_text"] == "note" and passage["start"] == 800
        masked = "⟦keep:1⟧\n## Results\ntext"
        reader = Reading(masked, {}, AsyncMock(), lambda _: None, protected=True)
        receipt = reader.finish([(0, len(masked))], [2], "")
        reader.restore_source_lines("~~~mermaid\ngraph TD\n~~~\n## Results\ntext", receipt)
        assert receipt.sections[1].line == 4
        with pytest.raises(ValueError, match="claim"):
            reader.finish([], [], "已通读全文")

    asyncio.run(exercise())


def test_continuation_reuses_only_seen_sections_and_can_request_another_read(monkeypatch):
    from app.services import aira_history as memory

    store = {}

    async def read(key):
        return store.get(key, {})

    async def write(key, data):
        store[key] = data
        return True

    monkeypatch.setattr(memory, "_read", read)
    monkeypatch.setattr(memory, "_write", write)

    async def run():
        body = "# Intro\nInitial fact.\n# Costs\nAmount 48.\n# Details\n" + "z" * (BATCH_SIZE + 1)
        user = "owner"

        def session(*scope):
            return memory.PreviewHistory("test", "writing", *scope)

        history = session(user, 1, "draft")
        first = Reading(body, {"instruction": "summary"}, AsyncMock(), lambda _: None)
        receipt = first.finish([(0, len(body))], [1], "Introduction")
        await first.remember(history, receipt, "Introduction")
        key = receipt.continuation
        assert key is not None and "Initial fact" not in str(store)
        for scope in [("other", 1, "draft"), (user, 2, "draft"), (user, 1, "published")]:
            assert not await session(*scope).resume(key, AsyncMock())
        history = session(user, 1, "draft")
        events = []
        ask = AsyncMock(return_value={"action": "answer", "message": "Interpretation", "sections": [1]})
        follow = Reading(body, {"instruction": "Why?"}, ask, events.append)
        result = await follow.follow_up(history, key, writing=True)
        assert result["message"] == "Interpretation" and ask.await_count == 1 and not events
        prompt = ask.await_args.args[0]
        assert "Introduction" in prompt and "Initial fact" in prompt and "z" * 301 not in prompt
        reused = follow.finish([], [1], "Interpretation")
        assert reused.reused and not reused.full and not reused.completed and reused.citations == [1]
        with pytest.raises(ValueError):
            follow.finish([], [42], "Interpretation")
        with pytest.raises(ValueError):
            follow.finish([], [], "已通读全文")
        await follow.remember(history, reused, "Interpretation")
        ask.return_value = {"operations": [{"tool": "read_section", "section": 2}]}
        targeted = Reading(body, {"instruction": "Check exact amount"}, ask, events.append)
        assert await targeted.follow_up(history, reused.continuation) is None
        chosen, _ = await targeted.choose()
        assert chosen == [targeted.tools.read_section(2)]
        assert "Amount 48" in (await targeted.context(chosen))["passages"][0]["text"]
        assert not targeted.finish(chosen, [2], "48").full
        ask.reset_mock()
        explicit = Reading(body, {"instruction": "请重新通读全文"}, ask, events.append)
        assert await explicit.follow_up(history, key) is None
        assert (await explicit.choose())[0] == [(0, len(body))]
        ask.assert_not_awaited()

    asyncio.run(run())


@pytest.mark.parametrize("writing", [True, False])
def test_short_follow_up_rehydrates_all_sections_across_topic_changes(writing):
    from unittest.mock import Mock

    async def run():
        body = "# Totals\n126 and 119\n# Context\n" + "k" * 1000 + "\n# Plan\nAuthor on Friday."
        history = Mock()
        history.advance = AsyncMock(return_value="next")
        first = Reading(body, {"instruction": "Counts?"}, AsyncMock(), lambda _: None)
        receipt = first.finish([(0, len(body))], [1], "126 and 119")
        await first.remember(history, receipt, "126 and 119")
        for question, text, id_ in [("Who and when?", "Author on Friday", 3), ("Totals?", "126 and 119", 1)]:
            saved = history.advance.await_args.kwargs
            assert "Author" not in str(saved)
            history.resume = AsyncMock(return_value=saved)
            history.messages.return_value = [{"role": "assistant", "text": "126 and 119"}]
            reply = {"action": "answer", "message": text, "sections": [id_]} if writing else {
                "title": "Review", "findings": [{"text": text, "sections": [id_], "sources": []}], "questions": [],
            }
            ask = AsyncMock(return_value=reply)
            events = []
            follow = Reading(body, {"instruction": question}, ask, events.append)
            assert await follow.follow_up(history, "next", writing=writing) == reply
            payload = json.loads(ask.await_args.args[0].splitlines()[-1])
            assert "".join(e["text"] for e in payload["excerpts"]) == body
            assert ask.await_count == 1 and not events
            receipt = follow.finish([], [id_], text)
            assert receipt.reused and not receipt.full and receipt.citations == [id_]
            await follow.remember(history, receipt, text)

    asyncio.run(run())


@pytest.mark.parametrize("raw", [
    {"action": "answer", "message": "文中未提及负责人", "sections": [1]},
    {"action": "answer", "message": "Who is assigned?", "sections": [1]},
    {"action": "answer", "message": "An unrelated answer", "sections": []},
    {"findings": [{"text": "The document does not specify a name.", "sections": [1]}]},
])
def test_long_topic_change_does_not_accept_unsupported_excerpt_answer(raw):
    from unittest.mock import Mock

    async def run():
        history = Mock(resume=AsyncMock(return_value={"spans": [[0, 100]]}), messages=lambda: [])
        ask = AsyncMock(side_effect=[raw, {"operations": [{"tool": "read_section", "section": 2}]}])
        reader = Reading(LONG, {"instruction": "Who is assigned?"}, ask, lambda _: None)
        assert await reader.follow_up(history, "next", writing="action" in raw) is None
        spans, _ = await reader.choose()
        assert not reader.reused and spans == [reader.tools.read_section(2)]

    asyncio.run(run())


@pytest.mark.parametrize("initial", [
    {"message": "未找到记录。"}, {"findings": [{"text": "Information is not provided."}]},
    {"needs_verification": True}, {"message": "Which code?"},
])
def test_negative_partial_answer_widens_once_before_reporting(initial):
    async def run():
        async def ask(prompt, _):
            batch = json.loads(prompt.splitlines()[-1])["batch"]
            return {"notes": [{"section": 2, "text": "MX29"}] if "MX29" in batch["text"] else []}

        reader = Reading(LONG, {"instruction": "Which code?"}, ask, lambda _: None)
        partial = [reader.tools.read_section(3)]
        answer = {"message": "MX29", "sections": [2]}
        respond = AsyncMock(side_effect=[initial, answer])
        assert await reader.answer(partial, respond) == answer
        first, second = (call.args[0] for call in respond.await_args_list)
        assert not first["full"] and second["full"] and second["batch_notes"][0]["text"] == "MX29"
        assert reader.finish(partial, [2], "MX29").full
        with pytest.raises(ValueError):
            reader.finish(partial, [3], "MX29")

    asyncio.run(run())


def test_uncertain_cause_can_be_grounded_without_forcing_a_full_read():
    async def run():
        reader = Reading(LONG, {"instruction": "能断定原因吗？"}, AsyncMock(), lambda _: None)
        spans = [reader.tools.read_section(2)]
        result = {"message": "无法确认因果关系，目前只有一条观察，缺乏对照。", "sections": [2]}
        respond = AsyncMock(return_value=result)
        assert await reader.answer(spans, respond) == result
        assert respond.await_count == 1 and reader.calls == 0
        assert not reader.finish(spans, [2], result["message"]).full

    asyncio.run(run())
