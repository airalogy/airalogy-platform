"""Pure catalog contracts; every shipped component is parsed by the real executor."""

import asyncio
import tempfile
from pathlib import Path

import pytest

from app.config import config
from app.libs.protocol_agent import protocol_exec
from app.services.scenario_catalog import (
    MODULES,
    MODULE_DEPENDENCIES,
    ModuleRequirement,
    availability,
    catalog,
    digest,
    template_files,
)


def test_published_manifests_keep_their_digest_when_the_module_registry_changes(
    monkeypatch,
):
    published = {
        (
            "airalogy.sample-results",
            "1.0.0",
        ): "f8ac00d72a4fadc850fc9a819154e417c867a04c53a6d20efb2b1bf712c8a318",
        (
            "airalogy.sample-results",
            "1.1.0",
        ): "48ac15d36bec5133d0d37e597081662225c7b2449d799a27c2af7fb83c3ee296",
        (
            "airalogy.material-results",
            "1.0.0",
        ): "be4277c22abde29f26e5896359ab457769d873ae79075a7cfea7b62974305144",
        (
            "airalogy.material-results",
            "1.1.0",
        ): "92da1eb124d3f3e16332798743b7479d54e6c4ea1a35341a957a2da39ea5c350",
    }
    monkeypatch.setitem(MODULES, "airalogy.records", "2.0.0")
    monkeypatch.setitem(MODULES, "test.extra", "1.0.0")
    for kit in catalog():
        if (kit["id"], kit["version"]) in published:
            assert published.pop((kit["id"], kit["version"])) == kit["digest"]
            assert availability(
                kit, enabled_modules=set(MODULES), platform_version="0.5.0"
            ) == ["module_version:airalogy.records"]
    assert not published


def test_bundled_dependency_graph_rejects_incomplete_or_ambiguous_manifests(
    monkeypatch,
):
    kit = catalog()[0]

    def blockers(**changes):
        return availability(
            {**kit, **changes}, enabled_modules=set(MODULES), platform_version="0.5.0"
        )

    assert blockers() == []
    assert blockers(id="airalogy.records") == ["namespace_conflict:airalogy.records"]
    assert blockers(modules=[kit["modules"][-1]]) == [
        "missing_dependency:airalogy.records"
    ]
    assert blockers(modules=[*kit["modules"], kit["modules"][0]]) == [
        "duplicate_dependency:airalogy.samples"
    ]
    assert blockers(
        modules=[*kit["modules"], {"id": "test.unknown", "version": "1.0.0"}]
    ) == ["unknown_module:test.unknown"]
    monkeypatch.setitem(
        MODULE_DEPENDENCIES,
        "airalogy.records",
        (ModuleRequirement(id="airalogy.analysis", version="1.0.0"),),
    )
    (reason,) = blockers()
    assert (
        reason.startswith("dependency_cycle:")
        and "airalogy.analysis" in reason
        and "airalogy.records" in reason
    )


def test_catalog_is_closed_and_compatible():
    for entry in catalog():
        assert entry["external_services"] == []
        assert not availability(
            entry, enabled_modules=set(MODULES), platform_version="0.3.1"
        )
        assert availability(entry, enabled_modules=set(), platform_version="0.3.1")
        assert availability(
            entry, enabled_modules=set(MODULES), platform_version="development"
        )
        assert entry["digest"] == digest(
            {k: v for k, v in entry.items() if k != "digest"}
        )


@pytest.mark.parametrize(
    ("version", "compatible"),
    [
        ("0.5.0-alpha.3", False),
        ("0.5.0-beta.1", False),
        ("0.5.0-beta.2", True),
        ("0.5.0-beta.10", True),
        ("0.5.0-rc.1", True),
        ("0.5.0", True),
        ("0.6.0", False),
        ("0.5.0-beta", False),
    ],
)
def test_catalog_prerelease_boundaries(version, compatible):
    entry = {
        **next(iter(catalog())),
        "platform_min": "0.5.0-beta.2",
        "platform_max_exclusive": "0.6.0",
    }
    blockers = availability(entry, enabled_modules=set(MODULES), platform_version=version)
    assert ("platform_version" not in blockers) == compatible


@pytest.mark.parametrize(
    "component,version",
    [("sample", "1.0.0"), ("measurement", "1.0.0"), ("measurement", "1.1.0")],
)
def test_bundled_protocol_compiles(component, version):
    async def exercise():
        Path(config.PROTOCOL_DIR).mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=config.PROTOCOL_DIR) as directory:
            for name, content in template_files(
                component, "synthetic_kit", version
            ).items():
                (Path(directory) / name).write_text(content)
            result = await protocol_exec(
                "get_protocol_info", Path(directory).name, {"env_vars": {}}
            )
            assert result["success"], result
            schema = result["data"]["json_schema"]["vars"]
            assert schema["additionalProperties"] is False
            if component == "measurement":
                assert {
                    "sample",
                    "value",
                    "method",
                    "metric",
                    "unit",
                    "measured_at",
                } <= set(schema["required"])
                sample = next(
                    field
                    for field in result["data"]["fields"]["vars"]
                    if field["name"] == "sample"
                )
                assert sample["kwargs"]["resource_role"] == "reference"

    asyncio.run(exercise())
