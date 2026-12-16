"""Project-local, immutable source files. Version references live in PostgreSQL."""

import asyncio
import hashlib
import hmac
import mimetypes
import re
import shutil
import tempfile
import time
import zipfile
from pathlib import Path, PurePosixPath
from uuid import UUID

from sqlalchemy import text
from starlette.concurrency import run_in_threadpool

from app.config import config
from app.libs import file_storage as store
from app.services.protocol_exports import MAX_PACKAGE_BYTES, MAX_PACKAGE_FILES

PREFIX = "protocol-sources/"
HASH = re.compile("[0-9a-f]{64}")


def checked_path(name: str) -> str:
    path = PurePosixPath(name)
    if (
        not name
        or not path.parts
        or path.is_absolute()
        or str(path) != name
        or "\\" in name
        or any(ord(char) < 32 for char in name)
        or any(part.startswith(".") or part == "__pycache__" for part in path.parts)
        or path.suffix == ".pyc"
    ):
        raise ValueError("Invalid Protocol source path")
    return name


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def blob_key(project, sha: str) -> str:
    if not HASH.fullmatch(sha):
        raise ValueError("Invalid source digest")
    return f"{PREFIX}{UUID(str(project))}/sha256/{sha[:2]}/{sha}"


async def lock_sources(db, project):
    # Recheck references under this same transaction lock before reclaiming a blob.
    await db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
        {"key": f"protocol-sources:{project}"},
    )


def scan_files(root: Path):
    files = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise ValueError("Protocol sources cannot contain symbolic links")
        if path.is_dir():
            continue
        name = checked_path(path.relative_to(root).as_posix())
        if not path.is_file():
            raise ValueError("Invalid Protocol source")
        files[name] = {"sha256": digest(path), "size": path.stat().st_size}
    if (
        len(files) > MAX_PACKAGE_FILES
        or sum(f["size"] for f in files.values()) > MAX_PACKAGE_BYTES
    ):
        raise ValueError("Protocol source exceeds package limits")
    if "protocol.aimd" not in files:
        raise ValueError("Missing Protocol source")
    return files


async def store_files(db, project, files):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name, content in files.items():
            path = root / checked_path(name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content.encode() if isinstance(content, str) else content)
        return await store_directory(db, project, root)


async def store_directory(db, project, root: Path) -> dict:
    await lock_sources(db, project)
    return await persist_sources(project, root)


async def persist_sources(project, root: Path):
    """Caller holds the project lock or the migration's exclusive table lock."""
    files = await run_in_threadpool(scan_files, root)
    seen = set()
    for name, item in files.items():
        key = blob_key(project, item["sha256"])
        if key not in seen and not await store.object_exists(key):
            media_type, _ = mimetypes.guess_type(name)
            await store.upload_file(
                key,
                str(root / name),
                content_type=media_type
                if media_type
                and media_type.startswith(("image/", "audio/", "video/"))
                and media_type != "image/svg+xml"
                else "application/octet-stream",
            )
        seen.add(key)
    return {"format": 1, "project": str(project), "files": files}


def entries(manifest):
    if not manifest:
        raise ValueError(
            "Protocol source manifest missing. Check the database upgrade."
        )
    files = manifest["files"]
    if manifest.get("format") != 1 or "protocol.aimd" not in files:
        raise ValueError("Unsupported Protocol source manifest")
    for name, item in sorted(files.items()):
        if type(item.get("size")) is not int or item["size"] < 0:
            raise ValueError("Invalid Protocol source file size")
        yield checked_path(name), item, blob_key(manifest["project"], item["sha256"])


async def download_source(key, path: Path):
    # A cold S3 client may lose the connection during bucket discovery.
    # Retry only interrupted reads, never missing objects or failed checksums.
    for attempt in range(3):
        try:
            await store.download_file(key, str(path))
            return
        except (ConnectionError, RuntimeError) as exc:
            if attempt == 2 or (
                isinstance(exc, RuntimeError) and str(exc) != "Connection closed."
            ):
                raise
            await asyncio.sleep(0.2 * (attempt + 1))


async def restore_file(key, item, path: Path):
    await download_source(key, path)
    if (
        path.stat().st_size != item["size"]
        or await run_in_threadpool(digest, path) != item["sha256"]
    ):
        raise ValueError("Protocol source integrity check failed")


async def restore_directory(manifest, root: Path):
    for name, item, key in entries(manifest):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        await restore_file(key, item, path)


async def reuse_sources(db, project, manifest):
    await lock_sources(db, project)
    # Validate names and hashes even if no copy is necessary.
    indexed = list(entries(manifest))
    if manifest["project"] == str(project):
        return manifest
    # A fork may outlive the original Project. Never reference its private keys.
    for _, item, source in indexed:
        dest = blob_key(project, item["sha256"])
        if not await store.object_exists(dest):
            await store.copy_file(source, dest)
    return {**manifest, "project": str(project)}


def _write_member(archive, path, name):
    # Fixed metadata and ordering keep downloads stable across hosts and time.
    member = zipfile.ZipInfo(name)
    member.compress_type = zipfile.ZIP_DEFLATED
    with path.open("rb") as reader, archive.open(member, "w") as writer:
        shutil.copyfileobj(reader, writer)


async def assemble(manifest, target):
    # Only one uncompressed file on disk at a time. No dependency on any ancestor.
    with (
        tempfile.TemporaryDirectory() as tmp,
        zipfile.ZipFile(target, "w") as archive,
    ):
        path = Path(tmp) / "source"
        for name, item, key in entries(manifest):
            await restore_file(key, item, path)
            await run_in_threadpool(_write_member, archive, path, name)
            path.unlink()


def _signature(protocol_id, version_id, expires):
    payload = f"protocol-download:v1:{protocol_id}:{version_id}:{expires}"
    return hmac.digest(config.SECRET_KEY.encode(), payload.encode(), "sha256").hex()


def temporary_url(version):
    # Compatibility for clients fetching a presigned URL without request headers.
    # Only the expiring capability is generated here. No ZIP is stored.
    expires = int(time.time()) + 3600
    signature = _signature(version.protocol_id, version.id, expires)
    origin = config.SITE_URL.rstrip("/")
    return (
        f"{origin}/api/protocols/{version.protocol_id}/source-download/{version.id}"
        f"?expires={expires}&signature={signature}"
    )


def valid_download(protocol_id, version_id, expires, signature):
    return bool(
        expires > time.time()
        and HASH.fullmatch(signature)
        and hmac.compare_digest(signature, _signature(protocol_id, version_id, expires))
    )
