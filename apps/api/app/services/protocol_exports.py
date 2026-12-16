"""Export the immutable source package, never the executor's mutable directory."""

import shutil
import stat
import zipfile
from pathlib import Path, PurePosixPath

from airalogy.archive import pack_protocol_archive, validate_archive
from airalogy.markdown import extract_assigner_blocks

MAX_PACKAGE_BYTES = 100 * 1024 * 1024
MAX_PACKAGE_FILES = 4096


def inline_assigner_source(aimd: str) -> str:
    blocks = extract_assigner_blocks(aimd)
    code = (
        block.get("code", "") if isinstance(block, dict) else block for block in blocks
    )
    return "\n\n".join(part for part in code if part)


def extract_package_files(source, target: Path, *, historical=False):
    """Only unwrap one exact root. Never normalize ambiguous member names."""
    if (
        isinstance(source, Path)
        and source.stat().st_size > MAX_PACKAGE_BYTES
        and not historical
    ):
        raise ValueError("Protocol package exceeds export size limit")
    target.mkdir()
    with zipfile.ZipFile(source) as archive:
        members = archive.infolist()
        if (
            len(members) > MAX_PACKAGE_FILES
            or sum(m.file_size for m in members) > MAX_PACKAGE_BYTES
        ):
            raise ValueError("Protocol package exceeds export limits")
        for member in members:
            name = member.filename.removesuffix("/")
            path = PurePosixPath(name)
            if (
                member.filename != member.orig_filename
                or not path.parts
                or path.is_absolute()
                or str(path) != name
                or ".." in path.parts
                or "\\" in name
                or any(ord(char) < 32 for char in name)
                or stat.S_ISLNK(member.external_attr >> 16)
                or (member.is_dir() and member.file_size)
                or member.flag_bits & 1
            ):
                raise ValueError("Unsafe Protocol package member")
        files = [m for m in members if not m.is_dir()]
        roots = [
            PurePosixPath(m.filename).parent
            for m in files
            if PurePosixPath(m.filename).name == "protocol.aimd"
        ]
        if len(roots) != 1:
            raise ValueError("Expected one Protocol root")
        root = roots[0]
        seen = set()
        for member in files:
            path = PurePosixPath(member.filename)
            if not path.is_relative_to(root):
                raise ValueError("File outside Protocol root")
            relative = path.relative_to(root)
            if relative in seen:
                raise ValueError("Duplicate Protocol package member")
            seen.add(relative)
            # Migration must account for every file (including old generated
            # models). Hidden files are blocked by the source index, never skipped.
            if not historical and (
                any(
                    part.startswith(".") or part == "__pycache__"
                    for part in relative.parts
                )
                or relative.name == "tmp_aimd_model.py"
                or relative.suffix in {".pyc", ".log"}
            ):
                continue
            destination = target / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(member) as reader, destination.open("xb") as writer:
                shutil.copyfileobj(reader, writer)


def extract_protocol_source(source: Path, target: Path):
    extract_package_files(source, target)
    # Older Platform versions persisted the exact inline Python extraction too.
    # Remove only a provably redundant generated copy, never independent code.
    assigner = target / "assigner.py"
    generated = inline_assigner_source(
        (target / "protocol.aimd").read_text(encoding="utf-8")
    )
    if (
        generated.strip()
        and assigner.is_file()
        and assigner.read_text(encoding="utf-8").strip() == generated.strip()
    ):
        assigner.unlink()


def zip_protocol_source(target: Path, output: Path):
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(target.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(target).as_posix())
    return output


def build_protocol_export(source: Path, workspace: Path, output_format: str) -> Path:
    if output_format not in {"aira", "zip"}:
        raise ValueError("Unsupported Protocol export format")
    target = workspace / "protocol"
    extract_protocol_source(source, target)
    output = workspace / f"protocol.{output_format}"
    if output_format == "aira":
        pack_protocol_archive(target, output)
        valid, errors = validate_archive(output)
        if not valid:
            raise ValueError("Invalid Protocol archive: " + "; ".join(map(str, errors)))
    else:
        zip_protocol_source(target, output)
    return output
