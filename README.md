# ThingsPanel MCP for Community v1.4.11

The native Mac package omits the notification service. Mac mode excludes its 58 tools.

Install this 0.3.1.dev0 checkout with Python 3.10 or newer. The published 0.3.0 wheel predates the Mac gateway option.

For standalone sessions, set `THINGSPANEL_ENCORE_GATEWAY=1` for Linux Docker or `THINGSPANEL_ENCORE_GATEWAY=mac` for the native Apple Silicon package at `http://127.0.0.1:54817`. Leave it unset for direct Encore connections. See [optional community tools](docs/community-cli.md) and [中文说明](README_CN.md).

```bash
python3 -m pip install -e .
export THINGSPANEL_ENCORE_BASE_URL=https://your-thingspanel-entry
export THINGSPANEL_ENCORE_GATEWAY=1  # Linux Docker
export THINGSPANEL_TOKEN='<user-token>'
thingspanel-mcp --transport stdio
```

Configure the Encore base URL explicitly. HTTPS is required except on loopback. Supply credentials securely and keep stdout reserved for the MCP protocol. The default tool list includes the 81 native metadata and asset operations verified against Community v1.4.11. Focused device, telemetry, control and asset tools are enabled by default. Setting `THINGSPANEL_ENABLE_NATIVE_METADATA=0` disables focused native helpers; the formal generic native API tools remain available.

Northbound tools are also disabled by default. Enable `THINGSPANEL_ENABLE_NORTHBOUND=1` only after the Northbound service has actually been built and deployed.

Writes require `confirmed=true` and, where specified, an explicit idempotency key or strong ETag. A timed-out write has an unknown outcome: check its status first and retry with the same key only where the server guarantees idempotency. Do not log sensitive responses.

The `confirmed` argument alone is not evidence of human approval; the MCP host must obtain the user's confirmation. Sensitive responses are returned to the authorized caller and should not be logged or cached by the host.

Run `python3 -m pytest -q` for local tests. Real service, release and device acceptance are tracked separately in the task list.


Community managed installations use [private HTTP hosting](docs/managed-http.md): `/mcp` on port 8765 with per-request Community Bearer identity. `/health` reports the installed Python distribution version, including development suffixes. Never expose the sidecar port publicly.
