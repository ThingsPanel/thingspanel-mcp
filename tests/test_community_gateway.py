import json
from pathlib import Path

from thingspanel_mcp.api_tools import load_encore_manifest
from thingspanel_mcp.gateway import gateway_path
from thingspanel_mcp.server import ThingsPanelServer


def test_gateway_keeps_business_and_managed_routes(monkeypatch):
    monkeypatch.delenv("THINGSPANEL_MANAGED_HTTP", raising=False)
    monkeypatch.delenv("THINGSPANEL_ENCORE_GATEWAY", raising=False)
    assert gateway_path("/v1/rules") == "/v1/rules"
    monkeypatch.setenv("THINGSPANEL_ENCORE_GATEWAY", "1")
    for path in ("/v1/rules", "/api/v2/metadata-downloads/a", "/api/v2/device-statistics", "/api/v2/file-assets"):
        assert gateway_path(path) == "/automation-core" + path
    for path in ("/api/v2/devices", "/api/v2/notifications", "/api/v1/user"):
        assert gateway_path(path) == path
    history = next(o for o in load_encore_manifest()["operations"] if o["tool_name"] == "encore_device_status_history")
    assert "from" in history["query_parameters"] and "to" not in history["query_parameters"]
    monkeypatch.setenv("THINGSPANEL_MANAGED_HTTP", "1")
    assert gateway_path("/v1/rules") == "/v1/rules"


def test_community_catalog_is_opt_in_and_non_overlapping(monkeypatch):
    monkeypatch.delenv("THINGSPANEL_MANAGED_HTTP", raising=False)
    monkeypatch.delenv("THINGSPANEL_ENABLE_COMMUNITY", raising=False)
    default = set(ThingsPanelServer().server._tool_manager._tools)
    monkeypatch.setenv("THINGSPANEL_ENABLE_COMMUNITY", "1")
    monkeypatch.setenv("THINGSPANEL_COMMUNITY_BASE_URL", "https://test.invalid")
    tools = ThingsPanelServer().server._tool_manager._tools
    manifest = Path(__file__).parents[1] / "src/thingspanel_mcp/community_manifest.json"
    ops = json.loads(manifest.read_text())["operations"]
    assert len(ops) == len(set(tools) - default) == 144
    assert set(tools) - default == {o["tool_name"] for o in ops}
    for op in ops:
        assert op["method"] == "GET" or op["write"] or op["cli_name"] == "dashboard-market.analyze"
        assert tools[op["tool_name"]].annotations.readOnlyHint == (not op["write"])


def test_mac_gateway_only_prefixes_automation(monkeypatch):
    monkeypatch.delenv("THINGSPANEL_MANAGED_HTTP", raising=False)
    monkeypatch.setenv("THINGSPANEL_ENCORE_GATEWAY", "mac")
    ops = load_encore_manifest()["operations"]
    assert len([op for op in ops if "/notification" in op["path"] and not op["enabled"]]) == 58
    for op in ops:
        path = op["path"]
        expected = "/automation-core" + path if path.startswith("/v1/") else path
        assert gateway_path(path) == expected
    assert gateway_path("/api/v2/metadata-downloads/a") == "/api/v2/metadata-downloads/a"
    assert gateway_path("/api/v1/user") == "/api/v1/user"
    monkeypatch.setenv("THINGSPANEL_MANAGED_HTTP", "1")
    assert gateway_path("/v1/rules") == "/v1/rules"
    assert all(op["enabled"] for op in load_encore_manifest()["operations"] if "/notification" in op["path"])
