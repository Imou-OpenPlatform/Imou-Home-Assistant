"""Late capability refresh reuses new_device_callbacks (E10)."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from custom_components.imou_life.const import DOMAIN, imou_life_device_key
from custom_components.imou_life.coordinator import ImouDataUpdateCoordinator
from pyimouapi2.ha_device import ImouHaDevice
from pytest_homeassistant_custom_component.common import MockConfigEntry

from . import USER_INPUT


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_capability_snapshot_change_notifies_callbacks(hass) -> None:
    """When capabilities change on a known device, platforms are asked to add again."""
    entry = MockConfigEntry(domain=DOMAIN, data=USER_INPUT)
    entry.add_to_hass(hass)
    manager = MagicMock()
    coordinator = ImouDataUpdateCoordinator(hass, manager, entry)

    current = ImouHaDevice("SN", "Cam", "Imou", "IPC", "1.0")
    current.set_channel_id("0")
    current.set_capability_ids(frozenset({"old-cap"}))

    fresh = ImouHaDevice("SN", "Cam", "Imou", "IPC", "1.0")
    fresh.set_channel_id("0")
    fresh.set_capability_ids(frozenset({"new-cap"}))
    # Give the refreshed device a switch the old snapshot lacked.
    fresh.switches["motion_detect"] = {"state": False}

    key = imou_life_device_key(current)
    coordinator.devices_by_key = {key: current}
    coordinator._devices_initialized = True
    coordinator._async_remove_entity_suffixes = MagicMock()  # type: ignore[method-assign]

    seen: list[list[ImouHaDevice]] = []
    coordinator.new_device_callbacks.append(lambda devices: seen.append(list(devices)))

    await coordinator._async_refresh_known_devices({key: fresh})

    assert seen, "capability change must notify new_device_callbacks"
    assert seen[0][0] is current
    assert "motion_detect" in current.switches
