"""Prevent a silent fallback to a published AI package after the migration."""

from pathlib import Path
import importlib.util
import json
import sys

import aira_engine


def test_api_uses_the_same_checkout_ai_source():
    root = Path(__file__).resolve().parents[3]
    assert Path(aira_engine.__file__).resolve().is_relative_to(
        root / "packages/aira-engine/src"
    )


def test_embedded_ai_does_not_expose_studio_or_local_filesystem_routes():
    from aira_engine.fastapi.main import app

    paths = {route.path for route in app.routes}
    assert "/api/endpoints/code_edit" in paths
    assert "/api/endpoints/chat/field_input/turn" in paths
    assert not any(path.startswith(("/api/endpoints/workspace", "/api/endpoints/library")) for path in paths)
    assert "/" not in paths
    assert "/{full_path:path}" not in paths


def test_contract_check_accepts_formatting_but_rejects_schema_changes(tmp_path, monkeypatch):
    root = Path(__file__).resolve().parents[3]
    spec = importlib.util.spec_from_file_location(
        "export_aira_engine_contract", root / "scripts/export-aira-contract.py"
    )
    exporter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(exporter)
    target = tmp_path / "schema.json"
    monkeypatch.setattr(exporter, "TARGET", target)
    monkeypatch.setattr(exporter, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(sys, "argv", ["export-aira-contract.py", "--check"])

    payload = json.loads(exporter.render_contract())
    target.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    assert exporter.main() == 0

    payload["request"]["properties"].pop(next(iter(payload["request"]["properties"])))
    target.write_text(json.dumps(payload), encoding="utf-8")
    assert exporter.main() == 1

    target.write_text("invalid JSON", encoding="utf-8")
    assert exporter.main() == 1


def test_engine_has_one_namespace_and_one_prompt():
    from aira_engine.prompts import AVAILABLE_SYSTEM_MESSAGES, DEFAULT_SYSTEM_MESSAGE_NAME

    root = Path(__file__).resolve().parents[3]
    assert set(AVAILABLE_SYSTEM_MESSAGES) == {DEFAULT_SYSTEM_MESSAGE_NAME} == {"aira"}
    assert not (root / "packages/aira-engine/src/masterbrain/__init__.py").exists()
    assert not (root / "apps/api/app/libs/masterbrain.py").exists()
    assert not any(k.startswith("masterbrain:") for k in json.loads((root / "package.json").read_text())["scripts"])
