from uuid import uuid4

import pytest
from app.services.survey_notes import SurveyRequest, format_survey, survey_prompt


def test_provider_quoted_section_ids_are_normalized_but_never_guessed():
    item = {"text": "Found in the middle.", "sources": [], "sections": ["2"]}
    raw = {"title": "Result", "findings": [item], "questions": []}
    assert format_survey(raw, [], "en-US")["section_ids"] == [2]
    for invalid in (True, 2.0, "02", "2.0", "2\n", "-1", "section 2", 0):
        item["sections"] = [invalid]
        with pytest.raises(ValueError):
            format_survey(raw, [], "en-US")


def test_only_supplied_sources_support_numbered_findings():
    sources = [{"label": "Paper A · doi:example", "excerpt": "Measured at two sites."}]
    result = {
        "title": "Comparison",
        "questions": ["Same conditions?"],
        "findings": [
            {"text": "Two sites.", "sources": [1]},
            {"text": "Replication may help.", "sources": []},
        ],
    }
    draft = format_survey(result, sources, "en-US")
    assert "Two sites. [1]" in draft["body"]
    assert "Discussion and unverified points" in draft["body"]
    assert "Paper A" in draft["body"] and "Same conditions?" in draft["body"]
    for unsupported in (0, 2, -1, True, "1"):
        result["findings"][0]["sources"] = [unsupported]
        with pytest.raises(ValueError):
            format_survey(result, sources, "en-US")
    result["findings"][0]["sources"] = [1]
    with pytest.raises(ValueError):
        format_survey(result, [{"label": "Title only", "excerpt": ""}], "zh-CN")


def test_survey_input_and_preservation_of_prepared_evidence():
    for extra in (
        {"references": ["| orphan text"]},
        {"references": ["x" * 3001]},
        {"document_id": uuid4()},
        {"expected_revision": 1},
        {"document_id": uuid4(), "expected_revision": 1, "project_id": uuid4()},
    ):
        with pytest.raises(ValueError):
            SurveyRequest(instruction="Review", **extra)
    request = SurveyRequest(instruction="Compare", previous_draft="Earlier question")
    prompt = survey_prompt(request, {"batch_notes": ["First", "x" * 30000, "Middle", "x" * 30000, "Last"]}, [])
    assert "First" in prompt and "Last" in prompt and "Earlier question" in prompt
    assert "Middle" in prompt


def test_bibliography_preserves_supplied_links_and_rejects_invented_inline_citations():
    draft = {
        "title": "Note",
        "findings": [{"text": "Comparable samples", "sources": [1]}],
        "questions": [],
    }
    source = {
        "label": "Paper · 10.1234/sample_1",
        "excerpt": "Samples were comparable.",
    }
    body = format_survey(draft, [source], "zh-CN")["body"]
    assert "(<https://doi.org/10.1234/sample_1>)" in body
    for text in (
        "Another result [9]",
        "Invented DOI: 10.4567/fake",
        "See https://example.org/unknown",
    ):
        draft["findings"][0]["text"] = text
        with pytest.raises(ValueError):
            format_survey(draft, [source], "en-US")


def test_chat_documents_preserve_structure_and_only_declared_citations():
    source = {"label": "Source", "href": "/projects/demo/documents?read=doc", "excerpt": "Passed."}
    raw = {
        "title": "Week 4", "questions": [], "language": "en-US",
        "findings": [
            {"heading": "Progress", "text": "Source [1] confirms the result.", "sources": [1]},
            {"heading": "Progress", "text": "Passed.", "sources": [1]},
            {"heading": "Next steps", "text": "Review.", "sources": []},
        ],
    }
    body = format_survey(raw, [source], "zh-CN", chat_document=True)["body"]
    assert body.count("## Progress") == 1
    assert "## Next steps" in body and "## Sources" in body
    assert "Source [1] confirms the result. [1]" not in body
    assert "Passed. [1]" in body and "(</projects/demo/documents?read=doc>)" in body
    for text in ("Source [2]", "Source [1] https://invented.invalid"):
        raw["findings"][0]["text"] = text
        with pytest.raises(ValueError):
            format_survey(raw, [source], "en-US", chat_document=True)


def test_chat_documents_cannot_mix_conversations_or_working_copies():
    for fields in (
        {"turn_count": 1},
        {"lookup": "Check records"},
        {"document_id": uuid4(), "expected_revision": 1},
        {"conversation_id": uuid4(), "turn_count": 2},
    ):
        with pytest.raises(ValueError):
            SurveyRequest(instruction="Draft a report", chat_document=True, **fields)
    with pytest.raises(ValueError):
        SurveyRequest(instruction="Read", project_id=uuid4(), lookup="Check records")


def test_only_kept_passages_contribute_chat_sources():
    from app.services.chat_document_sources import prior_citations

    turns = [{
        "sections": [{"text": "Included. [1]", "citations": [1]}, {"text": "Removed. [2]", "citations": [2]}],
        "sources": [{"title": "One", "href": "/one"}, {"title": "Two", "href": "/two"}],
    }]
    sources = prior_citations(turns, "Aira · Included. [1]", False)
    assert [s["href"] for s in sources] == ["/one"]
    assert "not reverified" in sources[0]["excerpt"]
