"""Legacy 1.x alarm push type migration."""

from __future__ import annotations

import pytest
from custom_components.imou_life.const import (
    DOMAIN,
    EVENT_PUSH_TYPE_CAPABILITY_EVENT,
    EVENT_PUSH_TYPE_DEVICE_STATUS,
    PARAM_EVENT_PUSH_TYPES,
    migrate_legacy_event_push_types,
)
from custom_components.imou_life.helpers import (
    configured_event_push_types,
    stored_event_push_types_needs_migration,
)
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from . import USER_INPUT


def test_migrate_legacy_alarm_only_to_capability_event() -> None:
    """A 1.x install that only subscribed to alarm still receives alarms."""
    assert migrate_legacy_event_push_types(["alarm"]) == [
        EVENT_PUSH_TYPE_CAPABILITY_EVENT
    ]


def test_migrate_legacy_alarm_keeps_device_status() -> None:
    """Other valid types stay selected after mapping alarm."""
    assert migrate_legacy_event_push_types(["alarm", "device_status"]) == [
        EVENT_PUSH_TYPE_CAPABILITY_EVENT,
        EVENT_PUSH_TYPE_DEVICE_STATUS,
    ]


def test_migrate_skips_when_already_migrated() -> None:
    """Sanitized options without legacy keys are unchanged."""
    types = [EVENT_PUSH_TYPE_CAPABILITY_EVENT, EVENT_PUSH_TYPE_DEVICE_STATUS]
    assert migrate_legacy_event_push_types(types) == types


@pytest.mark.usefixtures("enable_custom_integrations")
def test_configured_types_use_migration(hass: HomeAssistant) -> None:
    """Runtime helpers treat legacy alarm like capability events."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=USER_INPUT,
        options={
            "enable_event_push": True,
            PARAM_EVENT_PUSH_TYPES: ["alarm", "device_status"],
        },
    )
    entry.add_to_hass(hass)
    assert configured_event_push_types(entry) == [
        EVENT_PUSH_TYPE_CAPABILITY_EVENT,
        EVENT_PUSH_TYPE_DEVICE_STATUS,
    ]
    assert stored_event_push_types_needs_migration(entry) == [
        EVENT_PUSH_TYPE_CAPABILITY_EVENT,
        EVENT_PUSH_TYPE_DEVICE_STATUS,
    ]
