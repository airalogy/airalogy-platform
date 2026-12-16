import asyncio
import tomllib
from types import SimpleNamespace
from unittest.mock import AsyncMock

from app.routers.dev_fixtures import fixture_sources


def test_analysis_fixture_stores_the_versioned_editor_package(monkeypatch):
    store = AsyncMock(return_value={"format": 1})
    monkeypatch.setattr("app.routers.dev_fixtures.store_files", store)
    protocol = SimpleNamespace(project_id="fixture", uid="synthetic", name="Synthetic")
    manifest = asyncio.run(
        fixture_sources(
            None, protocol, "1.0.0", "# Synthetic\n{{var|measurement: float}}"
        )
    )
    assert manifest == {"format": 1}
    _, project, files = store.await_args.args
    assert project == "fixture"
    assert set(files) == {"protocol.aimd", "protocol.toml"}
    assert "measurement: float" in files["protocol.aimd"]
    assert tomllib.loads(files["protocol.toml"])["airalogy_protocol"] == {
        "id": "synthetic",
        "name": "Synthetic",
        "version": "1.0.0",
    }
