"""Reject private deployment material without printing matching paths or values."""
import argparse
import subprocess
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
MARKERS = (
    r"-----BEGIN ([A-Z0-9]+ )?PRIVATE KEY-----"
    r"|gh[pousr]_[[:alnum:]]{35,}|AKIA[A-Z0-9]{16}"
)


def forbidden(name):
    path = PurePosixPath(name.lower())
    filename = path.name
    return (
        ".private" in path.parts
        or "backups" in path.parts
        or filename == "airalogy-preview.json" or filename.endswith(".airalogy-preview.json")
        or filename in {"id_rsa", "id_ed25519", ".netrc", ".pgpass", "credentials.json"}
        or filename.endswith((".key", ".pem", ".p12", ".pfx", ".dump", ".sql.gz", ".tar.enc"))
        or (filename.startswith(".env.") and filename != ".env.example")
        or (filename.endswith(".env") and name != "deploy/object-storage/sources.env")
    )


def check(staged):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT)

    names = git("ls-files", "-z") if staged else git("ls-tree", "-rz", "--name-only", "HEAD")
    if any(forbidden(p.decode("utf8", "surrogateescape")) for p in names.split(b"\0") if p):
        raise ValueError("Private deployment path in Git. Remove it from the index before sharing.")

    for path, rules in {
        ".dockerignore": {"**/.private", "**/.env", "**/.env.*", "**/*.pem", "**/*.key"},
        "apps/api/.dockerignore": {"**/.private", "**/.env", "**/.env.*", "**/*.pem", "**/*.key"},
    }.items():
        data = git("show", (":" if staged else "HEAD:") + path).decode()
        entries = {line.strip().rstrip("/") for line in data.splitlines()}
        if not rules <= entries or any(
            line.startswith("!") and line not in {"!.env.example", "!**/.env.example"}
            for line in entries
        ):
            raise ValueError("Review private file exclusions in " + path)

    def scan(*pattern):
        args = ["git", "grep", "-I", "-q", *(["--cached"] if staged else []),
                *pattern, *([] if staged else ["HEAD"]), "--"]
        result = subprocess.run(args, cwd=ROOT, stderr=subprocess.DEVNULL)
        if result.returncode == 0:
            raise ValueError("Possible private data in tracked content. Review locally before sharing.")
        if result.returncode != 1:
            raise ValueError("Private data check could not complete")

    scan("-E", "-e", MARKERS)
    local = subprocess.run(["git", "config", "--local", "--get", "airalogy.privatePatterns"],
                           cwd=ROOT, capture_output=True)
    if local.returncode == 0:
        path = Path(local.stdout.decode().strip())
        if not path.is_absolute() or not path.is_file() or not path.read_bytes().strip():
            raise ValueError("Local private pattern file unavailable")
        scan("-F", "-f", str(path))
    elif local.returncode != 1:
        raise ValueError("Local configuration unavailable")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--staged", action="store_true")
    try:
        check(parser.parse_args().staged)
    except ValueError as error:
        raise SystemExit(str(error)) from None
