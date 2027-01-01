"""Opt-in community tools for a local, single-profile MCP process."""
import json
import os
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx
from mcp.types import ToolAnnotations
from pydantic import StrictBool

from .config import config

LIMIT = 2 * 1024 * 1024


def enabled():
    return (os.getenv("THINGSPANEL_ENABLE_COMMUNITY") == "1"
            and os.getenv("THINGSPANEL_MANAGED_HTTP") != "1")


def origin():
    base = os.getenv("THINGSPANEL_COMMUNITY_BASE_URL", "").rstrip("/")
    if re.search(r"[\s\\?#@%]", base):
        raise ValueError("Invalid community origin")
    url = urlsplit(base)
    if (not url.hostname or url.path or url.port == 0 or
            not (url.scheme == "https" or url.scheme == "http" and
                 url.hostname in {"localhost", "127.0.0.1", "::1"})):
        raise ValueError("Set THINGSPANEL_COMMUNITY_BASE_URL to an HTTPS or loopback origin")
    return base


def headers(base, name):
    token = config.token
    if not token:
        raise ValueError
    result = {"Authorization": "Bearer " + token, "x-token": token, "Accept-Encoding": "identity"}
    aux = {
        "dashboard-market.publication-receipt": ("TPCTL_MARKET_TOKEN", "X-Market-Token", ""),
        "dashboard-market.publish": ("TPCTL_THINGSVIS_TOKEN", "X-ThingsVis-Authorization", "Bearer "),
        "dashboard-market.analyze": ("TPCTL_THINGSVIS_TOKEN", "X-ThingsVis-Authorization", "Bearer "),
        "dashboard-template.instantiate": ("TPCTL_THINGSVIS_TOKEN", "Authorization", "Bearer "),
    }
    if name in aux:
        env, key, prefix = aux[name]
        if os.getenv("TPCTL_AUX_BASE_URL") != base or not os.getenv(env):
            raise ValueError
        result[key] = prefix + os.environ[env]
    return result


def prepare(op, path_params, query, body):
    params = {} if path_params is None else path_params
    query = {} if query is None else dict(query)
    if set(params) != set(op["path_parameters"]) or set(query) - set(op["query_parameters"]):
        raise ValueError
    segments = op["path"].split("/")
    for i, part in enumerate(segments):
        if part.startswith(":"):
            value = params[part[1:]]
            if (not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_~-][A-Za-z0-9_.~-]{0,255}", value)
                    or op["cli_name"] == "user.get" and value.lower() in {"logout", "refresh", "detail", "selector"}):
                raise ValueError
            segments[i] = value
    for key, default in (("page", 1), ("page_size", 20)):
        if key in op["query_parameters"]:
            query.setdefault(key, default)
    repeatable = {"records.batch-stats": {"device_ids", "keys"},
                  "records.telemetry-keys": {"keys"}}.get(op["cli_name"], set())
    for key, value in query.items():
        if key in repeatable and isinstance(value, list) and value and all(
            isinstance(item, str) and item for item in value
        ):
            continue
        if type(value) not in (str, int, bool):
            raise ValueError
    if op["cli_name"] == "records.batch-stats":
        def count(value):
            return len(value) if isinstance(value, list) else 1
        if count(query.get("device_ids")) != count(query.get("keys")):
            raise ValueError
    if any(not str(query.get(k, "")).strip() for k in op["required_query"]):
        raise ValueError
    if op["body_required"] != (body is not None):
        raise ValueError
    if body is not None:
        if not isinstance(body, dict) or any(body.get(k) in (None, "", []) for k in op["required_fields"]):
            raise ValueError
        if op["cli_name"] == "dashboard-market.retry" and body.get("installationId") != params["id"]:
            raise ValueError
        if op["cli_name"] == "user.update" and any(k.casefold() == "password" for k in body):
            raise ValueError
        if op["cli_name"] == "user.create" and body.get("password") == "{initialPassword}":
            raise ValueError
        if op["cli_name"] == "node-red.uninstall" and body.get("keepData") is not True:
            raise ValueError
        if len(json.dumps(body, allow_nan=False).encode()) > LIMIT:
            raise ValueError
    return "/".join(segments), query


def redact(value, secrets):
    if isinstance(value, list):
        return [redact(v, secrets) for v in value]
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            normal = re.sub("[^a-z]", "", key.lower())
            if normal != "authorizationid" and re.search("password|secret|token$|apikey$|privatekey$|authorization|cookie|credentials?|voucher", normal):
                result[key] = "[REDACTED]"
            else:
                result[key] = redact(item, secrets)
        return result
    if isinstance(value, str):
        for secret in secrets:
            if secret:
                value = value.replace(secret, "[REDACTED]")
    return value


def handler(op, base):
    write = op["write"] or op["destructive"]

    async def request(path_params, query, body, confirmed, idempotency_key=None):
        if not enabled():
            return {"ok": False, "error": "community_disabled"}
        if write and os.getenv("TPCTL_READ_ONLY", "") not in ("", "0", "false"):
            return {"ok": False, "error": "read_only"}
        if write and confirmed is not True:
            return {"ok": False, "confirmation_required": True}
        try:
            path, query = prepare(op, path_params, query, body)
            if origin() != base:
                raise ValueError
            auth = headers(base, op["cli_name"])
            if idempotency_key is not None:
                if not re.fullmatch(r"[A-Za-z0-9._:-]{8,128}", idempotency_key):
                    raise ValueError
                auth["Idempotency-Key"] = idempotency_key
        except (TypeError, KeyError, ValueError, RecursionError):
            return {"ok": False, "error": "invalid_input_or_configuration"}
        failure = {"ok": False, "error": "outcome_unknown" if write else "invalid_response"}
        try:
            async with httpx.AsyncClient(follow_redirects=False, trust_env=False, timeout=20) as client:
                async with client.stream(op["method"], base + path, params=query, headers=auth, json=body) as res:
                    if not res.is_success:
                        return {**failure, "http_status": res.status_code}
                    if res.headers.get("content-encoding", "identity") != "identity":
                        return failure
                    raw = bytearray()
                    async for chunk in res.aiter_bytes():
                        if len(raw) + len(chunk) > LIMIT:
                            return failure
                        raw.extend(chunk)
            result = json.loads(raw)
            if op["cli_name"].startswith("plan.") and isinstance(result, dict):
                fields, status = {
                    "plan.preview": (("plan_id", "plan_hash"), None),
                    "plan.authorize": (("authorization_id",), "authorized"),
                    "plan.submit": (("message_id",), "accepted"),
                }[op["cli_name"]]
                if (status and result.get("status") != status) or not all(
                    isinstance(result.get(k), str) and result[k] for k in fields
                ):
                    return failure
                result = {"code": 200, "data": result}
            if not isinstance(result, dict) or result.get("code") != 200:
                return {"ok": False, "error": "community_error"} if isinstance(result, dict) and "code" in result else failure
            secrets = [auth["x-token"], auth["Authorization"][7:], auth.get("X-Market-Token"),
                       auth.get("X-ThingsVis-Authorization", "")[7:]]
            secrets.extend(v for k, v in (body or {}).items() if isinstance(v, str) and
                           k.lower().replace("_", "") in {"password", "markettoken"})
            return {"ok": True, "data": redact(result.get("data"), secrets)}
        except (httpx.HTTPError, ValueError, TypeError, RecursionError):
            return failure

    if op["cli_name"] == "plugin.install":
        async def install(path_params: dict[str, str] | None = None, query: dict[str, Any] | None = None,
                          body: dict[str, Any] | None = None, confirmed: StrictBool = False,
                          idempotency_key: str | None = None) -> dict[str, Any]:
            return await request(path_params, query, body, confirmed, idempotency_key)
        return install

    async def invoke(path_params: dict[str, str] | None = None, query: dict[str, Any] | None = None,
                     body: dict[str, Any] | None = None, confirmed: StrictBool = False) -> dict[str, Any]:
        return await request(path_params, query, body, confirmed)
    return invoke


def register_community_tools(server):
    if not enabled():
        return 0
    base = origin()
    ops = json.loads(Path(__file__).with_name("community_manifest.json").read_text(encoding="utf-8"))["operations"]
    for op in ops:
        if not op["path"].startswith("/api/v1/") or op["method"] not in {"GET", "POST", "PUT", "DELETE", "PATCH"}:
            raise ValueError("Invalid community operation")
        write = op["write"] or op["destructive"]
        description = (f"{op['summary']}。{op['method']} {op['path']}。path_params={op['path_parameters']}，"
                       f"query={op['query_parameters']}，必填查询={op['required_query']}，"
                       f"需要 body={op['body_required']}，必填字段={op['required_fields']}。")
        if "example_body" in op:
            description += "请求体示例 " + json.dumps(op["example_body"], ensure_ascii=False, separators=(",", ":"))
        if write:
            description += "须获得用户确认后传 confirmed=true。结果未知时先查询状态。"
        server.add_tool(handler(op, base), name=op["tool_name"], description=description,
                        structured_output=True, annotations=ToolAnnotations(
                            readOnlyHint=not write, destructiveHint=op["destructive"], idempotentHint=not write))
    return len(ops)
