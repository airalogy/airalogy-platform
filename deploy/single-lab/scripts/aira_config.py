"""One-time, value-preserving Aira .env migration. Never source or log the file."""

import argparse
import os
import re
import sys
import tempfile
from pathlib import Path

RENAMES = {
    "MASTERBRAIN_" + key: "AIRA_" + key
    for key in (
        "CALL_MODE", "OPENCODE_BIN", "OPENCODE_DIR", "OPENCODE_STARTUP_TIMEOUT_SECONDS",
        "CODE_EDIT_IDLE_TIMEOUT_SECONDS", "CODE_EDIT_MAX_MANAGED_RUNTIMES",
        "CODE_EDIT_MAX_MANAGED_RUNTIMES_PER_NAMESPACE",
    )
}
KEYS = set(RENAMES) | set(RENAMES.values())
ASSIGNMENT = re.compile(r"^[ \t]*(?:export[ \t]+)?([A-Za-z_][A-Za-z_0-9]*)[ \t]*=[ \t]*(.*)$")


def quoted_end(text, quote):
    # An even number of backslashes leaves the closing quote unescaped.
    return re.search(r"(?<!\\)(?:\\\\)*(" + quote + r")[ \t]*(?:#.*)?$", text)


def assignments(lines):
    """A quoted multiline secret can itself contain text that looks like an assignment."""
    quote = None
    for i, line in enumerate(lines):
        if quote:
            if quoted_end(line.rstrip("\r\n"), quote):
                quote = None
            continue
        match = ASSIGNMENT.match(line.rstrip("\r\n"))
        if not match:
            continue
        key, value = match.groups()
        if value.startswith(("'", '"')):
            if not quoted_end(value[1:], value[0]):
                if key in KEYS:
                    raise ValueError(f"Unsupported multiline setting {key}")
                quote = value[0]
                continue
        yield i, key, match.start(1), value
    if quote:
        raise ValueError("Unclosed quoted environment setting")


def settings(lines):
    found = {}
    for i, key, start, value in assignments(lines):
        if key not in KEYS:
            continue
        if key in found:
            raise ValueError(f"Duplicate setting {key}. Keep one assignment before upgrading.")
        found[key] = (i, start, value)
    return found


def literal(value):
    if value.startswith(("'", '"')):
        end = quoted_end(value[1:], value[0])
        if not end:
            raise ValueError("Unclosed quoted setting")
        return value[1:1 + end.start(1)]
    return re.split(r"[ \t]+#", value, maxsplit=1)[0].strip()


def migrate(lines):
    fields = settings(lines)
    result = lines.copy()
    for old, new in RENAMES.items():
        if old not in fields:
            continue
        i, offset, raw = fields[old]
        if new in fields:
            other = fields[new][2]
            if raw != other and ("$" in raw + other or literal(raw) != literal(other)):
                raise ValueError(f"Conflicting settings {old} and {new}. Keep the intended value under {new}.")
            result[i] = ""
        else:
            result[i] = lines[i][:offset] + new + lines[i][offset + len(old):]
    if result != lines:
        for _, key, _, raw in assignments(result):
            if not raw.startswith("'") and re.search(r"\$\{?MASTERBRAIN_\w+", raw.split(" #", 1)[0]):
                raise ValueError(f"Update the legacy variable reference in {key} before migration.")
    mode = fields.get("AIRA_CALL_MODE") or fields.get("MASTERBRAIN_CALL_MODE")
    # The API ignores empty environment values and uses its package default.
    if mode and literal(mode[2]).strip().lower() not in {"", "package", "external"}:
        raise ValueError("AIRA_CALL_MODE must be package or external")
    return result


def rollback(lines, previous):
    """Recover the key names expected by the previous image, keeping unrelated edits."""
    before = settings(previous)
    current = settings(lines)
    result = lines.copy()
    for old, new in RENAMES.items():
        if old not in before or old in current or new not in current:
            continue
        i, offset, _ = current[new]
        legacy = lines[i][:offset] + old + lines[i][offset + len(new):]
        result[i] = legacy if new not in before else legacy.rstrip("\r\n") + "\n" + lines[i]
    return result


def write_private(stream, data):
    os.fchmod(stream.fileno(), 0o600)
    stream.write(data)
    stream.flush()
    os.fsync(stream.fileno())


def replace(path, original, data):
    if data == original:
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        try:
            write_private(tmp, data)
            if path.read_bytes() != original:
                raise ValueError("Configuration changed during migration. Retry with the updated file.")
            os.replace(tmp.name, path)
        finally:
            if os.path.exists(tmp.name):
                os.unlink(tmp.name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--require-current", action="store_true")
    modes.add_argument("--apply", type=Path, metavar="NEW_BACKUP_FILE")
    modes.add_argument("--stage", type=Path, metavar="PRIVATE_DIR")
    modes.add_argument("--commit", type=Path, metavar="STAGED_ENV")
    modes.add_argument("--rollback-from", type=Path, metavar="VERIFIED_ENV")
    parser.add_argument("--release-keys", nargs="+", default=[])
    args = parser.parse_args()
    path = args.file.resolve(strict=True)
    original = path.read_bytes()
    lines = original.decode("utf-8").splitlines(keepends=True)
    if args.rollback_from:
        prior = args.rollback_from.read_bytes().decode("utf-8").splitlines(keepends=True)
        replace(path, original, "".join(rollback(lines, prior)).encode())
        return
    result = migrate(lines)
    migrated = "".join(result).encode()
    if args.stage:
        if result != lines:
            with tempfile.NamedTemporaryFile(dir=args.stage, prefix=".aira-", delete=False) as tmp:
                try:
                    write_private(tmp, migrated)
                except BaseException:
                    os.unlink(tmp.name)
                    raise
                print(tmp.name)
        return
    if args.commit or args.release_keys:
        if args.commit and args.commit.read_bytes() != migrated:
            raise ValueError("Deployment configuration changed after staging. Cannot activate.")
        if args.release_keys:
            # Commit the release identity and the new keys in one atomic rename.
            for i, key, _, _ in assignments(result):
                if key in args.release_keys:
                    result[i] = ""
            text = "".join(result)
            if text and not text.endswith("\n"):
                text += "\n"
            text += "".join(f"{key}={os.environ[key]}\n" for key in args.release_keys)
            migrated = text.encode()
        replace(path, original, migrated)
        return
    if result == lines:
        if not args.require_current:
            print("Aira settings are current. No changes needed.", file=sys.stderr)
        return
    if args.require_current:
        raise ValueError("Legacy Aira settings found. Run platformctl upgrade or migrate-aira --apply BACKUP_FILE.")
    if args.apply:
        with args.apply.open("xb") as backup:
            write_private(backup, original)
        replace(path, original, migrated)
        print("Aira settings migrated. The original file is in the specified private backup.", file=sys.stderr)
    else:
        print("Upgrade will migrate Aira settings. The current file is unchanged.", file=sys.stderr)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError) as error:
        sys.exit(f"Aira configuration error: {error}")
