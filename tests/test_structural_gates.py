"""Structural gates: platforms, icons, translations, services stay in sync."""

from __future__ import annotations

import ast
import importlib
import json
from pathlib import Path

import yaml
from custom_components.imou_life.const import (
    PLATFORMS,
    SERVICE_CONTROL_LOCATION_PTZ,
    SERVICE_CONTROL_MOVE_PTZ,
    SERVICE_DEVICE_SNAP_DETECT,
    SERVICE_REFRESH_AI_INSIGHT_BRIEFING,
    SERVICE_SEARCH_AI_ALARMS,
)
from homeassistant.const import Platform

COMPONENT_DIR = Path(__file__).parent.parent / "custom_components" / "imou_life"
STRINGS = COMPONENT_DIR / "strings.json"
ICONS = COMPONENT_DIR / "icons.json"
SERVICES_YAML = COMPONENT_DIR / "services.yaml"

# Platforms that only read coordinator state (PARALLEL_UPDATES = 0).
READ_ONLY_PLATFORMS = {
    Platform.BINARY_SENSOR,
    Platform.EVENT,
    Platform.IMAGE,
    Platform.SENSOR,
}

# Domain services registered outside entity platforms.
DOMAIN_SERVICES = {
    SERVICE_DEVICE_SNAP_DETECT,
    SERVICE_SEARCH_AI_ALARMS,
    SERVICE_REFRESH_AI_INSIGHT_BRIEFING,
}

# Entity services registered on a platform.
ENTITY_SERVICES = {
    SERVICE_CONTROL_LOCATION_PTZ,
    SERVICE_CONTROL_MOVE_PTZ,
}


def _platform_module_name(platform: Platform) -> str:
    return platform.value


def test_every_platform_declares_parallel_updates() -> None:
    """Missing PARALLEL_UPDATES is invisible until Core review."""
    for platform in PLATFORMS:
        module = importlib.import_module(
            f"custom_components.imou_life.{_platform_module_name(platform)}"
        )
        assert hasattr(module, "PARALLEL_UPDATES"), (
            f"{platform.value} must define PARALLEL_UPDATES"
        )
        value = module.PARALLEL_UPDATES
        if platform in READ_ONLY_PLATFORMS:
            assert value == 0, f"{platform.value} should be PARALLEL_UPDATES=0"
        else:
            assert value == 1, f"{platform.value} should be PARALLEL_UPDATES=1"


def test_entity_translation_keys_have_strings() -> None:
    """Every EntityDescription translation_key must exist under entity.<platform>."""
    strings = json.loads(STRINGS.read_text(encoding="utf-8"))
    entity_strings = strings.get("entity", {})
    const_mod = importlib.import_module("custom_components.imou_life.const")
    missing: list[str] = []
    for platform in PLATFORMS:
        path = COMPONENT_DIR / f"{_platform_module_name(platform)}.py"
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            func_name = getattr(func, "id", None) or getattr(func, "attr", None)
            if not isinstance(func_name, str) or not func_name.endswith(
                "EntityDescription"
            ):
                continue
            for keyword in node.keywords:
                if keyword.arg != "translation_key":
                    continue
                if isinstance(keyword.value, ast.Constant) and isinstance(
                    keyword.value.value, str
                ):
                    key = keyword.value.value
                elif isinstance(keyword.value, ast.Name):
                    key = getattr(const_mod, keyword.value.id, None)
                    if not isinstance(key, str):
                        continue
                else:
                    continue
                platform_key = _platform_module_name(platform)
                if key not in entity_strings.get(platform_key, {}):
                    missing.append(f"{platform_key}.{key}")
    assert not missing, f"missing entity strings: {sorted(set(missing))}"


def test_no_attr_name_assignments_in_platforms() -> None:
    """_attr_has_entity_name means names come from translation_key, not _attr_name."""
    offenders: list[str] = []
    for path in COMPONENT_DIR.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        if "_attr_name" in text and path.name != "entity.py":
            # Allow comments mentioning the attribute.
            for line_no, line in enumerate(text.splitlines(), 1):
                stripped = line.strip()
                if stripped.startswith("#"):
                    continue
                if "_attr_name" in stripped and "translation" not in stripped.lower():
                    offenders.append(f"{path.name}:{line_no}")
    assert not offenders, f"_attr_name assignments: {offenders}"


def test_icons_json_keys_are_declared_entities() -> None:
    """icons.json must not invent platforms or keys absent from strings.json."""
    strings = json.loads(STRINGS.read_text(encoding="utf-8")).get("entity", {})
    icons = json.loads(ICONS.read_text(encoding="utf-8")).get("entity", {})
    extras: list[str] = []
    for platform, entries in icons.items():
        for key in entries:
            if key not in strings.get(platform, {}):
                extras.append(f"{platform}.{key}")
    assert not extras, f"icons without strings: {extras}"


def test_services_yaml_matches_registered_services() -> None:
    """Every registered service has yaml metadata, and yaml has no ghosts."""
    declared = set(yaml.safe_load(SERVICES_YAML.read_text(encoding="utf-8")) or {})
    expected = DOMAIN_SERVICES | ENTITY_SERVICES
    assert declared == expected, (
        f"yaml missing {sorted(expected - declared)}; "
        f"extra {sorted(declared - expected)}"
    )


def test_services_yaml_has_name_description_and_selectors() -> None:
    """UI Actions needs name/description; fields need selectors."""
    services = yaml.safe_load(SERVICES_YAML.read_text(encoding="utf-8")) or {}
    strings = json.loads(STRINGS.read_text(encoding="utf-8")).get("services", {})
    for service_name, body in services.items():
        assert isinstance(body, dict), service_name
        # Names live in strings.json under services.<name>.name / description.
        assert service_name in strings, f"strings.json missing services.{service_name}"
        assert "name" in strings[service_name]
        assert "description" in strings[service_name]
        for field_name, field in (body.get("fields") or {}).items():
            assert "selector" in field, f"{service_name}.{field_name} needs selector"


def test_user_step_schema_is_minimal() -> None:
    """First config-flow screen asks only credentials (progressive disclosure)."""
    from custom_components.imou_life.config_flow import ImouConfigFlow
    from custom_components.imou_life.const import (
        PARAM_API_URL,
        PARAM_APP_ID,
        PARAM_APP_SECRET,
    )

    flow = ImouConfigFlow.__new__(ImouConfigFlow)
    schema = flow._user_schema()
    keys = {key.schema for key in schema.schema}
    assert keys == {PARAM_APP_ID, PARAM_APP_SECRET, PARAM_API_URL, "name"}, keys
