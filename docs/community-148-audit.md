# Community v1.4.8 source audit

Checked against the backend repository's `v1.4.8` tag on 2026-12-21. All 63 formerly candidate native metadata manifest method/path pairs now occur in formal `encore-api` route declarations. These operations and focused native tools are registered by default. Route existence is source evidence, not deployment acceptance.

`encore-api/l1-access/authn/auth.go` accepts both Authorization Bearer and legacy x-token, rejecting conflicting credentials. The managed proxy forwards Authorization Bearer; upstream owns token validation and tenant authorization.

Notification uses raw multi-method and wildcard routes in `l3-core/notification/api_v2.go`, including `/api/v2/platform/notification-tenants/*path`. Its tenant-specific access is guarded by upstream; MCP does not grant platform permission by choosing a path.

Native writes continue through existing explicit confirmation, idempotency and strong ETag checks. Managed calls forbid named profiles and any configured identity fallback. Concurrent identity isolation and unauthenticated rejection have automated coverage.

Remaining gaps: only read-only legacy names list_devices/get_device_detail/check_device_status are mapped; these return the Encore envelope, so output-shape compatibility is not promised. Legacy write tools are not registered because their old signatures lack required confirmation/idempotency controls; ThingsVis tools are not exposed; resource center integration lives in Community; northbound is deployment opt-in. Formal image installation and real upstream permission/device acceptance remain separate requirements. Protocol and resource operations are exposed only where the checked manifest contains a formal operation. This audit does not claim feature parity with the entire Community UI.
