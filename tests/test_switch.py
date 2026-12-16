"""Tests for Imou Life switch platform."""

from __future__ import annotations

from unittest.mock import MagicMock

from custom_components.imou_life.const import (
    PARAM_FRAME_REVERSE,
    PARAM_LINKAGE_SIREN,
    PARAM_LINKAGE_WHITE_LIGHT,
    PARAM_MOTION_DETECT,
    PARAM_OVERCHARGE_SWITCH,
    PARAM_PET_DETECT,
    PARAM_PLAY_SOUND,
    PARAM_PLUG_SWITCH,
    PARAM_SMART_TRACK,
)
from custom_components.imou_life.switch import (
    SWITCH_TYPES,
    _iter_notify_on_alarm_switches,
    _iter_switches,
)
from pyimouapi2.const import PARAM_STATE
from pyimouapi2.ha_device import ImouHaDevice

FEATURE_SWITCH_KEYS = {
    PARAM_FRAME_REVERSE,
    PARAM_LINKAGE_SIREN,
    PARAM_LINKAGE_WHITE_LIGHT,
    PARAM_PET_DETECT,
    PARAM_PLAY_SOUND,
    PARAM_SMART_TRACK,
}


def _mock_coordinator(devices: list[ImouHaDevice]) -> MagicMock:
    coordinator = MagicMock()
    coordinator.devices = devices
    return coordinator


def _mock_device(switches: dict[str, dict]) -> ImouHaDevice:
    device = MagicMock(spec=ImouHaDevice)
    device.switches = switches
    device.bulb_light = None
    return device


def test_iter_switches_whitelist_only() -> None:
    """Unknown switch keys from the API are not turned into entities."""
    device = _mock_device(
        {
            PARAM_MOTION_DETECT: {PARAM_STATE: True},
            "legacy_unknown_switch": {PARAM_STATE: False},
        }
    )
    pairs = _iter_switches(_mock_coordinator([device]))
    assert len(pairs) == 1
    assert pairs[0][0].key == PARAM_MOTION_DETECT


def test_switch_types_include_plug_switch() -> None:
    """Plug switch remains in the supported whitelist."""
    assert PARAM_PLUG_SWITCH in {description.key for description in SWITCH_TYPES}


def test_switch_types_include_v2_overcharge_protection() -> None:
    """V2 overcharge protection is a binary switch, not a watt limit."""
    description = next(
        item for item in SWITCH_TYPES if item.key == PARAM_OVERCHARGE_SWITCH
    )
    assert description.translation_key == PARAM_OVERCHARGE_SWITCH


def test_switch_types_include_feature_switches() -> None:
    """Feature switches must be registered or they never appear."""
    keys = {description.key for description in SWITCH_TYPES}
    assert keys >= FEATURE_SWITCH_KEYS


def test_switch_types_include_alarm_pir() -> None:
    """PIR detection is a configuration switch when the device reports it."""
    from homeassistant.const import EntityCategory

    alarm = next(
        description for description in SWITCH_TYPES if description.key == "alarm_pir"
    )
    assert alarm.entity_category is EntityCategory.CONFIG


def test_iter_notify_on_alarm_skips_color_bulbs() -> None:
    """Cameras and plugs keep alarm notify. A color bulb has no alarm."""
    camera = _mock_device({})
    camera.channel_id = "0"
    plug = _mock_device({})
    plug.channel_id = None
    bulb = _mock_device({})
    bulb.channel_id = None
    bulb.bulb_light = {"on": False}
    pairs = _iter_notify_on_alarm_switches(_mock_coordinator([camera, plug, bulb]))
    assert [device for _key, device in pairs] == [camera, plug]
