# Community managed MCP

Run the image on a private Docker network, without publishing its port to the host. The Community authenticated proxy forwards the current user's JWT as `Authorization: Bearer <JWT>` to `/mcp` on port 8765. The configured `THINGSPANEL_ENCORE_BASE_URL` must point to the intended Encore service. Managed mode permits internal HTTP; network isolation is mandatory.

Every call uses the current request identity; profiles and fixed configured credentials are rejected. The upstream service validates JWT and tenant access. `/health` is unauthenticated and returns version metadata. Stateless HTTP uses JSON responses. A health response proves process availability, not upstream authorization or functional readiness.

The standalone stdio interface retains existing profile configuration. Native metadata is enabled by default. Northbound requires THINGSPANEL_ENABLE_NORTHBOUND=1. Three legacy read aliases return the new result envelope.

Local validation: A test tenant successfully queried devices on an isolated Community instance. A platform administrator without tenant delegation received 403 for the same operation. Full release installation and end-to-end writes remain unverified.

Managed HTTP exposes two discovery tools: `discover_tools(query, offset, limit)` returns matching tool names, descriptions and complete input schemas (maximum 50 per response); `invoke_tool(name, arguments)` executes the original registered handler. Confirmation, ETag, idempotency, request identity and upstream permission checks remain inside those handlers. Unknown names are rejected. Standalone stdio continues exposing the full direct tool catalog.
