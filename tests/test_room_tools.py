import asyncio
import json
import sys

import pytest
from mcp.server.fastmcp import FastMCP

from thingspanel_mcp import room_tools as rt


@pytest.fixture
def room(tmp_path, monkeypatch):
    tmp_path.chmod(0o700)
    cli = tmp_path / "tpctl"
    cli.write_text(f"#!{sys.executable}\n" + """
import json, os, sys
mode = sys.argv[2]
assert sys.argv[1] == "room" and sys.argv[3] == "--file"
assert "SECRET" not in os.environ
if mode == "plan":
    assert "TPCTL_TOKEN" not in os.environ
    print(json.dumps(dict(ok=True, offline=True, project=json.load(open(sys.argv[4])), state=sys.argv[4])))
else:
    assert os.environ["TPCTL_TOKEN"] == "user-only"
    write = "--confirm" in sys.argv
    assert write == (os.environ["TPCTL_READ_ONLY"] == "0")
    if mode in ("rollback", "events"):
        assert not {"TPCTL_THINGSVIS_TOKEN", "TPCTL_AUX_BASE_URL"}.intersection(os.environ)
    if mode == "events":
        assert sys.argv[5:] == ["--episode", "ep-1"]
    stage = {"arm":"armed" if write else "arm-plan",
             "rollback":"rolled-back" if write else "rollback-plan",
             "events":"events"}.get(mode,"verified")
    print(json.dumps(dict(ok=True, command="room."+mode, stage=stage, data="vis-only")))
""")
    cli.chmod(0o700)
    spec = tmp_path / "room-a.json"
    spec.write_text(json.dumps(dict(project="room-a", name="test", host="10.0.0.1",
                                    port=502, unitId=1, highTemperature=30)))
    spec.chmod(0o600)
    base = "https://community.invalid"
    for key, value in dict(THINGSPANEL_ENABLE_ROOM="1", THINGSPANEL_ROOM_DIR=str(tmp_path),
                           THINGSPANEL_TPCTL_PATH=str(cli), THINGSPANEL_COMMUNITY_BASE_URL=base,
                           TPCTL_AUX_BASE_URL=base, TPCTL_THINGSVIS_TOKEN="vis-only",
                           TPCTL_READ_ONLY="0", SECRET="never-export").items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("THINGSPANEL_MANAGED_HTTP", raising=False)
    monkeypatch.setattr(rt.config, "encore_base_url", base)
    monkeypatch.setattr(rt.config, "profiles", {"default": {"thingspanel_token": "user-only"}})
    server = FastMCP("test")
    assert rt.register_room_tools(server) == 6

    def call(mode, project="room-a", **args):
        return asyncio.run(server._tool_manager.call_tool("room_" + mode, dict(project=project, **args)))
    return call, spec


def test_room_opt_in(monkeypatch):
    monkeypatch.delenv("THINGSPANEL_ENABLE_ROOM", raising=False)
    assert rt.register_room_tools(None) == 0
    monkeypatch.setenv("THINGSPANEL_ENABLE_ROOM", "1")
    monkeypatch.setenv("THINGSPANEL_MANAGED_HTTP", "1")
    assert rt.register_room_tools(None) == 0


def test_room_approval_and_retry(room, monkeypatch):
    call, spec = room
    plan = call("plan")
    assert plan["ok"] and str(spec) not in str(plan)
    args = dict(plan_hash=plan["plan_hash"])
    assert call("apply", **args)["confirmation_required"]
    args["confirmed"] = True
    monkeypatch.setenv("TPCTL_READ_ONLY", "1")
    assert call("apply", **args)["error"] == "read_only"
    monkeypatch.setenv("TPCTL_READ_ONLY", "0")
    assert call("apply", **args)["ok"]
    assert call("apply", **args)["error"] == "plan_required"
    result = call("verify")
    assert result["ok"] and "vis-only" not in str(result)
    args["plan_hash"] = call("plan")["plan_hash"]
    spec.write_text(spec.read_text().replace("30", "32"))
    assert call("apply", **args)["error"] == "plan_required"


def test_room_path_and_identity(room, monkeypatch):
    call, spec = room
    assert not call("plan", project="../room-a")["ok"]
    spec.chmod(0o644)
    assert not call("plan")["ok"]
    spec.chmod(0o600)
    state = spec.with_name(spec.name + ".state.json")
    state.symlink_to(spec)
    assert not call("verify")["ok"]
    state.unlink()
    monkeypatch.setenv("TPCTL_AUX_BASE_URL", "https://different.invalid")
    assert not call("verify")["ok"]


def test_room_timeout(room, monkeypatch):
    call, spec = room
    plan = call("plan")
    monkeypatch.setattr(rt, "TIMEOUT", 0)
    assert call("apply", confirmed=True, plan_hash=plan["plan_hash"])["error"] == "outcome_unknown"


@pytest.mark.parametrize("mode", ["arm", "rollback"])
def test_room_online_approval(room, mode, monkeypatch):
    call, spec = room
    spec.write_text(json.dumps(dict(json.loads(spec.read_text()), notifyPolicyId="group", notifyRevision=2)))
    other = call("plan")["plan_hash"]
    if mode == "rollback":
        monkeypatch.delenv("TPCTL_AUX_BASE_URL")
    assert call(mode, confirmed=True, plan_hash=other)["error"] == "plan_required"
    preview = call(mode)
    assert preview["stage"] == mode + "-plan"
    args = dict(confirmed=True, plan_hash=preview["plan_hash"])
    monkeypatch.setenv("TPCTL_READ_ONLY", "1")
    assert call(mode, **args)["error"] == "read_only"
    monkeypatch.setenv("TPCTL_READ_ONLY", "0")
    assert call(mode, **args)["ok"]
    assert call(mode, **args)["error"] == "plan_required"
    args["plan_hash"] = call(mode)["plan_hash"]
    state = spec.with_name(spec.name + ".state.json")
    state.write_text("{}")
    state.chmod(0o600)
    assert call(mode, **args)["error"] == "plan_required"


def test_room_events_and_policy_validation(room):
    call, spec = room
    assert call("events", episode="ep-1")["ok"]
    assert not call("events", episode="../other")["ok"]
    base = json.loads(spec.read_text())
    for patch in (dict(notifyRevision=1), dict(notifyPolicyId="group"),
                  dict(notifyPolicyId="group", notifyRevision=True), dict(notifyPolicyId="a/b", notifyRevision=1)):
        spec.write_text(json.dumps(dict(base, **patch)))
        assert not call("plan")["ok"]
