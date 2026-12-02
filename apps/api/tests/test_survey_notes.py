from uuid import uuid4

import pytest
from app.services.survey_notes import SurveyRequest, format_survey, survey_prompt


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


def test_survey_input_and_bounded_document_context():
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
    prompt = survey_prompt(request, "First" + "x" * 60000 + "Last", [])
    assert "First" in prompt and "Last" in prompt and "Earlier question" in prompt
    assert len(prompt) < 27000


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
