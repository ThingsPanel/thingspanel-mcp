import asyncio

import httpx
import pytest
from mcp.server.fastmcp import FastMCP

from thingspanel_mcp import community_tools as ct


BASE = "https://community.example.invalid"


@pytest.fixture
def tools(monkeypatch):
    monkeypatch.delenv("THINGSPANEL_MANAGED_HTTP", raising=False)
    monkeypatch.setenv("THINGSPANEL_ENABLE_COMMUNITY", "1")
    monkeypatch.setenv("THINGSPANEL_COMMUNITY_BASE_URL", BASE)
    monkeypatch.setenv("TPCTL_READ_ONLY", "0")
    monkeypatch.setenv("TPCTL_AUX_BASE_URL", "https://wrong.invalid")
    monkeypatch.setenv("TPCTL_THINGSVIS_TOKEN", "vis-only")
    monkeypatch.setenv("TPCTL_MARKET_TOKEN", "market-only")
    monkeypatch.setattr(ct.config, "profiles", {"default": {"thingspanel_token": "user-only"}})
    server = FastMCP("test")
    assert ct.register_community_tools(server) > 0
    requests = []

    def upstream(req):
        requests.append(req)
        if "/command/datas/plans/" in req.url.path:
            payload = {"preview": {"plan_id": "p", "plan_hash": "hash"},
                       "authorize": {"authorization_id": "a", "status": "authorized"},
                       "submit": {"message_id": "m", "status": "accepted"}}
            return httpx.Response(200, json=payload[req.url.path.split("/")[-1]])
        if req.url.path.endswith("/redirect"):
            return httpx.Response(307, headers={"Location": "https://external.invalid"})
        return httpx.Response(200, json={"code": 200, "data": [
            {"name": "ok", "password": "p", "private_key": "x", "value": "user-only"}]})

    client = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: client(transport=httpx.MockTransport(upstream), **kw))

    def call(name, **args):
        return asyncio.run(server._tool_manager.call_tool("community_" + name, args))
    return call, requests


def test_local_opt_in(monkeypatch):
    server = FastMCP("test")
    monkeypatch.delenv("THINGSPANEL_ENABLE_COMMUNITY", raising=False)
    assert ct.register_community_tools(server) == 0
    monkeypatch.setenv("THINGSPANEL_ENABLE_COMMUNITY", "1")
    monkeypatch.setenv("THINGSPANEL_MANAGED_HTTP", "1")
    assert ct.register_community_tools(server) == 0
    monkeypatch.delenv("THINGSPANEL_MANAGED_HTTP")
    for base in ("", "http://external.invalid", "https://a:b@host", "https://host/path"):
        monkeypatch.setenv("THINGSPANEL_COMMUNITY_BASE_URL", base)
        with pytest.raises(ValueError):
            ct.register_community_tools(server)


def test_reject_before_dispatch(tools, monkeypatch):
    call, requests = tools
    for value in ("logout", "refresh", "..", "a/b", "%2e", "?q"):
        assert not call("user_get", path_params={"id": value})["ok"]
    assert not call("user_list", query={"oops": 2})["ok"]
    assert not call("user_roles")["ok"]
    assert not call("user_update", body={"id": "a", "PassWord": "bad"}, confirmed=True)["ok"]
    assert not call("role_create", body={}, confirmed=True)["ok"]
    assert call("role_delete", path_params={"id": "a"})["confirmation_required"]
    monkeypatch.setenv("TPCTL_READ_ONLY", "1")
    assert call("role_delete", path_params={"id": "a"}, confirmed=True)["error"] == "read_only"
    assert not requests


def test_origin_and_redaction(tools, monkeypatch):
    call, requests = tools
    result = call("user_list")
    assert result["data"][0] == {"name": "ok", "password": "[REDACTED]",
                                 "private_key": "[REDACTED]", "value": "[REDACTED]"}
    assert requests[0].headers["x-token"] == "user-only"
    assert requests[0].headers["authorization"] == "Bearer user-only"
    assert "x-market-token" not in requests[0].headers
    assert not call("user_get", path_params={"id": "redirect"})["ok"]
    assert len(requests) == 2
    args = dict(confirmed=True, path_params={"id": "t"}, body={"name": "demo"})
    assert not call("dashboard_template_instantiate", **args)["ok"]
    assert len(requests) == 2
    monkeypatch.setenv("TPCTL_AUX_BASE_URL", BASE)
    assert call("dashboard_template_instantiate", **args)["ok"]
    assert requests[-1].headers["authorization"] == "Bearer vis-only"
    assert requests[-1].headers["x-token"] == "user-only"
    assert call("dashboard_market_analyze", body={"dashboardId": "d"})["ok"]
    assert requests[-1].headers["x-thingsvis-authorization"] == "Bearer vis-only"
    assert call("dashboard_market_publication_receipt", query={"operationKey": "key"})["ok"]
    assert requests[-1].headers["x-market-token"] == "market-only"
    monkeypatch.setattr(ct, "LIMIT", 5)
    assert not call("user_list")["ok"]


def test_all_exported_operations_match_transport(tools, monkeypatch):
    import json
    from pathlib import Path

    call, requests = tools
    monkeypatch.setenv("TPCTL_AUX_BASE_URL", BASE)
    path = Path(ct.__file__).with_name("community_manifest.json")
    operations = json.loads(path.read_text(encoding="utf-8"))["operations"]
    for op in operations:
        name = op["tool_name"].removeprefix("community_")
        args = {"path_params": {key: "sample" for key in op["path_parameters"]},
                "query": {key: "sample" for key in op["required_query"]}}
        if op["body_required"]:
            args["body"] = op["example_body"]
            if name == "user_create":
                args["body"]["password"] = "test-placeholder"
            if name == "dashboard_market_retry":
                args["body"]["installationId"] = "sample"
        previous = len(requests)
        if op["write"]:
            assert call(name, **args)["confirmation_required"]
            assert len(requests) == previous
            args["confirmed"] = True
        assert call(name, **args)["ok"], name
        assert len(requests) == previous + 1
        req = requests[-1]
        assert req.method == op["method"]
        expected = op["path"]
        for key in op["path_parameters"]:
            expected = expected.replace(":" + key, "sample")
        assert req.url.path == expected
        if op["body_required"]:
            assert json.loads(req.content) == args["body"]


def test_install_key_is_optional_and_validated(tools):
    call, requests = tools
    args = dict(body={"plugin_id": "modbus"}, confirmed=True)
    assert not call("plugin_install", idempotency_key="bad key", **args)["ok"]
    assert not requests
    assert call("plugin_install", idempotency_key="install-001", **args)["ok"]
    assert requests[0].headers["Idempotency-Key"] == "install-001"
    assert "idempotency_key" not in requests[0].read().decode()


def test_multi_device_statistics_and_plan_authorization(tools):
    call, requests = tools
    assert call("records_batch_stats", query={"device_ids": ["a", "b"], "keys": ["t", "relay"],
                                             "time_type": "day", "aggregate_method": "avg"})["ok"]
    assert requests[-1].url.params.get_list("device_ids") == ["a", "b"]
    assert not call("records_batch_stats", query={"device_ids": ["a"], "keys": ["t", "relay"],
                                                 "time_type": "day", "aggregate_method": "avg"})["ok"]
    assert not call("service_list", query={"page": [1, 2]})["ok"]
    assert len(requests) == 1
    result = call("plan_authorize", path_params={"plan_id": "p"},
                  body={"plan_hash": "hash"}, confirmed=True)
    assert result["data"]["authorization_id"] == "a"
