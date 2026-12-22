"""Opt in to the Community reverse proxy without rewriting direct-service URLs."""
import os


def gateway_path(path: str) -> str:
    if os.getenv("THINGSPANEL_ENCORE_GATEWAY") != "1" or os.getenv("THINGSPANEL_MANAGED_HTTP") == "1":
        return path
    core = {"device-number-validations", "device-statistics", "file-assets", "metadata-downloads",
            "metadata-operations", "processing-script-tests", "reading-exports"}
    if path.startswith("/v1/") or (path.startswith("/api/v2/") and path.split("/")[3] in core):
        return "/automation-core" + path
    return path
