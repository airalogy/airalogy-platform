"""Offline upgrade/recovery only. The running Platform never reads old ZIPs."""

import re
import tempfile
from pathlib import Path
from uuid import UUID

from starlette.concurrency import run_in_threadpool

from app.libs import file_storage as store
from app.services import protocol_sources as sources
from app.services.protocol_exports import extract_package_files


def archive_key(protocol_id, version, uid):
    if not re.fullmatch(r"\d+\.\d+\.\d+", version) or not re.fullmatch(
        r"[a-zA-Z0-9_-]+", uid
    ):
        raise ValueError("Invalid historical Protocol identity")
    return (
        f"protocols/{UUID(str(protocol_id))}/packages/v{version}/{uid}-v{version}.zip"
    )


def _unpack(path, root):
    extract_package_files(path, root, historical=True)
    return sources.scan_files(root)


async def inspect_archive(key):
    """Read all members without storing, parsing or running Protocol code."""
    with tempfile.TemporaryDirectory() as folder:
        original = Path(folder) / "original.zip"
        await sources.download_source(key, original)
        files = await run_in_threadpool(_unpack, original, original.parent / "source")
        return files, await run_in_threadpool(sources.digest, original)


async def verify_manifest(manifest, destination):
    """Exercise the actual download, CRC, path set, byte counts and each digest."""
    await sources.assemble(manifest, destination)
    with tempfile.TemporaryDirectory() as folder:
        files = await run_in_threadpool(_unpack, destination, Path(folder) / "check")
    if files != manifest["files"]:
        raise ValueError("Reconstructed Protocol does not match its manifest")


async def migrate_archive(project_id, key):
    # No executor and no mutable runtime cache. Retry after transaction rollback
    # may reuse already-written objects, but must verify every one again.
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        original = root / "original.zip"
        await sources.download_source(key, original)
        files = await run_in_threadpool(_unpack, original, root / "source")
        manifest = await sources.persist_sources(project_id, root / "source")
        if manifest["files"] != files:
            raise ValueError("Source changed during migration")
        await verify_manifest(manifest, root / "roundtrip.zip")
        return manifest


async def check_archive(key, manifest):
    files, sha = await inspect_archive(key)
    if files != manifest["files"]:
        raise ValueError("Historical archive differs from the stored sources")
    return sha


async def verify_version(version, project_id, *, materialize=False):
    manifest = version.source_manifest
    if not manifest or manifest["project"] != str(project_id):
        raise ValueError(f"Invalid source scope for Protocol version {version.id}")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "verified.zip"
        await verify_manifest(manifest, path)
        if materialize:
            key = archive_key(version.protocol_id, version.version, version.uid)
            if not await store.object_exists(key):
                await store.upload_file(key, str(path), content_type="application/zip")
            # Never overwrite a surviving original, even if its bytes differ.
            await check_archive(key, manifest)


async def redundant_objects(version):
    """Return only old objects proven identical to the current immutable files."""
    manifest = version.source_manifest
    key = archive_key(version.protocol_id, version.version, version.uid)
    objects = {}
    if await store.object_exists(key):
        objects[key] = await check_archive(key, manifest)
    # Old package_files requests could also cache individual media objects.
    prefix = key.rsplit("/", 1)[0] + "/files/"
    for obj in await store.list_dir(prefix, recursive=True):
        name = getattr(obj, "object_name", None) or obj.key
        item = manifest["files"].get(name.removeprefix(prefix))
        if not name.startswith(prefix) or not item:
            continue
        with tempfile.TemporaryDirectory() as folder:
            await sources.restore_file(name, item, Path(folder) / "copy")
        objects[name] = item["sha256"]
    return objects
