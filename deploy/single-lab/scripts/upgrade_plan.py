"""Compressed OCI layer estimates for release CI and platformctl upgrade --plan."""
import argparse
import concurrent.futures
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

COMPONENTS = {
    "api": "AIRALOGY_API_IMAGE",
    "web": "AIRALOGY_WEB_IMAGE",
    "protocol_executor": "AIRALOGY_PROTOCOL_EXECUTOR_IMAGE",
    "postgres": "AIRALOGY_POSTGRES_IMAGE",
    "redis": "REDIS_IMAGE",
    "object_storage": "MINIO_IMAGE",
}
PLATFORMS = ("linux/amd64", "linux/arm64")


def digest(value):
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", value):
        raise ValueError("Invalid OCI digest")
    return value


def read_manifest(repository, identity):
    if not re.fullmatch(r"[a-z0-9][a-z0-9._:/-]*", repository):
        raise ValueError("Invalid OCI repository")
    raw = subprocess.check_output(
        ["docker", "buildx", "imagetools", "inspect", "--raw", repository + "@" + digest(identity)],
        timeout=100,
    )
    if "sha256:" + hashlib.sha256(raw).hexdigest() != identity:
        raise ValueError("Registry returned a different manifest")
    return json.loads(raw)


def registry_layers(image):
    repository = image["repository"]
    index = read_manifest(repository, image["digest"])
    outputs = {}
    for platform in PLATFORMS:
        matches = [m for m in index["manifests"] if
                   m["platform"]["os"] + "/" + m["platform"]["architecture"] == platform]
        if len(matches) != 1:
            raise ValueError(f"Expected one manifest for {platform}")
        data = read_manifest(repository, matches[0]["digest"])
        outputs[platform] = [[digest(layer["digest"]), layer["size"]] for layer in data["layers"]]
    return image["digest"], outputs


def estimate(target, known, inventory):
    seen = set()
    sizes = {}
    components = {}
    for name, identity in target.items():
        amount = 0
        for key, size in inventory[digest(identity)]:
            if type(size) is not int or size < 0 or sizes.setdefault(digest(key), size) != size:
                raise ValueError("Inconsistent OCI layer size")
            if key not in known and key not in seen:
                amount += size
                seen.add(key)
        components[name] = amount
    return {
        "fresh_bytes": sum(sizes.values()), "download_bytes": sum(components.values()),
        "total_layers": len(sizes), "missing_layers": len(seen),
        "download_by_component": components,
    }


def collect(previous, target):
    source = previous["components"]
    images = {i["digest"]: i for i in [*source.values(), *target.values()]}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        fetched = dict(pool.map(registry_layers, images.values()))
    result = {"previous_version": previous["product_version"], "platforms": {}}
    for platform in PLATFORMS:
        inventory = {key: layers[platform] for key, layers in fetched.items()}
        known = {layer[0] for image in source.values() for layer in inventory[image["digest"]]}
        stats = estimate({k: v["digest"] for k, v in target.items()}, known, inventory)
        result["platforms"][platform] = {"images": inventory, **stats}
    return result


def docker_platform():
    value = os.environ.get("DOCKER_DEFAULT_PLATFORM") or subprocess.check_output(
        ["docker", "version", "--format", "{{.Server.Os}}/{{.Server.Arch}}"],
        text=True, timeout=20).strip()
    if value not in PLATFORMS:
        raise ValueError("Expected a Linux amd64 or arm64 Docker host")
    return value


def local(ref, platform):
    if not ref or "@" not in ref:
        return False
    digest(ref.rsplit("@", 1)[1])
    item = subprocess.run(["docker", "image", "inspect", "--format",
                           "{{.Os}}/{{.Architecture}}", ref], capture_output=True, text=True, timeout=30)
    return item.returncode == 0 and item.stdout.strip() == platform


def plan(manifest, state, platform):
    if "downloads" not in manifest:
        raise ValueError("Target bundle has no layer index. Use a release that supports upgrade planning.")
    data = manifest["downloads"]["platforms"][platform]
    inventory = data["images"]
    known = set()
    missing = []
    incomplete = False
    target = {}
    for name, key in COMPONENTS.items():
        image = manifest["components"][name]
        identity = image["digest"]
        if not image["deployment_reference"].endswith("@" + digest(identity)) or not inventory[identity]:
            raise ValueError(f"Invalid release inventory for {name}")
        target[name] = identity
        if local(image["deployment_reference"], platform):
            known.update(layer[0] for layer in inventory[identity])
        else:
            missing.append(name)
        old = state.get(key, "")
        if local(old, platform):
            old_id = old.rsplit("@", 1)[1]
            if old_id in inventory:
                known.update(layer[0] for layer in inventory[old_id])
            else:
                incomplete = True
    current = state.get("DATABASE_REVISION") or None
    revision = manifest["database"]["revision"]
    return {
        "current_version": state.get("PLATFORM_VERSION") or None,
        "target_version": manifest["product_version"], "platform": platform,
        "current_revision": current, "target_revision": revision,
        "migration_required": current != revision if current else None,
        "missing_images": missing, "ready": not missing, "unindexed_source": incomplete,
        **estimate(target, known, inventory),
    }


def format_plan(value):
    migration = {True: "required", False: "none", None: "unknown"}[value["migration_required"]]
    yield f"Platform  {value['current_version'] or 'unknown'} -> {value['target_version']}  ({value['platform']})"
    yield f"Database  {value['current_revision'] or 'unknown'} -> {value['target_revision']}  (migration: {migration})"
    yield (f"Estimated download  {value['download_bytes'] / 1e6:.2f} MB "
           f"of {value['fresh_bytes'] / 1e6:.2f} MB compressed "
           f"({value['missing_layers']}/{value['total_layers']} layers)")
    for name in value["missing_images"]:
        yield f"  {name.replace('_', '-'):20} {value['download_by_component'][name] / 1e6:8.2f} MB"
    if value["unindexed_source"]:
        yield "Older image layers are not indexed. Actual downloads may be smaller."
    if value["ready"]:
        yield "Images cached. Run platformctl upgrade --no-pull during the maintenance window."
    else:
        yield "Run platformctl upgrade --prefetch before maintenance. Image metadata may still be needed."


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    state = {}
    if args.snapshot.is_file():
        state = dict(line.split("=", 1) for line in args.snapshot.read_text().splitlines() if "=" in line)
        if state.get("AIRALOGY_DEPLOYMENT_ID") != os.environ["AIRALOGY_DEPLOYMENT_ID"]:
            raise ValueError("Deployment snapshot belongs to a different installation")
    value = plan(json.loads(args.manifest.read_bytes()), state, docker_platform())
    print(json.dumps(value) if args.json else "\n".join(format_plan(value)))


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, ValueError, TypeError, subprocess.SubprocessError) as error:
        sys.exit(f"Cannot calculate upgrade plan: {error}")
