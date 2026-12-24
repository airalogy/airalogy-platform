import re
import tomllib
from pathlib import Path

API_ROOT = Path(__file__).resolve().parents[1]


def _exact_version(requirements: list[str], package: str) -> str:
    pattern = re.compile(
        rf"^{re.escape(package)}(?:\[[^\]]+\])?\s*==\s*([^\s;]+)$",
        re.IGNORECASE,
    )
    for requirement in requirements:
        if match := pattern.fullmatch(requirement.strip()):
            return match.group(1)
    raise AssertionError(f"{package} must use an exact version pin")


def test_protocol_executor_airalogy_version_matches_backend():
    pyproject = tomllib.loads((API_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    backend_requirements = pyproject["project"]["dependencies"]
    executor_requirements = [
        line
        for line in (API_ROOT / "protocol_requirements.txt")
        .read_text(encoding="utf-8")
        .splitlines()
        if line and not line.startswith("#")
    ]

    assert _exact_version(executor_requirements, "airalogy") == _exact_version(
        backend_requirements, "airalogy"
    )


def test_model_dependencies_are_consistent_and_no_legacy_runtime_is_installed():
    package = API_ROOT.parents[1] / "packages/masterbrain"
    deps = tomllib.loads((package / "pyproject.toml").read_text())["project"][
        "dependencies"
    ]
    api = tomllib.loads((API_ROOT / "pyproject.toml").read_text())
    locked = tomllib.loads((API_ROOT / "uv.lock").read_text())["package"]
    versions = {entry["name"]: entry["version"] for entry in locked}
    executor = (API_ROOT / "protocol_requirements.txt").read_text().splitlines()
    for sdk in ("openai", "dashscope"):
        assert (
            _exact_version(deps, sdk) == _exact_version(executor, sdk) == versions[sdk]
        )
    assert _exact_version(deps, "pydantic-ai-slim") == versions["pydantic-ai-slim"]
    assert all(
        not name.startswith(("litellm", "langchain", "langgraph", "langsmith"))
        for name in versions
    )
    assert all(
        not line.startswith(("litellm", "langchain", "langgraph", "langsmith"))
        for line in executor
    )
    for dep in api["project"]["dependencies"] + api["dependency-groups"]["dev"]:
        assert not dep.startswith(("openai", "pydantic-ai", "dashscope"))
