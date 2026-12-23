"""These tests need no private snapshot, server credentials or Docker daemon."""
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="POSIX preview launcher")


@pytest.fixture
def preview(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts/local-preview"))
    import preview

    monkeypatch.setattr(preview, "BASE", tmp_path)
    monkeypatch.setattr(preview, "WORK", tmp_path / "test")
    return preview


def sample():
    return {
        "version": 1, "day": "2026-12-21", "members": [1, 3],
        "units": [[None, "department"], [1, "research_group"]],
        "unit_members": [[2, 2, False]], "unit_projects": [[2, 2, 30]],
        "projects": [[None, 1, 1, False, True], [1, 2, 1, False, True]],
        "project_members": [[1, 1, 1]],
        "items": [[2, 2, "active", "task", "normal", "2026-12-11T10:00:00Z",
                   "2026-12-14T10:00:00Z", None, None]],
    }


def test_offline_projection(preview, tmp_path):
    file = tmp_path / "input"
    file.write_text(json.dumps(sample()))
    file.chmod(0o600)
    assert preview.read_structure(file).items[0][2] == "active"
    link = tmp_path / "link"
    link.symlink_to(file)
    with pytest.raises(preview.PreviewError):
        preview.read_structure(link)
    file.chmod(0o644)
    with pytest.raises(preview.PreviewError):
        preview.read_structure(file)


@pytest.mark.parametrize("extra", [
    {"credentials": "never-echo-this"}, {"version": 2}, {"members": [777]},
    {"units": [[2, "department"], [1, "other"]]}, {"unit_projects": [[4, 1, 30]]},
    {"items": [["never-echo-this"]]}, {"project_members": [[1, 1, 777]]},
])
def test_no_arbitrary_input_or_diagnostic_leaks(preview, tmp_path, extra):
    file = tmp_path / "input"
    file.write_text(json.dumps(sample() | extra))
    file.chmod(0o600)
    with pytest.raises(preview.PreviewError) as caught:
        preview.read_structure(file)
    assert "never-echo-this" not in str(caught.value)


@pytest.mark.parametrize("key", ["DATABASE_URL", "REDIS_URL", "DOCKER_HOST", "PGHOST",
                                 "MINIO_ENDPOINT", "VITE_API_BASE_URL", "VITE_PRIVATE_TOKEN"])
def test_no_inherited_secrets(preview, monkeypatch, key):
    for k in list(os.environ):
        monkeypatch.delenv(k)
    monkeypatch.setenv(key, "never-echo-this")
    if key != "VITE_PRIVATE_TOKEN":
        with pytest.raises(preview.PreviewError):
            preview.guard()
    else:
        preview.guard()
    assert "never-echo-this" not in str(preview.web_env("2026-12-21"))


def test_db_name_and_local_service_validation(preview, monkeypatch, tmp_path):
    from app.config import load_runtime_settings

    with pytest.raises(preview.PreviewError):
        preview.runtime({}, "postgres")
    (tmp_path / ".env").write_text("FEISHU_MEETING_APP_SECRET=never-forward-this")
    monkeypatch.chdir(tmp_path)
    keys = {k: "a" * 64 for k in ("DB", "CACHE", "STORAGE", "SECRET", "INNER", "AES")}
    env = preview.runtime(keys, f"preview_{preview.SLOT}_abcdef012345")
    for k in list(os.environ):
        monkeypatch.delenv(k)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    settings = load_runtime_settings()
    assert settings.LOCAL_PREVIEW and not settings.FEISHU_MEETING_APP_SECRET
    assert not settings.AI_ENABLED and not settings.RESEARCH_EMAIL_NOTIFICATIONS_ENABLED
    for k in ("DATABASE_URL", "REDIS_URL", "MINIO_ENDPOINT"):
        monkeypatch.setenv(k, env[k].replace("127.0.0.1", "remote.invalid"))
        with pytest.raises(RuntimeError, match="non-preview storage"):
            load_runtime_settings()
        monkeypatch.setenv(k, env[k])
    monkeypatch.setenv("DATABASE_URL", env["DATABASE_URL"] + "?host=remote.invalid")
    with pytest.raises(RuntimeError, match="non-preview storage"):
        load_runtime_settings()


def test_aira_requires_explicit_private_session_and_local_organization(preview, monkeypatch):
    from app.config import load_runtime_settings
    from app.libs.ai_scope import OrganizationAIScope, active_ai_scope
    from uuid import uuid4

    keys = {k: "a" * 64 for k in ("DB", "CACHE", "STORAGE", "SECRET", "INNER", "AES")}
    for name in list(os.environ):
        monkeypatch.delenv(name)
    monkeypatch.setenv("DASHSCOPE_API_KEY", "not-inherited")
    monkeypatch.setenv("LOCAL_PREVIEW_ORGANIZATION_AI", "1")
    demo = preview.runtime(keys, f"preview_{preview.SLOT}_abcdef012345")
    with pytest.raises(preview.PreviewError, match="private copy"):
        preview.allow_organization_ai(demo)
    private = preview.runtime(keys, f"preview_{preview.SLOT}_p_abcdef012345")
    assert "LOCAL_PREVIEW_ORGANIZATION_AI" not in private
    assert "DASHSCOPE_API_KEY" not in private
    with monkeypatch.context() as patch:
        for key, value in private.items():
            patch.setenv(key, value)
        assert load_runtime_settings().AI_ENABLED is False
    preview.allow_organization_ai(private)
    for key, value in private.items():
        monkeypatch.setenv(key, value)
    settings = load_runtime_settings()
    assert settings.private_preview and not settings.DASHSCOPE_API_KEY
    assert not settings.effective_ai_enabled and not settings.instance_ai_enabled
    assert not settings.SMS_LOGIN_ENABLED and not settings.RESEARCH_EMAIL_NOTIFICATIONS_ENABLED
    token = active_ai_scope.set(OrganizationAIScope(uuid4(), True, "qwen3.8-flash", True))
    try:
        assert settings.effective_ai_enabled
        monkeypatch.delenv("LOCAL_PREVIEW_ORGANIZATION_AI")
        assert not load_runtime_settings().effective_ai_enabled
        monkeypatch.setenv("LOCAL_PREVIEW_ORGANIZATION_AI", "1")
        for key, value in demo.items():
            monkeypatch.setenv(key, value)
        monkeypatch.delenv("AI_ENABLED")
        assert not load_runtime_settings().effective_ai_enabled
    finally:
        active_ai_scope.reset(token)


def test_reserved_paths_and_export():
    import runpy

    guard = runpy.run_path(str(ROOT / "scripts/check-private-data.py"))["forbidden"]
    for name in ("tmp/airalogy-preview.json", "other/sample.airalogy-preview.json"):
        assert guard(name)
    sql = (ROOT / "scripts/local-preview/structure.sql").read_text().lower()
    assert "repeatable read read only" in sql and "select *" not in sql
    for field in ("title", "description", "email", "password", "token", "api_key", "content", "payload"):
        assert field not in sql


def _provider(preview, monkeypatch, script):
    directory = preview.WORK
    directory.mkdir(mode=0o700)
    inbox = directory / "airalogy-preview.json"
    inbox.write_text(json.dumps(sample()))
    inbox.chmod(0o600)
    monkeypatch.setattr(preview, "INBOX", inbox)
    program = directory / "provider"
    program.write_text(f"#!{sys.executable} -I\nimport os,sys,json,time\n" + script)
    program.chmod(0o700)
    config = directory / "source.airalogy-preview.json"
    config.write_text(json.dumps({"checkout": str(ROOT), "provider": str(program)}))
    config.chmod(0o600)
    return config, program


def test_provider_stream_and_offline_import_are_independent(preview, monkeypatch):
    from datetime import UTC, datetime

    monkeypatch.setenv("FAKE_PRIVATE_SECRET", "never-forward-this")
    data = sample() | {"day": datetime.now(UTC).date().isoformat(), "items": []}
    config, program = _provider(preview, monkeypatch, f"""
assert 'FAKE_PRIVATE_SECRET' not in os.environ
assert os.getcwd() == {str(ROOT)!r}
print(sys.argv[1])
print({json.dumps(data)!r})
""")
    original = preview.INBOX.read_bytes()
    assert preview.sync_structure().items == []
    assert preview.INBOX.read_bytes() == original
    program.unlink()
    with pytest.raises(preview.PreviewError):
        preview.sync_structure()
    assert len(preview.sync_structure(offline=True).items) == 1
    config.unlink()
    assert len(preview.sync_structure().items) == 1


@pytest.mark.parametrize("script", [
    "print('wrong-request')",
    "print(sys.argv[1]); print('not-json')",
    "print(sys.argv[1]); print(json.dumps(" + repr(sample() | {"day": "2000-01-01"}) + "))",
    "print(sys.argv[1]); print(json.dumps(" + repr(sample() | {"credentials": "private"}) + "))",
    "print(sys.argv[1]); print(json.dumps(" + repr(sample()) + ")); sys.exit(1)",
    "print(sys.argv[1]); print('x' * 2000000)",
    "time.sleep(10)",
])
def test_provider_failure_never_reuses_inbox_or_starts_services(preview, monkeypatch, capfd, script):
    monkeypatch.setattr(preview, "FETCH_TIMEOUT", 0.8)
    monkeypatch.setattr(preview, "LIMIT", 4096)
    monkeypatch.setattr(preview, "guard", lambda: None)
    monkeypatch.setattr(preview, "storage", lambda: None)
    monkeypatch.setattr(preview, "STOP", preview.WORK / "stop")
    monkeypatch.setattr(preview, "credentials", lambda: pytest.fail("provisioned before validation"))
    _provider(preview, monkeypatch, "print('never-echo-this',file=sys.stderr)\n" + script)
    active = preview.WORK / "active.json"
    active.write_text("current")
    saved = os.umask(0o077)
    try:
        with pytest.raises(preview.PreviewError, match="No fallback"):
            preview.main("sync")
    finally:
        os.umask(saved)
    assert active.read_text() == "current"
    assert "never-echo-this" not in "".join(capfd.readouterr())


def test_source_cannot_be_reused_in_other_checkout_or_redirected(preview, monkeypatch):
    config, program = _provider(preview, monkeypatch, "raise AssertionError")
    with monkeypatch.context() as patch:
        patch.setattr(preview, "ROOT", ROOT.parent)
        with pytest.raises(preview.PreviewError):
            preview.private_provider()
    program.chmod(0o755)
    with pytest.raises(preview.PreviewError):
        preview.private_provider()
    program.chmod(0o700)
    config.chmod(0o644)
    with pytest.raises(preview.PreviewError):
        preview.private_provider()
    config.unlink()
    config.symlink_to(preview.WORK / "absent")
    with pytest.raises(preview.PreviewError):
        preview.sync_structure()
    with pytest.raises(preview.PreviewError):
        preview.main("sync", "--offine")


def private_sample():
    from datetime import UTC, datetime

    return {
        "version": 2, "structure": sample() | {"day": datetime.now(UTC).date().isoformat()},
        "organization": ["Example", "company", ""], "names": [["A", None], ["B", "Alias"]],
        "unit_names": ["Group", "Team"],
        "project_info": [[name, "", "2026-01-02T12:00:00", "2026-01-02T15:00:00", 12] for name in ("X", "Y")],
        "people": [[2, "C", "Other", None]],
        "content": [{"number": 9, "title": "Test", "goal": "Check", "criteria": [],
                     "revision": 2, "creator": 1, "owner": 2, "person": 1}],
        "events": [{"item": 1, "actor": 2, "at": "2026-01-02T12:00:00Z", "kind": "progress", "body": "Checked"}],
    }


def test_legacy_event_without_deadline_note(preview):
    data = private_sample()
    event = data["events"][0]
    event.update(kind="created", snapshot={
        "title": "Initial", "goal": "Try", "state": "pending", "priority": "normal",
        "revision": 1, "kind": "task", "assignee": None, "deadline_note": None,
    })
    imported = preview.PrivateSnapshot.model_validate_json(json.dumps(data))
    imported.check()
    assert imported.events[0].snapshot.deadline_note is None
    event["snapshot"]["deadline_note"] = {"unexpected": "nested data"}
    with pytest.raises(ValueError):
        preview.PrivateSnapshot.model_validate_json(json.dumps(data))


def test_private_content_requires_separate_opt_in(preview, monkeypatch):
    data = private_sample()
    config, program = _provider(preview, monkeypatch, f"""
print(sys.argv[1])
print({json.dumps(data)!r})
""")
    with pytest.raises(preview.PreviewError):
        preview.sync_structure()
    config.write_text(json.dumps(json.loads(config.read_text()) | {"mode": "private"}))
    program.write_text(program.read_text() + "assert sys.argv[2:] == ['--private']\n")
    assert preview.sync_structure().content[0].number == 9
    with pytest.raises(preview.PreviewError):
        preview.sync_structure(structure_only=True)
    preview.INBOX.write_text(json.dumps(data))
    with pytest.raises(preview.PreviewError):
        preview.sync_structure(offline=True)


@pytest.mark.parametrize("bad", ["extra", "name", "participant", "event", "decision", "actor", "ref"])
def test_private_import_rejects_invalid_data(preview, bad):
    data = private_sample()
    if bad == "extra":
        data["events"][0]["payload"] = {"secret": "never import"}
    if bad == "name":
        data["names"].pop()
    if bad == "participant":
        data["people"][0][0] = 1
    if bad == "event":
        data["events"][0]["item"] = 2
    if bad == "decision":
        data["events"][0]["supersedes"] = 1
    if bad == "actor":
        data["events"][0]["actor"] = 3
    if bad == "ref":
        data["content"][0]["dependencies"] = [2]
    with pytest.raises(ValueError):
        preview.PrivateSnapshot.model_validate_json(json.dumps(data)).check()


def test_private_runtime_isolated(preview, monkeypatch):
    from app.config import load_runtime_settings

    keys = {k: "a" * 64 for k in ("DB", "CACHE", "STORAGE", "SECRET", "INNER", "AES")}
    env = preview.runtime(keys, f"preview_{preview.SLOT}_p_abcdef012345")
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    settings = load_runtime_settings()
    assert settings.private_preview
    assert settings.effective_signup_mode == "disabled"
    assert settings.SECRET_KEY != keys["SECRET"]
    monkeypatch.setenv("MINIO_BUCKET", env["MINIO_BUCKET"].replace("-p-", "-"))
    with pytest.raises(RuntimeError, match="Mismatched"):
        load_runtime_settings()
