"""Select immutable runtime inputs once, before the multi-arch build matrix."""
import argparse
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

# An edit to a mounted executor file also forces a rebuild. Keep in sync with
# deploy/internal/platform-internal.py. The API base excludes application code.
INPUTS = {
    "api": [
        "apps/api/Dockerfile", "apps/api/Dockerfile.dockerignore", ".dockerignore",
        "apps/api/pyproject.toml", "apps/api/uv.lock", "apps/api/README.md", "packages/masterbrain",
    ],
    "protocol_executor": [
        "apps/api/protocol_executor.py", "apps/api/protocol_assigners.py",
        "apps/api/protocol_executor.Dockerfile", "apps/api/protocol_requirements.txt",
        "apps/api/.dockerignore", "apps/api/protocol_executor.Dockerfile.dockerignore",
    ],
    "object_storage": ["deploy/object-storage"],
}


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def dependency_input(commit, path):
    # Only the virtual host package is excluded from uv sync. A third-party
    # version change (including one identical to our own) must invalidate reuse.
    raw = subprocess.check_output(["git", "show", f"{commit}:{path}"])
    return re.sub(rb'(?m)^name = "airalogy-platform-backend"\nversion = "[^"\n]+"$',
                  b'name = "airalogy-platform-backend"\nversion = "0.0.0"', raw, count=1)


def inputs_unchanged(name, paths, base, target):
    changed = git("diff", "--name-only", "--no-renames", base, target, "--", *paths).splitlines()
    if not changed:
        return True
    if name != "api" or not set(changed) <= {"apps/api/pyproject.toml", "apps/api/uv.lock"}:
        return False
    return all(dependency_input(base, path) == dependency_input(target, path) for path in changed)


def select_bases(previous, owner, target, refresh=False):
    tag, base = previous["release_tag"], previous["git_commit"]
    if not re.fullmatch(r"v\d+\.\d+\.\d+", tag) or tag != "v" + previous["product_version"]:
        raise ValueError("Expected a stable release")
    if not re.fullmatch("[0-9a-f]{40}", base) or git("rev-parse", f"refs/tags/{tag}^{{commit}}") != base:
        raise ValueError("Previous release does not match its Git tag")
    if refresh or subprocess.run(["git", "merge-base", "--is-ancestor", base, target]).returncode:
        return {}
    result = {}
    for name, paths in INPUTS.items():
        component = previous["components"][name]
        repository = f"ghcr.io/{owner}/platform-{name.replace('_', '-')}"
        if component["repository"] != repository or not re.fullmatch(r"sha256:[0-9a-f]{64}", component["digest"]):
            raise ValueError(f"Unexpected release component: {name}")
        # Never use a complete previous API as a base: deleted source files
        # would survive the next COPY. Older releases lack this stage.
        identity = component.get("runtime_digest") if name == "api" else component["digest"]
        if name == "api" and identity is None:
            continue
        if name == "api" and identity == component["digest"]:
            raise ValueError("Full API image cannot be used as a dependency stage")
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", identity):
            raise ValueError(f"Invalid runtime digest: {name}")
        if inputs_unchanged(name, paths, base, target):
            result[name] = repository + "@" + identity
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    repo = os.environ["GITHUB_REPOSITORY"]
    # Query a published release, never a mutable registry tag. Keep the same
    # baseline for the size report even if another tag is published meanwhile.
    release = json.loads(subprocess.check_output(["gh", "api", f"repos/{repo}/releases/latest"]))
    tag = release["tag_name"]
    if not re.fullmatch(r"v\d+\.\d+\.\d+", tag) or release["draft"] or release["prerelease"]:
        raise ValueError("Expected a published stable baseline")
    asset, = [a for a in release["assets"] if a["name"] == f"airalogy-platform-release-{tag}.json"]
    raw = subprocess.check_output(["gh", "release", "download", tag, "-R", repo, "--pattern", asset["name"], "-O", "-"])
    previous = json.loads(raw)
    if previous["release_tag"] != tag or asset["digest"] != "sha256:" + hashlib.sha256(raw).hexdigest():
        raise ValueError("Baseline checksum or tag mismatch")
    bases = select_bases(previous, repo.split("/")[0].lower(), os.environ["GITHUB_SHA"],
                         os.environ.get("REFRESH_RUNTIMES") == "true")
    args.output.write_bytes(raw)
    print("bases=" + json.dumps(bases, separators=(",", ":")))


if __name__ == "__main__":
    main()
