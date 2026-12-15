"""Conservative garbage collection for internal deployment candidates. Preview by default."""

import argparse
import fcntl
import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.request import urlopen

GIB = 1024**3
SHA = re.compile("[0-9a-f]{40}")
DIGEST = re.compile("[0-9a-f]{64}")
ROLES = ("api", "web")


def read(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Expected a regular file: {path.name}")
    return json.loads(path.read_bytes())


def digest(path, compressed=False):
    opener = gzip.open if compressed else open
    with opener(path, "rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True, timeout=120).strip()


def manifest(directory):
    if directory.is_symlink() or not SHA.fullmatch(directory.name):
        raise ValueError("Invalid candidate directory")
    m = read(directory / "manifest.json")
    if (
        m.get("schema") != "airalogy.internal-deployment.v1"
        or m.get("github_release") is not False
        or m.get("commit") != directory.name
        or not DIGEST.fullmatch(m["images_archive_sha256"])
    ):
        raise ValueError("Invalid internal deployment manifest")
    return m


def image_ids(m):
    return {item["image_id"] for item in m["images"].values()}


def running():
    containers = docker("ps", "-aq", "--no-trunc").split()
    if not containers:
        raise ValueError("No containers found")
    fmt = "{{.Image}} {{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{end}}"
    rows = docker("inspect", "--format", fmt, *containers).splitlines()
    if len(rows) != len(containers):
        raise ValueError("Container list changed")
    return (
        {row.split()[0] for row in rows},
        {row.split()[0] for row in rows if row.endswith(" running healthy")},
    )


def mounted_candidates(candidates):
    containers = docker("ps", "-aq", "--no-trunc").split()
    if not containers:
        raise ValueError("No containers found")
    refs = set()
    for row in docker(
        "inspect", "--format", "{{json .Mounts}}", *containers
    ).splitlines():
        for mount in json.loads(row):
            if mount.get("Type") != "bind":
                continue
            source = Path(mount["Source"]).resolve()
            if candidates.is_relative_to(source):
                raise ValueError("Candidate store is mounted")
            if source.is_relative_to(candidates):
                refs.add(source.relative_to(candidates).parts[0])
    return refs


def check_live(port, expected):
    for endpoint in ("health/ready", "system/version"):
        with urlopen(f"http://127.0.0.1:{port}/api/{endpoint}", timeout=10) as response:
            data = json.load(response)
        if endpoint == "health/ready" and data.get("status") != "ok":
            raise ValueError("Unhealthy instance")
    if data.get("dirty") is not False or data["commit"] != expected:
        raise ValueError("Unexpected live revision")
    return data


def protected(root, port, pins):
    ops = root / "ops"
    live = read(ops / "identity.json")["commit"]
    current = manifest(root / "candidates" / live)
    version = check_live(port, live)
    if version["release_manifest_sha256"] != digest(
        root / "candidates" / live / "manifest.json"
    ):
        raise ValueError("Live manifest mismatch")
    keep = {live, current["base_commit"], *pins}
    rollbacks = ops / "rollbacks"
    if rollbacks.exists():
        latest = max(
            (
                p.name
                for p in rollbacks.iterdir()
                if re.fullmatch(r"\d{8}T\d{6}Z-[a-f0-9]{12}", p.name)
            ),
            default="",
        )
        if latest and not current["base_commit"].startswith(latest[-12:]):
            raise ValueError("Rollback history differs from manifest")
    used, healthy = running()
    required = {current["images"][r]["image_id"] for r in ROLES}
    if not required <= healthy:
        raise ValueError("Live application images are not healthy")
    for sha in keep:
        if not SHA.fullmatch(sha):
            raise ValueError("Invalid protected revision")
        used.update(image_ids(manifest(root / "candidates" / sha)))
    return current, keep, used


def eligible(m, current, keep, used, cutoff):
    created = datetime.fromisoformat(m["created_at"])
    return (
        m["commit"] not in keep
        and created < min(cutoff, datetime.fromisoformat(current["created_at"]))
        and not any(m["images"][role]["image_id"] in used for role in ROLES)
    )


def application_images(m, inventory, protected_ids):
    for role in ROLES:
        item = m["images"][role]
        revision = item["source_commit"]
        ref = item["reference"]
        if (
            item.get("reused") is not False
            or revision != m["commit"]
            or ref != f"airalogy-platform-internal-{role}:{m['version']}-{revision}"
            or item["image_id"] in protected_ids
            or inventory.get(ref) != item["image_id"]
        ):
            continue
        yield ref, item["image_id"]


def verified_files(directory, proof, layer_hashes):
    # Never recurse or interpret a path supplied by a receipt.
    for name, expected, compressed in (
        ("images.tar.gz", proof["archive"], True),
        ("transfer-new.gz", proof.get("transfer"), False),
        ("image-delta.tar.gz", proof.get("delta", {}).get("raw"), True),
    ):
        path = directory / name
        if not expected or not path.is_file() or path.is_symlink():
            continue
        if name == "image-delta.tar.gz":
            parts = directory / "image-parts.json"
            if (
                not parts.is_file()
                or parts.is_symlink()
                or digest(parts) != proof["delta"]["parts"]
            ):
                raise ValueError("Delta recipe mismatch")
        if digest(path, compressed) != expected:
            raise ValueError(f"Archive mismatch in {directory.name}: {name}")
        yield path

    cache = directory / "layer-cache"
    if not proof.get("layers") or not cache.is_dir() or cache.is_symlink():
        return
    for path in sorted(cache.iterdir()):
        if not DIGEST.fullmatch(path.name) or path.is_symlink() or not path.is_file():
            continue
        # Only blobs independently attested by the archive host. Hard links
        # share bytes, but each candidate has its own directory entry.
        if path.name not in proof["layers"]:
            continue
        s = path.stat()
        key = (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns)
        if key not in layer_hashes:
            layer_hashes[key] = digest(path)
        if layer_hashes[key] != path.name:
            raise ValueError("Layer digest mismatch")
        yield path


def attest(directory):
    """Run only on the archive host, after retaining the immutable bundle."""
    m = read(directory / "manifest.json")
    if (
        m.get("schema") != "airalogy.internal-deployment.v1"
        or not SHA.fullmatch(m["commit"])
        or m.get("github_release") is not False
    ):
        raise ValueError("Not an internal archive")
    path = directory / "images.tar"
    if path.is_symlink() or digest(path) != m["images_archive_sha256"]:
        raise ValueError("Saved image archive mismatch")
    return {
        "manifest": digest(directory / "manifest.json"),
        "archive": m["images_archive_sha256"],
    }


def ledger(path):
    if not path.exists() and not path.is_symlink():
        return {}
    records = read(path)
    if not isinstance(records, dict) or any(not SHA.fullmatch(k) for k in records):
        raise ValueError("Invalid retention ledger")
    return records


def write_ledger(path, records):
    # Persist the veto before updating the active index. An interrupted run
    # cannot leave a stale per-candidate receipt eligible for cleanup.
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        out.write(json.dumps(records, sort_keys=True).encode())
        out.flush()
        os.fsync(out.fileno())
    os.replace(out.name, path)
    fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def proof_for(directory, proofs, revoked):
    key = directory.name
    if key in revoked:
        return None
    proof = proofs.get(key)
    path = directory / "retention-archive.json"
    if path.exists() or path.is_symlink():
        local = read(path)
        if proof and any(proof.get(k) != local.get(k) for k in ("manifest", "archive")):
            raise ValueError("Conflicting archive receipts")
        if not proof:
            proof = local
    return proof


def revoke(ops, candidates, revisions, keep, apply):
    index = ops / "retention-archives.json"
    veto = ops / "retention-revoked.json"
    proofs, revoked = ledger(index), ledger(veto)
    removed = []
    for key in sorted(set(revisions)):
        if not SHA.fullmatch(key) or key in keep:
            raise ValueError("Invalid or protected revision")
        directory = candidates / key
        m = manifest(directory)
        if (directory / ".retain").exists():
            raise ValueError("Pinned revision")
        if key not in revoked:
            proof = proof_for(directory, proofs, revoked)
            if (
                not proof
                or proof.get("manifest") != digest(directory / "manifest.json")
                or proof.get("archive") != m["images_archive_sha256"]
            ):
                raise ValueError("Cannot revoke unknown or mismatched receipt")
            revoked[key] = {
                "receipt": proof,
                "revoked_at": datetime.now(UTC).isoformat(),
            }
            removed.append(key)
        proofs.pop(key, None)
    if apply:
        if removed:
            write_ledger(veto, revoked)
        if proofs != ledger(index):
            write_ledger(index, proofs)
    print(json.dumps({"revoke": removed, "apply": apply, "revoked": sorted(revoked)}))


def locked(path):
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BaseException:
        os.close(fd)
        raise
    return os.fdopen(fd, "r+")


def check_storage(root, current, warn_gib):
    for revision in (current["commit"], current["base_commit"]):
        directory = root / "candidates" / revision
        path = directory / "images.tar.gz"
        m = manifest(directory)
        expected = m.get("uncompressed_images_sha256", m["images_archive_sha256"])
        if path.is_symlink() or not path.is_file() or digest(path, True) != expected:
            raise ValueError("Missing or damaged live or rollback image archive")
    free = shutil.disk_usage(root).free
    print(
        json.dumps(
            {
                "live": current["commit"],
                "rollback": current["base_commit"],
                "free_bytes": free,
                "low_space": free < warn_gib * GIB,
            }
        )
    )
    if free < warn_gib * GIB:
        raise SystemExit("Not enough free space for deployment")


def collect(args):
    root = args.root.resolve(strict=True)
    ops = root / "ops"
    candidates = root / "candidates"
    if ops.is_symlink() or candidates.is_symlink():
        raise ValueError("Refusing linked operations or candidates directory")
    with locked(root / "backup.lock"), locked(ops / "internal-deploy.lock"):
        current, keep, used = protected(root, args.port, args.keep)
        expected = getattr(args, "expect_live", None)
        if expected and current["commit"] != expected:
            raise ValueError("Live revision changed")
        if getattr(args, "check_space", False):
            return check_storage(root, current, args.warn_gib)
        keep.update(mounted_candidates(candidates))
        if getattr(args, "revoke", None):
            return revoke(ops, candidates, args.revoke, keep, args.apply)
        cutoff = datetime.now(UTC) - timedelta(days=args.days)
        available = shutil.disk_usage(root).free
        proofs = ledger(ops / "retention-archives.json")
        revoked = ledger(ops / "retention-revoked.json")
        inventory = {}
        for line in docker(
            "image", "ls", "--no-trunc", "--format", "{{.Repository}}:{{.Tag}} {{.ID}}"
        ).splitlines():
            ref, image_id = line.split()
            inventory[ref] = image_id
        work = []
        layer_hashes = {}
        missing = []
        manifests = {}
        for directory in sorted(candidates.iterdir()):
            if (
                not SHA.fullmatch(directory.name)
                or directory.is_symlink()
                or not (directory / "manifest.json").is_file()
            ):
                continue
            m = manifest(directory)
            if (directory / ".retain").exists() or not eligible(
                m, current, keep, used, cutoff
            ):
                keep.add(m["commit"])
                used.update(m["images"][role]["image_id"] for role in ROLES)
            manifests[directory] = m

        for directory, m in manifests.items():
            sha = m["commit"]
            if not eligible(m, current, keep, used, cutoff):
                continue
            if sha in revoked:
                continue
            proof = proof_for(directory, proofs, revoked)
            if not proof:
                missing.append(sha)
                continue
            if (
                proof["manifest"] != digest(directory / "manifest.json")
                or proof["archive"] != m["images_archive_sha256"]
            ):
                raise ValueError("Invalid archive receipt for " + sha)
            files = [
                (p, p.stat()) for p in verified_files(directory, proof, layer_hashes)
            ]
            images = list(application_images(m, inventory, used))
            if images or files:
                work.append((m, files, images, proof))

        for m, files, images, proof in work:
            print(
                json.dumps(
                    {
                        "commit": m["commit"],
                        "files": len(files),
                        "images": [tag for tag, _ in images],
                        "apply": args.apply,
                    }
                ),
                flush=True,
            )
            if not args.apply:
                continue
            check_live(args.port, current["commit"])
            candidate = candidates / m["commit"]
            if (
                candidate.is_symlink()
                or digest(candidate / "manifest.json") != proof["manifest"]
                or proof_for(
                    candidate,
                    ledger(ops / "retention-archives.json"),
                    ledger(ops / "retention-revoked.json"),
                )
                != proof
            ):
                raise ValueError("Archive receipt changed after preview")
            if (
                (candidate / ".retain").exists()
                or m["commit"] in mounted_candidates(candidates)
                or {m["images"][r]["image_id"] for r in ROLES} & running()[0]
            ):
                raise ValueError("A candidate is now in use")
            for ref, image_id in images:
                # The daemon also rejects removal if a new container claims the image.
                fmt = '{{.Id}} {{index .Config.Labels "org.opencontainers.image.revision"}} {{len .RepoTags}}'
                if (
                    docker("image", "inspect", "--format", fmt, ref)
                    != f"{image_id} {m['commit']} 1"
                ):
                    raise ValueError("Image identity or tags changed")
                docker("image", "rm", "--no-prune", image_id)
                print(json.dumps({"removed_image": image_id}), flush=True)
            for path, original in files:
                actual = path.lstat()
                if (
                    not os.path.samestat(actual, original)
                    or actual.st_mtime_ns != original.st_mtime_ns
                    or actual.st_size != original.st_size
                    or path.resolve() != path
                ):
                    raise ValueError("File changed after verification")
                path.unlink()
            print(
                json.dumps({"completed": m["commit"], "removed_files": len(files)}),
                flush=True,
            )
        check_live(args.port, current["commit"])
        free = shutil.disk_usage(root).free
        status = {
            "live": current["commit"],
            "protected": sorted(keep),
            "missing_receipts": missing,
            "revoked": sorted(revoked),
            "candidates": len(work),
            "files": sum(len(x[1]) for x in work),
            "images": sum(len(x[2]) for x in work),
            "applied": args.apply,
            "before_bytes": available,
            "after_bytes": free,
            "low_space": free < args.warn_gib * GIB,
        }
        print(json.dumps(status), flush=True)
        if status["low_space"]:
            print(f"Storage warning: {free / GIB:.2f} GiB available", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--attest",
        type=Path,
        help="Verify a retained build bundle and print its receipt",
    )
    parser.add_argument("--root", type=Path)
    parser.add_argument("--port", type=int)
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument("--warn-gib", type=int, default=15)
    parser.add_argument("--keep", action="append", default=[])
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--expect-live", help="Require this exact live commit")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--check-space",
        action="store_true",
        help="Check free space and verify active and rollback archives",
    )
    mode.add_argument(
        "--revoke",
        action="append",
        metavar="COMMIT",
        help="Invalidate an obsolete receipt without collecting artifacts",
    )
    args = parser.parse_args()
    if args.attest:
        if (
            args.apply
            or args.root
            or args.port
            or args.revoke
            or args.check_space
            or args.expect_live
        ):
            parser.error("Attestation must run separately")
        print(json.dumps(attest(args.attest)))
        return
    if args.check_space and args.apply:
        parser.error("--check-space is read-only")
    if not args.root or not args.port or not 0 < args.port <= 65535:
        parser.error("--root and a valid --port are required")
    if args.days < 1 or args.warn_gib < 1:
        parser.error("Positive retention and warning thresholds are required")
    try:
        collect(args)
    except BlockingIOError:
        parser.exit(75, "Backup or deployment in progress. Skipping retention.\n")


if __name__ == "__main__":
    main()
