"""Check that the pyimouapi version matches this integration."""

from __future__ import annotations

from importlib import metadata
from typing import Any

REQUIRED_PYIMOUAPI_VERSION = "2.0.3"


def pyimouapi_dependency_status() -> tuple[bool, dict[str, str]]:
    """Return whether the installed pyimouapi matches manifest requirements."""
    placeholders: dict[str, str] = {
        "required_version": REQUIRED_PYIMOUAPI_VERSION,
        "installed_version": "",
        "library_path": "",
        "detail": "",
    }
    try:
        installed = metadata.version("pyimouapi")
    except metadata.PackageNotFoundError:
        placeholders["detail"] = "not_installed"
        return False, placeholders

    placeholders["installed_version"] = installed
    try:
        import pyimouapi
        import pyimouapi.bulb_light as bulb_light
        import pyimouapi.ha_device as ha_device
    except ImportError as err:
        placeholders["detail"] = str(err)
        try:
            import pyimouapi as broken

            placeholders["library_path"] = str(getattr(broken, "__file__", ""))
        except ImportError:
            pass
        return False, placeholders

    placeholders["library_path"] = str(getattr(pyimouapi, "__file__", ""))
    if installed != REQUIRED_PYIMOUAPI_VERSION:
        placeholders["detail"] = "version_mismatch"
        return False, placeholders
    if not hasattr(ha_device, "device_is_iot") or not hasattr(
        bulb_light, "BULB_PROP_SWITCH"
    ):
        placeholders["detail"] = "incompatible_package"
        return False, placeholders
    return True, placeholders


def pyimouapi_dependency_ok() -> bool:
    """Return True when pyimouapi is present and compatible."""
    ok, _placeholders = pyimouapi_dependency_status()
    return ok


def pyimouapi_issue_placeholders(raw: dict[str, str]) -> dict[str, Any]:
    """Format placeholders for the repair issue."""
    installed = raw.get("installed_version") or ""
    return {
        "required_version": raw["required_version"],
        "installed_version": installed if installed else "not installed",
        "library_path": raw.get("library_path") or "unknown",
        "detail": raw.get("detail") or "",
    }
