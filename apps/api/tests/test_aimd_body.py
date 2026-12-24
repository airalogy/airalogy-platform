import json
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.routers.meeting_workspace import State
from app.services.aimd_body import aimd_body, stored_body
from app.services.project_work_contracts import WorkActivity
from app.services.research_documents import validate_document

CASES = json.loads(
    (Path(__file__).resolve().parents[3] / "tests/fixtures/aimd-import.json").read_text()
)


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["name"])
def test_body_conversion(case):
    source, expected = case["markdown"], case["aimd"]
    assert stored_body(source, "md") == expected
    assert aimd_body(expected, "md") == expected
    assert stored_body(source, "aimd") == source
    assert stored_body(source, None) == source
    result = validate_document(expected, {})
    assert result["valid"], result
    assert not result["schema"]["properties"]


def test_conversion_never_truncates_a_document():
    body = "{{var|x}}".ljust(200_000)
    with pytest.raises(HTTPException) as info:
        stored_body(body, "md")
    assert info.value.status_code == 422
    assert stored_body(body, "aimd") == body



def test_feedback_preserves_code_indentation_and_hard_breaks():
    source = "    a = 1\n\nline  \n"
    common = {"request_id": uuid4(), "expected_revision": 1}
    assert State(**common, note=source).note == source
    assert WorkActivity(**common, kind="comment", body=source).body == source
    with pytest.raises(ValueError, match="Content is required"):
        WorkActivity(**common, kind="comment", body="  \n")
    with pytest.raises(ValueError, match="Add an explanation"):
        State(**common, note="  \n")
