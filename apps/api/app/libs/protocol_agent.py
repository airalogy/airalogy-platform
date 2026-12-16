import asyncio
import errno
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from ipaddress import IPv4Network, ip_address, ip_network
from pathlib import Path
from weakref import WeakValueDictionary

from airalogy_engine import AiralogyEngine

from app.config import config
from app.models.protocol_version import ProtocolVersion
from app.services.protocol_exports import inline_assigner_source
from app.services.protocol_sources import restore_directory
from protocol_assigners import add_client_assigners

_package_locks: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()
logger = logging.getLogger("app")

PROTOCOL_ENGINE_IDLE_SECONDS = 120
PROTOCOL_ENGINE_DEBUG_LOG_FILE = "protocol_debug.log"
SUPPORTED_PROTOCOL_ACTIONS = {
    "get_protocol_info",
    "var_assign",
    "var_validate",
    "import_records",
    "migrate_schema",
    "schema_migrate",
}

_FIELD_KEY_MAP = {
    "var": "vars",
    "quiz": "quizzes",
    "step": "steps",
    "check": "checks",
    "ref_var": "ref_vars",
    "ref_step": "ref_steps",
    "ref_fig": "ref_figs",
    "cite": "cites",
    "assigner": "assigners",
}


@dataclass
class _ProtocolEnginePoolEntry:
    engine: AiralogyEngine
    protocol_path: str
    boxlite_home: str | None
    last_active: float
    active_calls: int = 0
    cleanup_task: asyncio.Task | None = None


_protocol_engine_pool: dict[str, _ProtocolEnginePoolEntry] = {}
_protocol_engine_pool_lock = asyncio.Lock()


def remove_exclude_files(directory):
    """remove exclude files and dirs from a directory"""
    exclude_dirs = {"__pycache__"}
    exclude_files = {".env", ".DS_Store"}
    for root, dirs, files in os.walk(directory, topdown=True):
        for dir in dirs:
            if dir in exclude_dirs or dir.startswith("."):
                shutil.rmtree(os.path.join(root, dir))
        for file in files:
            if file in exclude_files or file.startswith(".") or file.endswith(".pyc"):
                os.remove(os.path.join(root, file))


async def prepare_protocol_package(protocol_version: ProtocolVersion):
    # Concurrent callers must wait for their own complete source, even on a cold cache.
    lock = _package_locks.setdefault(protocol_version.package_name, asyncio.Lock())
    async with lock:
        await download_package(protocol_version)


async def download_package(protocol_version: ProtocolVersion):
    if not protocol_version.source_manifest:
        raise ValueError("Protocol source manifest missing")
    package_name = protocol_version.package_name
    protocol_dir = config.PROTOCOL_DIR
    protocol_path = f"{protocol_dir}/{package_name}"
    if os.path.exists(protocol_path):
        return

    # Publish a complete directory in one rename, including across API workers.
    Path(protocol_dir).mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=protocol_dir) as tmp_dir:
        staged = Path(tmp_dir) / "source"
        await restore_directory(protocol_version.source_manifest, staged)
        assigner = staged / "assigner.py"
        if not assigner.exists():
            generated = inline_assigner_source((staged / "protocol.aimd").read_text(encoding="utf-8"))
            if generated.strip():
                assigner.write_text(generated, encoding="utf-8")
        try:
            staged.rename(protocol_path)
        except OSError as exc:
            if exc.errno not in (errno.EEXIST, errno.ENOTEMPTY) or not Path(protocol_path).is_dir():
                raise


def _protocol_path(package_name: str) -> str:
    return str((Path(config.PROTOCOL_DIR) / package_name).expanduser().resolve())


def _sanitize_env_vars(env_vars: dict | None) -> dict[str, str]:
    if env_vars is None:
        return {}
    return {
        str(key): str(value) for key, value in env_vars.items() if value is not None
    }


def _normalize_protocol_info_result(result: dict) -> dict:
    data = result.get("data")
    if not isinstance(data, dict):
        return result

    fields = data.get("fields")
    if not isinstance(fields, dict):
        return result

    normalized_fields = {
        new_key: fields.get(new_key, fields.get(old_key, []))
        for old_key, new_key in _FIELD_KEY_MAP.items()
    }
    known_keys = set(_FIELD_KEY_MAP) | set(_FIELD_KEY_MAP.values())
    for key, value in fields.items():
        if key not in known_keys:
            normalized_fields[key] = value
    data["fields"] = normalized_fields
    return result


def _loop_time() -> float:
    return asyncio.get_running_loop().time()


async def _stop_protocol_engine_entry(
    key: str, entry: _ProtocolEnginePoolEntry
) -> None:
    started_at = time.perf_counter()
    logger.info(
        "Stopping AiralogyEngine: protocol_path=%s active_calls=%s",
        key,
        entry.active_calls,
    )
    try:
        await entry.engine.stop()
    except Exception:
        logger.exception(
            "Failed to stop AiralogyEngine: protocol_path=%s",
            key,
        )
    logger.info(
        "Stopped AiralogyEngine: protocol_path=%s elapsed_ms=%.2f",
        key,
        (time.perf_counter() - started_at) * 1000,
    )


async def _close_protocol_engine_entry(
    key: str, entry: _ProtocolEnginePoolEntry
) -> None:
    started_at = time.perf_counter()
    logger.info(
        "Closing AiralogyEngine: protocol_path=%s active_calls=%s",
        key,
        entry.active_calls,
    )
    try:
        await entry.engine.close()
    except Exception:
        logger.exception(
            "Failed to close AiralogyEngine: protocol_path=%s",
            key,
        )
    logger.info(
        "Closed AiralogyEngine: protocol_path=%s elapsed_ms=%.2f",
        key,
        (time.perf_counter() - started_at) * 1000,
    )


async def _cleanup_idle_protocol_engine(key: str, expected_last_active: float) -> None:
    try:
        await asyncio.sleep(PROTOCOL_ENGINE_IDLE_SECONDS)
    except asyncio.CancelledError:
        return

    entry_to_close: _ProtocolEnginePoolEntry | None = None
    async with _protocol_engine_pool_lock:
        entry = _protocol_engine_pool.get(key)
        if (
            entry is None
            or entry.active_calls > 0
            or entry.last_active != expected_last_active
        ):
            return
        entry.cleanup_task = None
        entry_to_close = _protocol_engine_pool.pop(key)

    logger.info(
        "AiralogyEngine idle timeout reached: protocol_path=%s idle_seconds=%s",
        key,
        PROTOCOL_ENGINE_IDLE_SECONDS,
    )
    await _stop_protocol_engine_entry(key, entry_to_close)
    await _close_protocol_engine_entry(key, entry_to_close)


async def _acquire_protocol_engine(
    package_name: str,
) -> tuple[str, _ProtocolEnginePoolEntry]:
    protocol_path = _protocol_path(package_name)
    key = protocol_path
    async with _protocol_engine_pool_lock:
        entry = _protocol_engine_pool.get(key)
        if entry is None:
            started_at = time.perf_counter()
            boxlite_home = config.AIRALOGY_ENGINE_BOXLITE_HOME
            logger.info(
                "Creating AiralogyEngine: package_name=%s protocol_path=%s image=%s auto_stop=%s debug=%s",
                package_name,
                protocol_path,
                config.AIRALOGY_ENGINE_IMAGE,
                False,
                config.AIRALOGY_ENGINE_DEBUG,
            )
            entry = _ProtocolEnginePoolEntry(
                engine=AiralogyEngine(
                    protocol_path,
                    boxlite_home=boxlite_home,
                    image=config.AIRALOGY_ENGINE_IMAGE,
                    auto_stop=False,
                ),
                protocol_path=protocol_path,
                boxlite_home=boxlite_home,
                last_active=_loop_time(),
            )
            _protocol_engine_pool[key] = entry
            logger.info(
                "Created AiralogyEngine: package_name=%s protocol_path=%s auto_stop=%s elapsed_ms=%.2f",
                package_name,
                protocol_path,
                False,
                (time.perf_counter() - started_at) * 1000,
            )
        else:
            logger.info(
                "Reusing AiralogyEngine: package_name=%s protocol_path=%s active_calls=%s",
                package_name,
                key,
                entry.active_calls,
            )

        if entry.cleanup_task is not None and not entry.cleanup_task.done():
            entry.cleanup_task.cancel()
        entry.cleanup_task = None
        entry.active_calls += 1
        return key, entry


async def _release_protocol_engine(key: str) -> None:
    async with _protocol_engine_pool_lock:
        entry = _protocol_engine_pool.get(key)
        if entry is None:
            return

        entry.active_calls = max(entry.active_calls - 1, 0)
        entry.last_active = _loop_time()
        if entry.active_calls == 0:
            if entry.cleanup_task is not None and not entry.cleanup_task.done():
                entry.cleanup_task.cancel()
            entry.cleanup_task = asyncio.create_task(
                _cleanup_idle_protocol_engine(key, entry.last_active)
            )


async def close_protocol_engine_pool() -> None:
    entries: list[tuple[str, _ProtocolEnginePoolEntry]]
    async with _protocol_engine_pool_lock:
        entries = list(_protocol_engine_pool.items())
        _protocol_engine_pool.clear()
        for _, entry in entries:
            if entry.cleanup_task is not None and not entry.cleanup_task.done():
                entry.cleanup_task.cancel()
            entry.cleanup_task = None

    logger.info("Closing AiralogyEngine pool: entries=%s", len(entries))
    await asyncio.gather(
        *(_close_protocol_engine_entry(key, entry) for key, entry in entries),
        return_exceptions=True,
    )
    logger.info("Closed AiralogyEngine pool: entries=%s", len(entries))


async def protocol_exec_in_engine(
    action: str,
    package_name: str,
    params: dict | None = None,
) -> dict:
    raw_params = params
    params = {} if params is None else params
    if action not in SUPPORTED_PROTOCOL_ACTIONS:
        return {
            "success": False,
            "message": f"Protocol action `{action}` is not supported by AiralogyEngine protocol_exec",
        }

    key, entry = await _acquire_protocol_engine(package_name)
    protocol_path = _protocol_path(package_name)
    started_at = time.perf_counter()
    try:
        logger.info(
            "Executing AiralogyEngine action: action=%s package_name=%s protocol_path=%s debug=%s log_file=%s",
            action,
            package_name,
            protocol_path,
            config.AIRALOGY_ENGINE_DEBUG,
            PROTOCOL_ENGINE_DEBUG_LOG_FILE,
        )
        if action == "get_protocol_info":
            result = await entry.engine.parse_protocol(
                env_vars=_sanitize_env_vars(params.get("env_vars")),
                debug=config.AIRALOGY_ENGINE_DEBUG,
                log_file=PROTOCOL_ENGINE_DEBUG_LOG_FILE,
            )
            result = _normalize_protocol_info_result(result)
            if result.get("success") and isinstance(result.get("data"), dict):
                data = result["data"]
                # Engine images and Docker/local executors expose the same contract.
                existing = {k: v for k, v in (data.get("assigners") or {}).items() if v.get("runtime") != "client"}
                data["assigners"], graph = add_client_assigners(
                    data.get("aimd", ""), Path(protocol_path) / "assigner.py",
                    existing, (data.get("json_schema") or {}).get("vars", {}),
                )
                if graph is not None:
                    data["assigner_graph"] = graph

        elif action == "var_assign":
            result = await entry.engine.assign_variable(
                var_name=params["var_name"],
                dependent_data=params.get("dependent_data", {}),
                env_vars=_sanitize_env_vars(params.get("env_vars")),
                debug=config.AIRALOGY_ENGINE_DEBUG,
                log_file=PROTOCOL_ENGINE_DEBUG_LOG_FILE,
            )

        elif action == "var_validate":
            result = await entry.engine.validate_variables(
                raw_params,
                debug=config.AIRALOGY_ENGINE_DEBUG,
                log_file=PROTOCOL_ENGINE_DEBUG_LOG_FILE,
            )

        elif action == "import_records":
            result = await entry.engine.import_records(
                input_filename=params["input_filename"],
                input_format=params.get("input_format", "auto"),
                allow_extra_var_fields=bool(
                    params.get("allow_extra_var_fields", False)
                ),
                require_complete_quiz=bool(params.get("require_complete_quiz", False)),
                include_template_defaults=bool(
                    params.get("include_template_defaults", True)
                ),
                validate_model_sync=bool(params.get("validate_model_sync", True)),
                env_vars=_sanitize_env_vars(params.get("env_vars")),
                debug=config.AIRALOGY_ENGINE_DEBUG,
                log_file=PROTOCOL_ENGINE_DEBUG_LOG_FILE,
            )

        elif action == "migrate_schema":
            result = await entry.engine.migrate_schema(
                data=params["data"],
                manifest=params["manifest"],
                debug=config.AIRALOGY_ENGINE_DEBUG,
                log_file=PROTOCOL_ENGINE_DEBUG_LOG_FILE,
            )

        elif action == "schema_migrate":
            result = await entry.engine.migrate_schema(
                data=params.get("data", {}),
                manifest=params.get("manifest", {}),
                debug=config.AIRALOGY_ENGINE_DEBUG,
                log_file=PROTOCOL_ENGINE_DEBUG_LOG_FILE,
            )

        else:
            result = {
                "success": False,
                "message": f"Protocol action `{action}` is not supported by AiralogyEngine protocol_exec",
            }

        logger.info(
            "Executed AiralogyEngine action: action=%s package_name=%s success=%s elapsed_ms=%.2f message=%s",
            action,
            package_name,
            result.get("success") if isinstance(result, dict) else None,
            (time.perf_counter() - started_at) * 1000,
            result.get("message") if isinstance(result, dict) else None,
        )
        return result
    except Exception as e:
        logger.exception(
            "AiralogyEngine action failed: action=%s package_name=%s elapsed_ms=%.2f",
            action,
            package_name,
            (time.perf_counter() - started_at) * 1000,
        )
        return {
            "success": False,
            "message": str(e),
            "error_type": type(e).__name__,
        }
    finally:
        await _release_protocol_engine(key)


def _docker_network_args(name: str) -> list[str]:
    if not name:
        return ["--add-host=airalogy-server-host:host-gateway"]
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}", name) or name in {"bridge", "host", "none"}:
        raise ValueError("Expected a named executor bridge")
    fields = '{"name":{{json .Name}},"id":{{json .Id}},"driver":{{json .Driver}},"scope":{{json .Scope}},"pools":{{json .IPAM.Config}}}'
    inspected = subprocess.run(
        ["docker", "network", "inspect", "--format", fields, name],
        check=True, capture_output=True, timeout=10,
    )
    network = json.loads(inspected.stdout)
    if network["name"] != name or network["driver"] != "bridge" or network["scope"] != "local":
        raise ValueError("Executor network must be a local bridge")
    if not re.fullmatch(r"[0-9a-f]{64}", network["id"]):
        raise ValueError("Missing executor bridge identity")
    pools = [(ip_network(pool["Subnet"]), pool.get("Gateway")) for pool in network["pools"]]
    ipv4_pools = [(subnet, gateway) for subnet, gateway in pools if isinstance(subnet, IPv4Network)]
    if len(ipv4_pools) != 1:
        raise ValueError("Executor bridge requires one IPv4 subnet")
    subnet, gateway_address = ipv4_pools[0]
    private = ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
    gateway = ip_address(gateway_address)
    if (not any(subnet.subnet_of(IPv4Network(block)) for block in private)
            or subnet.prefixlen > 29 or gateway not in subnet or gateway in {subnet.network_address, subnet.broadcast_address}):
        raise ValueError("Invalid private executor bridge gateway")
    # Pin the inspected network ID so a concurrent network replacement fails closed.
    return [f"--network={network['id']}", f"--add-host=airalogy-server-host:{gateway}"]


async def protocol_exec(action: str, package_name: str, params: dict = {}) -> dict:
    # Migration transforms are never executed in the host process because they
    # are user-packaged code. AiralogyEngine injects no secrets for this action.
    if action == "migrate_schema":
        return await protocol_exec_in_engine(action, package_name, params)
    # 创建子进程
    if config.PROTOCOL_RUN_ENV == "engine":
        return await protocol_exec_in_engine(action, package_name, params)
    elif config.PROTOCOL_RUN_ENV == "docker":
        try:
            network_args = await asyncio.to_thread(_docker_network_args, config.AIRALOGY_PROTOCOL_EXECUTOR_NETWORK)
        except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
            logger.error("Configured Protocol executor bridge is unavailable")
            return {
                "success": False,
                "error_type": "ProtocolExecutorNetworkUnavailable",
                "message": "Keep your draft. Ask an operator to verify the configured Protocol executor network.",
            }
        cmd = [
            "docker",
            "run",
            "--rm",
            "--pull=never",
            "--cpus=1",
            "--memory=512m",
            *network_args,
            "-v",
            f"{os.getcwd()}/protocol_executor.py:/home/deploy/app/protocol_executor.py",
            "-v",
            f"{os.getcwd()}/protocol_assigners.py:/home/deploy/app/protocol_assigners.py:ro",
            "-v",
            f"{_protocol_path(package_name)}/:/home/deploy/app/protocols/{package_name}/",
            "-v",
            f"{os.getcwd()}/protocol_executor.log:/home/deploy/app/protocol_executor.log",
            config.AIRALOGY_PROTOCOL_EXECUTOR_IMAGE,
            "python",
            "protocol_executor.py",
            action,
            package_name,
            json.dumps(params, separators=(",", ":")),
        ]
    else:
        cmd = [
            sys.executable,
            "protocol_executor.py",
            action,
            package_name,
            json.dumps(params, separators=(",", ":")),
        ]

    # Parameters can contain API credentials and private Record values. Never
    # print the command line or runner output to the API console.
    try:
        process = await asyncio.create_subprocess_exec(
            *cmd,
            env={**os.environ, "PROTOCOL_DIR": str(config.PROTOCOL_DIR)},
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except OSError:
        logger.error("Protocol runner could not start: mode=%s action=%s", config.PROTOCOL_RUN_ENV, action)
        return {
            "success": False,
            "error_type": "ProtocolRunnerUnavailable",
            "message": "The Protocol execution service could not start. Keep your draft and ask the administrator to check the configured runner.",
        }

    # 等待子进程完成并获取输出
    stdout, stderr = await process.communicate()

    if process.returncode != 0:
        logger.error("Protocol runner failed: mode=%s action=%s exit_code=%s", config.PROTOCOL_RUN_ENV, action, process.returncode)
        if config.PROTOCOL_RUN_ENV == "docker" and process.returncode == 125:
            missing_image = "no such image" in stderr.decode(errors="replace").lower()
            return {
                "success": False,
                "error_type": "ProtocolExecutorImageMissing" if missing_image else "ProtocolRunnerUnavailable",
                "message": (
                    "The configured Protocol executor image is not installed on the server. Keep your draft and ask the administrator to build or install AIRALOGY_PROTOCOL_EXECUTOR_IMAGE for this deployment."
                    if missing_image else
                    "The Protocol execution container could not start (Docker exit 125). Keep your draft and ask the administrator to check the executor image, Docker service and mount permissions."
                ),
            }
        # 如果子进程返回非零状态码,表示发生错误
        return {
            "success": False,
            "message": f"Subprocess failed with return code {process.returncode}",
            "output": stderr.decode().strip(),
        }

    result = stdout.decode().strip()
    try:
        json_result = json.loads(result)
    except json.JSONDecodeError:
        return {
            "success": False,
            "message": "Invalid JSON output from protocol runner",
            "output": result,
        }

    return json_result
