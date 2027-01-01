"""Standalone stdio bridge to operator-provisioned tpctl room projects."""
import asyncio
import hashlib
import json
import os
from pathlib import Path
import re
import stat

from mcp.types import ToolAnnotations
from pydantic import StrictBool

from .community_tools import origin, redact
from .config import config
from .gateway import mac_gateway

TIMEOUT = 240
LIMIT = 256 * 1024


def enabled():
    return os.getenv("THINGSPANEL_ENABLE_ROOM") == "1" and os.getenv("THINGSPANEL_MANAGED_HTTP") != "1"


def private_file(path):
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or
            info.st_nlink != 1 or info.st_mode & 0o077 or info.st_size > LIMIT):
        raise ValueError("Unsafe room file")
    return path.read_bytes()


def unique(items):
    obj = dict(items)
    if len(obj) != len(items):
        raise ValueError
    return obj


def project_files(root, project):
    if not re.fullmatch(r"[a-z][a-z0-9-]{2,31}", project):
        raise ValueError
    info = root.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError
    path = root / (project + ".json")
    raw = private_file(path)
    spec = json.loads(raw, object_pairs_hook=unique)
    fields = {"project", "name", "host", "port", "unitId", "highTemperature"}
    if (not isinstance(spec, dict) or spec.get("project") != project or
            set(spec) not in (fields, fields | {"notifyPolicyId", "notifyRevision"})):
        raise ValueError
    if "notifyPolicyId" in spec and (
            not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", spec["notifyPolicyId"])
            or type(spec["notifyRevision"]) is not int or spec["notifyRevision"] < 1):
        raise ValueError
    try:
        state = private_file(root / (path.name + ".state.json"))
    except FileNotFoundError:
        state = b""
    return path, raw, state


async def execute(binary, mode, path, env, writing, episode):
    args = [str(binary), "room", mode, "--file", str(path)]
    if mode == "events":
        args.extend(["--episode", episode])
    if writing:
        args.append("--confirm")
    proc = await asyncio.create_subprocess_exec(
        *args, cwd=path.parent, env=env, stdin=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE)

    async def read():
        data = bytearray()
        while chunk := await proc.stdout.read(16384):
            data.extend(chunk)
            if len(data) > LIMIT:
                raise ValueError
        status = await proc.wait()
        result = json.loads(data)
        if not isinstance(result, dict) or result.get("ok") is not (status == 0):
            raise ValueError
        return result

    try:
        return await asyncio.wait_for(read(), TIMEOUT)
    finally:
        if proc.returncode is None:
            try:
                proc.kill()
            except ProcessLookupError:
                pass
            await proc.communicate()


def register_room_tools(server):
    if not enabled():
        return 0
    binary = Path(os.getenv("THINGSPANEL_TPCTL_PATH", ""))
    root = Path(os.getenv("THINGSPANEL_ROOM_DIR", ""))
    base = origin()
    if (os.name != "posix" or not root.is_absolute() or not binary.is_absolute() or
            binary.is_symlink() or not binary.is_file() or binary.stat().st_mode & 0o022 or
            binary.stat().st_uid not in (0, os.getuid()) or not os.access(binary, os.X_OK) or
            base != config.encore_base_url):
        raise ValueError("Check room paths and matching community/Encore origins")
    binary = binary.resolve()
    if root.is_symlink():
        raise ValueError("Room directory must not be a symlink")
    root = root.resolve(strict=True)
    token = config.token
    vis = os.getenv("TPCTL_THINGSVIS_TOKEN")
    plans = {}
    lock = asyncio.Lock()

    async def run(mode, project, plan_hash=None, *, writing=False, episode=None):
        action = "apply" if mode == "plan" else mode
        preview = mode in ("plan", "arm", "rollback") and not writing
        async with lock:
            try:
                if not enabled() or origin() != base or config.token != token:
                    raise ValueError
                path, raw, state = project_files(root, project)
                if mode == "events" and not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", episode):
                    raise ValueError
                digest = hashlib.sha256(b"\0".join((action.encode(), base.encode(), raw, state))).hexdigest()
                key = (project, action)
                if preview:
                    plans.pop(key, None)
                env = {"TPCTL_READ_ONLY": "1"}
                if mode != "plan":
                    if not token:
                        raise ValueError
                    env.update(TPCTL_BASE_URL=base, TPCTL_TOKEN=token)
                    if mac_gateway():
                        env["TPCTL_GATEWAY"] = "mac"
                if mode in ("apply", "arm", "verify"):
                    if not vis or os.getenv("TPCTL_AUX_BASE_URL") != base:
                        raise ValueError
                    env.update(TPCTL_AUX_BASE_URL=base, TPCTL_THINGSVIS_TOKEN=vis)
                if writing:
                    if os.getenv("TPCTL_READ_ONLY", "") not in ("", "0", "false"):
                        return {"ok": False, "error": "read_only"}
                    if plan_hash != digest or plans.pop(key, None) != digest:
                        return {"ok": False, "error": "plan_required"}
                    env["TPCTL_READ_ONLY"] = "0"
            except (OSError, ValueError, TypeError, RecursionError):
                return {"ok": False, "error": "invalid_project_or_configuration"}

            try:
                result = await execute(binary, mode, path, env, writing, episode)
                if not result["ok"]:
                    error = result.get("error") or {}
                    # Never expose raw remote messages or another tenant's stale state.
                    return redact({"ok": False, "stage": result.get("stage"),
                                   "error": error.get("code", "room_failed"),
                                   "exit_code": error.get("exit_code")}, [token, vis])
                if mode == "plan":
                    if not result.get("offline") or result.get("project", {}).get("project") != project:
                        raise ValueError
                    result.pop("state", None)
                else:
                    stages = {
                        "apply": {"verified"}, "verify": {"verified"}, "events": {"events"},
                        "arm": {"arm-check", "armed" if writing else "arm-plan"},
                        "rollback": {"rollback-noop", "rolled-back" if writing else "rollback-plan"},
                    }
                    if result.get("command") != "room." + mode or result.get("stage") not in stages[mode]:
                        raise ValueError
                if preview:
                    plans[key] = digest
                    result["plan_hash"] = digest
                return redact(result, [token, vis])
            except (OSError, ValueError, TypeError, AttributeError, RecursionError, asyncio.TimeoutError):
                return {"ok": False, "error": "outcome_unknown" if writing else "room_failed"}

    async def room_plan(project: str) -> dict[str, object]:
        """离线检查已配置的 Modbus 机房项目，核实设备地址、阈值和计划。"""
        return await run("plan", project)

    async def room_apply(project: str, plan_hash: str, confirmed: StrictBool = False) -> dict[str, object]:
        """仅在用户确认计划后提交。传本会话 room_plan 的 plan_hash，结果未知先核对状态。"""
        if confirmed is not True:
            return {"ok": False, "confirmation_required": True}
        return await run("apply", project, plan_hash, writing=True)

    async def room_verify(project: str) -> dict[str, object]:
        """只读复核本租户机房项目的设备数据、禁用告警草稿和大屏。"""
        return await run("verify", project)

    async def room_arm(project: str, plan_hash: str | None = None,
                       confirmed: StrictBool = False) -> dict[str, object]:
        """默认联网预览单设备告警启用。核对通知对象并经用户批准后，传本工具返回的 plan_hash 和 confirmed=true。"""
        return await run("arm", project, plan_hash, writing=confirmed)

    async def room_rollback(project: str, plan_hash: str | None = None,
                            confirmed: StrictBool = False) -> dict[str, object]:
        """默认联网预览停用本项目启用的告警。经用户批准后传本工具返回的 plan_hash 和 confirmed=true。保留历史和资源。"""
        return await run("rollback", project, plan_hash, writing=confirmed)

    async def room_events(project: str, episode: str) -> dict[str, object]:
        """按本项目设备、规则与告警周期 ID 核对触发和恢复。"""
        return await run("events", project, episode=episode)

    tools = (room_plan, room_apply, room_verify, room_arm, room_rollback, room_events)
    for fn in tools:
        read = fn in (room_plan, room_verify, room_events)
        server.add_tool(fn, structured_output=True, annotations=ToolAnnotations(
            readOnlyHint=read, destructiveHint=fn == room_rollback, idempotentHint=read))
    return len(tools)
