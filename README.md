[Optional community tools and tpctl integration](docs/community-cli.md) require explicit opt-in for standalone sessions. Managed HTTP keeps the existing tool set.

# ThingsPanel MCP: Encore migration development build

Requires Python 3.10 or newer.

Install with `pipx install https://github.com/ThingsPanel/thingspanel-mcp/releases/download/v0.3.0/thingspanel_mcp-0.3.0-py3-none-any.whl`. It registers source-verified Encore tools; the 0.1.11 legacy route tools are not registered by default. See [migration tasks](ENCORE_MIGRATION_TASKS.md) for development and test status, and [中文说明](README_CN.md) for detailed usage.

```bash
python3 -m pip install -e .
export THINGSPANEL_ENCORE_BASE_URL=https://your-thingspanel-entry
export THINGSPANEL_TOKEN='<user-token>'
thingspanel-mcp --transport stdio
```

Configure the Encore base URL explicitly. HTTPS is required except on loopback. Supply credentials securely and keep stdout reserved for the MCP protocol. The default tool list includes the 63 native metadata operations verified against Community v1.4.8. Focused device, telemetry, control and asset tools are enabled by default. Setting `THINGSPANEL_ENABLE_NATIVE_METADATA=0` disables focused native helpers; the formal generic native API tools remain available.

Northbound tools are also disabled by default. Enable `THINGSPANEL_ENABLE_NORTHBOUND=1` only after the Northbound service has actually been built and deployed.

Writes require `confirmed=true` and, where specified, an explicit idempotency key or strong ETag. A timed-out write has an unknown outcome: check its status first and retry with the same key only where the server guarantees idempotency. Do not log sensitive responses.

The `confirmed` argument alone is not evidence of human approval; the MCP host must obtain the user's confirmation. Sensitive responses are returned to the authorized caller and should not be logged or cached by the host.

Run `python3 -m pytest -q` for local tests. Real service, release and device acceptance are tracked separately in the task list.


Community managed installations use [private HTTP hosting](docs/managed-http.md): `/mcp` on port 8765 with per-request Community Bearer identity. `/health` reports the installed Python distribution version, including development suffixes. Never expose the sidecar port publicly.
