"""Local preview. A trusted checkout may opt into an external snapshot provider."""
import asyncio
import contextlib
import fcntl
import hashlib
import json
import os
import re
import secrets
import selectors
import signal
import stat
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import asyncpg

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
API = ROOT / "apps/api"
sys.path.insert(0, str(HERE))
from structure import Structure  # noqa: E402
from private_data import PrivateSnapshot  # noqa: E402

BASE = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "airalogy/preview"
SLOT = hashlib.sha256(str(ROOT).encode()).hexdigest()[:16]
WORK = BASE / SLOT
ACTIVE = WORK / "active.json"
STOP = BASE / "stop"
INBOX = BASE / "airalogy-preview.json"
LIMIT = 12 * 1024 * 1024
FETCH_TIMEOUT = 75
LOCAL = "127.0.0.1"


class PreviewError(Exception):
    pass


def read_private(path, limit=LIMIT):
    # Don't follow a link to another file, open a FIFO or echo malformed input.
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as source:
        info = os.fstat(source.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise PreviewError("Use an owner-only regular file (chmod 600).")
        value = source.read(limit + 1)
        if len(value) > limit:
            raise PreviewError("Preview file exceeds the size limit.")
        return value


def validate_structure(raw):
    data = Structure.model_validate_json(raw)
    data.check()
    return data


def read_structure(path):
    try:
        return validate_structure(read_private(path))
    except FileNotFoundError:
        raise PreviewError("No local airalogy-preview.json. See the local preview guide. No connection attempted.") from None
    except (ValueError, OSError):
        raise PreviewError("Invalid private structure file. No data imported.") from None


def private_provider():
    # The opt-in is per checkout. Only a genuinely absent configuration means
    # offline mode. A broken link, wrong owner or invalid config must fail closed.
    config = WORK / "source.airalogy-preview.json"
    try:
        config.lstat()
    except FileNotFoundError:
        return None
    try:
        source = json.loads(read_private(config, 4096))
        if not isinstance(source, dict):
            raise ValueError
        mode = source.pop("mode", "structure")
        if mode not in ("structure", "private") or set(source) != {"checkout", "provider"} or source["checkout"] != str(ROOT):
            raise ValueError
        provider = Path(source["provider"])
        if (not provider.is_absolute() or provider.resolve(strict=True) != provider
                or provider.is_relative_to(ROOT)):
            raise ValueError
        for entry, file_type in ((provider.parent, stat.S_IFDIR), (provider, stat.S_IFREG)):
            info = entry.lstat()
            if (stat.S_IFMT(info.st_mode) != file_type or info.st_uid != os.getuid()
                    or stat.S_IMODE(info.st_mode) != 0o700):
                raise ValueError
        return provider, mode
    except (OSError, RuntimeError, ValueError, TypeError, KeyError):
        raise PreviewError("Invalid private preview provider. No snapshot imported.") from None


def provider_output(provider, request, private=False):
    # Keep secrets out of the child environment and diagnostics out of logs.
    # Bound the stream, including the time spent waiting for a child to exit.
    env = {"PATH": os.defpath, "HOME": str(Path.home())}
    if "SSH_AUTH_SOCK" in os.environ:
        env["SSH_AUTH_SOCK"] = os.environ["SSH_AUTH_SOCK"]
    header = request.encode("ascii") + b"\n"
    deadline = time.monotonic() + FETCH_TIMEOUT
    with subprocess.Popen(
        [str(provider), request] + (["--private"] if private else []), cwd=ROOT, env=env, start_new_session=True,
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    ) as child, selectors.DefaultSelector() as selector:
        try:
            selector.register(child.stdout, selectors.EVENT_READ)
            raw = bytearray()
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not selector.select(remaining):
                    raise TimeoutError
                chunk = os.read(child.stdout.fileno(), 65536)
                if not chunk:
                    break
                if len(raw) + len(chunk) > LIMIT + len(header):
                    raise ValueError
                raw.extend(chunk)
            if child.wait(timeout=deadline - time.monotonic()) or not raw.startswith(header):
                raise ValueError
            return raw[len(header):]
        finally:
            if child.poll() is None:
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(child.pid, signal.SIGKILL)


def sync_structure(offline=False, structure_only=False):
    provider = None if offline else private_provider()
    if provider is None:
        print("Importing the local snapshot file.", flush=True)
        return read_structure(INBOX)
    provider, mode = provider
    private = mode == "private" and not structure_only
    print("Requesting a fresh private work snapshot…" if private else "Requesting a fresh structural snapshot…", flush=True)
    start = datetime.now(UTC).date()
    try:
        raw = provider_output(provider, secrets.token_hex(16), private)
        if private:
            data = PrivateSnapshot.model_validate_json(raw)
            data.check()
            day = data.structure.day
        else:
            data = validate_structure(raw)
            day = data.day
        # The exporter uses UTC. Allow a request to cross midnight.
        if day not in (start, datetime.now(UTC).date()):
            raise ValueError
        return data
    except (OSError, ValueError, subprocess.TimeoutExpired):
        raise PreviewError("Private snapshot unavailable or invalid. No fallback or import.") from None


def process_env():
    # Do not forward shells' deploy, cloud, proxy, database or VITE_* settings.
    return {k: os.environ[k] for k in ("HOME", "PATH", "TMPDIR", "LANG", "LC_ALL", "USER") if k in os.environ}


def guard():
    if any(os.environ.get(k) for k in (
        "DATABASE_URL", "REDIS_URL", "MINIO_ENDPOINT", "DOCKER_HOST", "DOCKER_CONTEXT",
        "VITE_API_BASE_URL", "PGHOST", "PGSERVICE", "AIRALOGY_ENDPOINT",
    )) or os.environ.get("APP_ENV") == "production" or os.environ.get("CI"):
        raise PreviewError("Refusing existing service overrides or CI. Start in a clean local shell.")
    if (not BASE.is_absolute() or BASE.resolve().is_relative_to(ROOT)
            or any((parent / ".git").exists() for parent in [BASE.resolve(), *BASE.resolve().parents])):
        raise PreviewError("Use a private local data directory outside the checkout.")


def storage():
    for path in (BASE, WORK):
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
        if path.is_symlink() or path.stat().st_uid != os.getuid() or path.stat().st_mode & 0o077:
            raise PreviewError("Preview storage must be private (chmod 700).")


def credentials():
    keyfile = BASE / "keys.json"
    if not keyfile.exists():
        with keyfile.open("x") as f:
            json.dump({name: secrets.token_hex(32) for name in
                       ("DB", "CACHE", "STORAGE", "SECRET", "AES", "INNER")}, f)
    keys = json.loads(read_private(keyfile, 2048))
    if set(keys) != {"DB", "CACHE", "STORAGE", "SECRET", "AES", "INNER"} or not all(
        re.fullmatch("[0-9a-f]{64}", value) for value in keys.values()
    ):
        raise PreviewError("Invalid local credentials.")
    return keys


def docker(keys):
    env = process_env()
    # Resolve the active context once, then pin this invocation to a local socket.
    endpoint = subprocess.check_output(
        ["docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"],
        env=env, text=True, stderr=subprocess.DEVNULL,
    ).strip()
    if not endpoint.startswith("unix:///"):
        raise PreviewError("A local Docker socket is required.")
    env["DOCKER_HOST"] = endpoint
    for name in ("DB", "CACHE", "STORAGE"):
        env[f"PREVIEW_{name}_PASSWORD"] = keys[name]

    def compose(*args):
        result = subprocess.run(
            ["docker", "compose", "--env-file", os.devnull, "-p", "airalogy-local-preview",
             "-f", str(HERE / "compose.yml"), *args], cwd=HERE, env=env,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
        )
        if result.returncode:
            raise PreviewError("Could not run the local Compose stack. Check Docker, image availability and ports.")
        return result.stdout.strip()
    return compose


def runtime(keys, name):
    if not re.fullmatch(rf"preview_{SLOT}_(?:p_)?[0-9a-f]{{12}}", name):
        raise PreviewError("Database does not belong to this worktree.")
    folder = WORK / name
    (folder / "protocols").mkdir(mode=0o700, parents=True, exist_ok=True)
    private = "_p_" in name
    return dict(
        process_env(), LOCAL_PREVIEW="1", APP_ENV="development", DEPLOYMENT_MODE="single_organization",
        SINGLE_ORGANIZATION_UID="dev_lab", SINGLE_ORGANIZATION_NAME="Local Preview",
        SINGLE_ORGANIZATION_TYPE="company", ORGANIZATION_STRUCTURE_MODE="structured", SIGNUP_MODE="disabled" if private else "invite_only",
        SITE_URL=f"http://{LOCAL}:3172", AIRALOGY_ENDPOINT=f"http://{LOCAL}:4172",
        DATABASE_URL=f"postgresql+asyncpg://preview:{keys['DB']}@{LOCAL}:55472/{name}",
        REDIS_URL=f"redis://:{keys['CACHE']}@{LOCAL}:56472/0",
        STORAGE_BACKEND="minio", MINIO_ENDPOINT=f"{LOCAL}:59472", MINIO_PROXY_PATH=f"http://{LOCAL}:59472",
        MINIO_BUCKET=name.replace("_", "-"), MINIO_ACCESS_KEY="preview", MINIO_SECRET_KEY=keys["STORAGE"],
        SECRET_KEY=hashlib.sha256((keys["SECRET"] + name).encode()).hexdigest() if private else keys["SECRET"], AES_KEY=keys["AES"], INNER_API_KEY=keys["INNER"],
        PROTOCOL_DIR=str(folder / "protocols"), LOG_FILE=str(folder / "api.log"), LOG_REQUEST_BODIES="false",
        AI_ENABLED="false", SMS_LOGIN_ENABLED="false", RESEARCH_EMAIL_NOTIFICATIONS_ENABLED="false",
        NO_PROXY="127.0.0.1,localhost",
    )


def web_env(day):
    if day and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        raise PreviewError("Invalid snapshot date.")
    return dict(process_env(), CI="1", LOCAL_PREVIEW="1", VITE_SERVICE_ENV="dev", VITE_HTTP_PROXY="Y",
                VITE_API_BASE_URL=f"http://{LOCAL}:4172", VITE_SITE_ORIGIN=f"http://{LOCAL}:3172",
                VITE_MINIO_BASE_URL=f"http://{LOCAL}:59472", VITE_DEPLOYMENT_MODE="single_organization",
                VITE_GA_ID="", VITE_PREVIEW_DAY=day or "demo")


async def create_db(keys, name):
    db = await asyncpg.connect(host=LOCAL, port=55472, user="preview", password=keys["DB"], database="postgres", ssl=False)
    try:
        await db.execute(f'CREATE DATABASE "{name}"')
    finally:
        await db.close()


def prepare(keys, data, compose):
    previous = json.loads(read_private(ACTIVE, 2048)) if ACTIVE.exists() else None
    fresh = data is not None or previous is None
    private = data if isinstance(data, PrivateSnapshot) else None
    if private:
        data = private.structure
    marker = "p_" if private else ""
    name = f"preview_{SLOT}_{marker}{secrets.token_hex(6)}" if fresh else previous["name"]
    day = data.day.isoformat() if data else "" if fresh else previous["day"]
    api = runtime(keys, name)
    web = web_env(day)
    password = None
    if "_p_" in name:
        if not private:
            provider = private_provider()
            if not provider or provider[1] != "private":
                raise PreviewError("This private preview requires its original checkout opt-in.")
        web["VITE_PRIVATE_PREVIEW"] = "1"
        login = WORK / name / "login.airalogy-preview.json"
        if private:
            password = "Aa1!" + secrets.token_hex(14)
            with login.open("x") as file:
                json.dump({"username": "dev_owner", "password": password}, file)
        else:
            read_private(login, 1024)
    if fresh:
        asyncio.run(create_db(keys, name))
    result = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=API,
                            env=api, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if result.returncode:
        raise PreviewError("Migration failed. No snapshot switch. Check the local schema and database image.")
    compose("exec", "-T", "files", "mc", "mb", "--ignore-existing", "preview/" + api["MINIO_BUCKET"])
    if data:
        # This invocation exits after the import. Run the app only in the isolated environment.
        os.environ.clear()
        os.environ.update(api)
        sys.path.insert(0, str(API))
        from structure import populate
        asyncio.run(populate(data, private, password))
    if fresh:
        if previous:
            (WORK / "previous.json").write_text(json.dumps(previous))
        temp = WORK / "active.tmp"
        temp.write_text(json.dumps({"name": name, "day": day}))
        temp.replace(ACTIVE)
    return api, web


def serve(api, web):
    subprocess.run(["pnpm", "dev:prepare"], cwd=ROOT, env=process_env(), check=True)
    commands = [
        (API, api, [sys.executable, "-m", "uvicorn", "app.main:app", "--host", LOCAL,
                    "--port", "4172", "--reload", "--reload-dir", "app"]),
        (ROOT / "apps/web", web, ["pnpm", "exec", "vite", "--host", LOCAL, "--port", "3172", "--strictPort"]),
    ]
    children = []
    try:
        for cwd, env, argv in commands:
            children.append(subprocess.Popen(argv, cwd=cwd, env=env, start_new_session=True))
        print("Local preview · http://127.0.0.1:3172 · Ctrl+C or pnpm dev:stop", flush=True)
        while not STOP.exists():
            if any(child.poll() is not None for child in children):
                raise PreviewError("Preview process stopped unexpectedly.")
            time.sleep(0.35)
    finally:
        for child in children:
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGTERM)
        for child in children:
            try:
                child.wait(timeout=12)
            except subprocess.TimeoutExpired:
                os.killpg(child.pid, signal.SIGKILL)
                child.wait()


def allow_organization_ai(api):
    # Only the serving process for an authenticated private copy may use the
    # organization settings. Do not forward a provider or a key from the shell.
    if "_p_" not in api["DATABASE_URL"].rsplit("/", 1)[-1] or api["SIGNUP_MODE"] != "disabled":
        raise PreviewError("--aira requires an existing private copy. Use pnpm dev:local without it.")
    api.pop("AI_ENABLED")
    api["LOCAL_PREVIEW_ORGANIZATION_AI"] = "1"


def main(command, *flags):
    options = {"start": [(), ("--aira",)], "sync": [(), ("--offline",), ("--structure",)], "stop": [()]}
    if flags not in options.get(command, []):
        raise PreviewError("Invalid command.")
    os.umask(0o077)
    guard()
    storage()
    with (BASE / "running.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            if command != "stop":
                raise PreviewError("Preview busy. Use pnpm dev:stop before switching worktrees or refreshing.") from None
            STOP.touch()
            fcntl.flock(lock, fcntl.LOCK_EX)
            return
        STOP.unlink(missing_ok=True)
        data = sync_structure(offline="--offline" in flags, structure_only="--structure" in flags) if command == "sync" else None
        if flags == ("--aira",) and not ACTIVE.exists():
            raise PreviewError("--aira requires an existing private copy.")
        keys = credentials()
        compose = docker(keys)
        if command == "stop":
            compose("stop")
            return
        if command == "start" and not (ROOT / "node_modules").exists():
            raise PreviewError("Run pnpm install --frozen-lockfile first.")
        print("Preparing the private local preview…", flush=True)
        try:
            compose("up", "-d", "--wait")
            for service, internal, host in (("db", "5432", 55472), ("cache", "6379", 56472), ("files", "9200", 59472)):
                if compose("port", service, internal) != f"{LOCAL}:{host}":
                    raise PreviewError("Unexpected service binding.")
            api, web = prepare(keys, data, compose)
            if data:
                if isinstance(data, PrivateSnapshot):
                    print(f"Private preview: {len(data.names)} members, {len(data.people)} participants, {len(data.events)} events.")
                    data = data.structure
                print(f"Snapshot {data.day}: {len(data.projects)} projects, {len(data.items)} items. Run pnpm dev:local.")
            else:
                if flags == ("--aira",):
                    allow_organization_ai(api)
                    print("Aira allowed for this session. Prompts and context may leave this computer.", flush=True)
                serve(api, web)
        finally:
            compose("stop")


if __name__ == "__main__":
    try:
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
        main(*sys.argv[1:])
    except KeyboardInterrupt:
        pass
    except PreviewError as error:
        sys.exit(str(error))
    except Exception as error:
        # Connection errors and validation exceptions can contain credentials or data.
        sys.exit(f"Local preview failed ({type(error).__name__}). No source details printed.")
