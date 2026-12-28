"""Tests pinning which entities are filed under a device's configuration."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from custom_components.imou_life.button import ImouButton
from custom_components.imou_life.const import (
    PARAM_AI_INSIGHT_CLOUD_STORAGE_STATUS,
    PARAM_RESTART_DEVICE,
    PARAM_SNAP_DETECT,
    PARAM_STATUS,
)
from custom_components.imou_life.number import ImouCountdownNumber, ImouOverchargeNumber
from custom_components.imou_life.select import SELECT_TYPES
from custom_components.imou_life.sensor import SENSOR_DESCRIPTIONS
from custom_components.imou_life.switch import SWITCH_TYPES
from homeassistant.const import EntityCategory

# Moving a key in or out of these sets moves the entity between a device page's
# main controls and its configuration section, and changes whether voice
# assistants expose it. Update deliberately, not to make a test pass.
CONFIG_SWITCHES = {
    "ab_alarm_sound",
    "alarm_pir",
    "audio_encode_control",
    "frame_reverse",
    "header_detect",
    "light",
    "linkage_siren",
    "linkage_white_light",
    "lock_remote",
    "motion_detect",
    "night_vision",
    "pet_detect",
    "play_sound",
    "ringer_dnd",
    "smart_track",
}
CONFIG_SELECTS = {
    "device_volume",
    "motion_distance",
    "night_vision_mode",
    "power_mode",
    "prompt_volume",
    "wide_dynamic",
}
DIAGNOSTIC_SENSORS = {
    PARAM_STATUS,
    "battery",
    "battery_lock",
    "storage_used",
    "ai_insight_status",
    PARAM_AI_INSIGHT_CLOUD_STORAGE_STATUS,
    "cloud_storage_status",
}


def _categorised(descriptions, category: EntityCategory) -> set[str]:
    return {
        description.key
        for description in descriptions
        if description.entity_category is category
    }


def test_switch_configuration_split() -> None:
    """Detection and indicator toggles are configuration, controls are not."""
    assert _categorised(SWITCH_TYPES, EntityCategory.CONFIG) == CONFIG_SWITCHES
    remaining = {d.key for d in SWITCH_TYPES} - CONFIG_SWITCHES
    assert remaining == {"close_camera", "overcharge_switch", "switch"}


def test_select_configuration_split() -> None:
    """The PTZ preset stays a control; the other selects are settings."""
    assert _categorised(SELECT_TYPES, EntityCategory.CONFIG) == CONFIG_SELECTS
    assert {d.key for d in SELECT_TYPES} - CONFIG_SELECTS == {"collection_point"}


def test_sensors_are_measurements_or_diagnostics() -> None:
    """Only device health readings are diagnostic; measurements stay primary."""
    assert (
        _categorised(SENSOR_DESCRIPTIONS.values(), EntityCategory.DIAGNOSTIC)
        == DIAGNOSTIC_SENSORS
    )
    assert not _categorised(SENSOR_DESCRIPTIONS.values(), EntityCategory.CONFIG)


def test_countdown_number_is_configuration() -> None:
    """The plug delay is a setting, not a primary control."""
    number = object.__new__(ImouCountdownNumber)
    assert number.entity_category is EntityCategory.CONFIG


def test_overcharge_number_is_configuration() -> None:
    """Max power is a setting, not a primary control."""
    number = object.__new__(ImouOverchargeNumber)
    assert number.entity_category is EntityCategory.CONFIG


@pytest.mark.parametrize(
    ("entity_type", "expected"),
    [
        (PARAM_RESTART_DEVICE, EntityCategory.CONFIG),
        (PARAM_SNAP_DETECT, None),
        ("ptz_up", None),
        ("mute", None),
    ],
)
def test_button_configuration_split(
    entity_type: str, expected: EntityCategory | None
) -> None:
    """Only the reboot button is configuration; the rest are actions."""
    button = MagicMock(spec=ImouButton)
    button._entity_type = entity_type
    assert ImouButton.entity_category.fget(button) is expected
