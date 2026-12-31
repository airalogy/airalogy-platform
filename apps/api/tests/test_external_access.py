"""Pure transport/data-disclosure guard regressions, no live infrastructure."""

import asyncio
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI, HTTPException
from jsonschema import Draft202012Validator

from app.libs.external_request_boundary import (
    MAX_EXTERNAL_BODY,
    ExternalRequestBoundary,
)
from app.routers.external_access import delegated_schema, parse_args, safe_error, tool_schema
from app.services import external_access
from app.services.external_access import (
    primitive_schema,
    record_view,
    scalar_field,
    validation_errors,
)


def test_meeting_task_upgrade_preserves_existing_scopes_and_tool_shapes():
    schema = delegated_schema("access_context", False)["inputSchema"]
    validate = Draft202012Validator(schema).is_valid
    assert validate({}) and validate({"task": "meeting_materials"})
    assert not validate({"task": "any_other_task"})
    access = SimpleNamespace(project=object(), grant=SimpleNamespace(
        id="connection", scopes=["collaboration:read", "collaboration:write"],
    ))
    args = parse_args("access_context", {"task": "project_meetings"})
    with pytest.raises(HTTPException) as denied:
        asyncio.run(external_access.tool_call(None, access, "access_context", args))
    assert denied.value.status_code == 403
    assert denied.value.detail["missing_scopes"] == ["meetings:upload"]
    assert access.grant.scopes == ["collaboration:read", "collaboration:write"]
    for name, scopes in [
        ("preview_meeting_upload", ["meetings:upload"]),
        ("save_validated_meeting_upload", ["meetings:upload", "meetings:upload:direct"]),
        ("list_meetings", ["collaboration:read"]),
        ("list_meeting_comments", ["collaboration:read"]),
        ("add_meeting_comment", ["collaboration:read", "collaboration:write"]),
        ("upload_meeting_attachment", [
            "meetings:upload", "meetings:upload:direct", "collaboration:read", "collaboration:write",
        ]),
        ("create_meeting", ["collaboration:read", "collaboration:write"]),
    ]:
        desc = delegated_schema(name, False)
        assert desc["securitySchemes"] == desc["_meta"]["securitySchemes"]
        assert desc["securitySchemes"] == [{"type": "oauth2", "scopes": scopes}]


def test_project_document_submission_requires_explicit_authorization():
    desc = delegated_schema("create_project_document", False)
    assert desc["securitySchemes"] == [
        {"type": "oauth2", "scopes": ["documents:read", "documents:create:direct"]}
    ]
    fields = desc["inputSchema"]["properties"]
    assert set(fields) == {"request_id", "title", "body", "submit"}
    assert fields["submit"]["default"] is False
    update = delegated_schema("update_project_document", False)
    assert update["securitySchemes"] == [
        {"type": "oauth2", "scopes": ["documents:read", "documents:update:direct"]}
    ]
    assert set(update["inputSchema"]["required"]) == {"request_id", "document_id", "expected_revision", "body"}
    assert update["inputSchema"]["properties"]["submit"]["default"] is False
    assert "evidence" in delegated_schema("add_project_work_note", False)["inputSchema"]["properties"]


def test_meeting_extension_tool_boundaries():
    def fields(name):
        return delegated_schema(name, False)["inputSchema"]["properties"]

    assert "previous_id" in fields("create_meeting")
    assert "previous_id" in fields("create_meeting_with_actions")
    assert "previous_id" not in fields("update_meeting")
    assert "reply_to" in fields("add_project_work_note")
    assert set(fields("add_meeting_comment")["kind"]["enum"]) == {"comment", "review"}
    assert fields("upload_meeting_attachment")["audience"]["default"] == "invited"
    assert fields("upload_meeting_attachment")["content_base64"]["maxLength"] < MAX_EXTERNAL_BODY


@pytest.mark.parametrize(
    "schema,allowed",
    [
        ({"type": "string"}, True),
        ({"type": "number"}, True),
        ({"anyOf": [{"type": "number", "minimum": 0}, {"type": "null"}]}, True),
        ({"anyOf": [{"type": "string", "format": "binary"}, {"type": "null"}]}, False),
        ({"type": []}, False),
        ({"type": [{}]}, False),
        ({"type": "string", "format": "date-time"}, True),
        ({"type": "string", "format": "binary"}, False),
        ({"type": "string", "airalogy_type": "FileId"}, False),
        ({"type": "string", "airalogy_built_in_type": "FileId"}, False),
        ({"$ref": "#/$defs/Attachment"}, False),
        ({"type": "array"}, False),
        ({"anyOf": [{"type": "object"}, {"type": "null"}]}, False),
    ],
)
def test_primitive_schema_never_opens_complex_files(schema, allowed):
    assert scalar_field(schema) is allowed


@pytest.mark.parametrize("constraint", [{"enum": ["A", "B"]}, {"const": "A"}])
def test_nullable_choices_keep_null_in_advertised_constraints(constraint):
    schema = {"anyOf": [{"type": "string", **constraint}, {"type": "null"}]}
    flattened = primitive_schema(schema)
    for value in [None, "A", "B", "other", 1]:
        assert Draft202012Validator(flattened).is_valid(value) == Draft202012Validator(
            schema
        ).is_valid(value)


def test_omitted_private_values_are_not_fabricated_nulls():
    access = SimpleNamespace(policy=SimpleNamespace(blocked_fields=["secret"]))
    version = SimpleNamespace(
        fields={
            "steps": [{"name": "prepare", "check": True}],
            "checks": [{"name": "secret"}],
        },
        json_schema={
            "vars": {
                "properties": {
                    key: {"type": "string"}
                    for key in ["secret", "public", "url", "empty"]
                }
            }
        },
    )
    record = SimpleNamespace(
        id="one",
        version=1,
        protocol_version="1.0.0",
        data={
            "step": {
                "prepare": {
                    "checked": False,
                    "annotation": "https://example.invalid/private",
                }
            },
            "check": {"secret": {"checked": True}},
            "var": {
                "secret": "hidden",
                "public": "safe",
                "url": "https://private.invalid/signed",
                "empty": None,
                "unknown": "not in schema",
            },
        },
    )
    result = record_view(access, version, record)
    assert result["var"] == {"public": "safe", "empty": None}
    assert result["withheld_fields"] == ["url"]
    assert result["step"] == {"prepare": {"checked": False}}
    assert result["check"] == {}


def test_custom_validation_messages_cannot_echo_inputs_or_secrets():
    errors = validation_errors(
        [
            {
                "column": "var.score",
                "row_number": 3,
                "line_number": 4,
                "code": "range",
                "message": "private-token: abc",
                "input": "secret",
            },
            {
                "column": "secret-encoded-as-column",
                "code": "secret",
                "row_number": "secret",
            },
        ],
        {"score"},
    )
    assert errors[0]["column"] == "score" and errors[0]["code"] == "range"
    assert errors[0]["line_number"] == 4
    assert "secret" not in str(errors) and "abc" not in str(errors)
    assert safe_error(HTTPException(400, "private secret")) == {
        "code": "request_failed_use_platform"
    }


@pytest.mark.parametrize(
    "name,args",
    [
        (None, {}),
        ([], {}),
        ("get_protocol", {}),
        ("access_context", {"project_id": "other"}),
        ("execute_operation", {"operation_id": "one", "csv": "different"}),
    ],
)
def test_tool_schema_rejects_unknown_targets_and_extra_mutation_inputs(name, args):
    with pytest.raises(HTTPException):
        parse_args(name, args)
    assert tool_schema("execute_operation")["inputSchema"]["required"] == [
        "operation_id"
    ]


def test_streaming_body_limit_does_not_trust_content_length():
    async def scenario():
        app = FastAPI()
        app.add_middleware(ExternalRequestBoundary)

        @app.post("/mcp")
        async def endpoint():
            pytest.fail("Oversized input reached the application")

        async def chunks():
            for _ in range(3):
                yield b"x" * (MAX_EXTERNAL_BODY // 2)

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app), base_url="http://test"
        ) as client:
            response = await client.post("/mcp", content=chunks())
            assert response.status_code == 413

    asyncio.run(scenario())
