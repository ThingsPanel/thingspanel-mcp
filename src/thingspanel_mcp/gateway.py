"""Opt in to the Community reverse proxy without rewriting direct-service URLs."""
import os


def mac_gateway() -> bool:
    return os.getenv("THINGSPANEL_ENCORE_GATEWAY") == "mac" and os.getenv("THINGSPANEL_MANAGED_HTTP") != "1"


def gateway_path(path: str) -> str:
    mode = os.getenv("THINGSPANEL_ENCORE_GATEWAY")
    if mode not in {"1", "mac"} or os.getenv("THINGSPANEL_MANAGED_HTTP") == "1":
        return path
    # The native Mac gateway forwards v2 directly and only strips the prefix for v1.
    core = {"telemetry", "gateway-child-registrations", "device-number-validations", "device-statistics", "file-assets", "metadata-downloads",
            "metadata-operations", "processing-script-tests", "reading-exports"}
    if path.startswith("/v1/") or (mode == "1" and path.startswith("/api/v2/") and path.split("/")[3] in core):
        return "/automation-core" + path
    return path
