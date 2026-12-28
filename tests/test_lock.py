"""Tests for smart-lock button exposure (unlock-only) and snap_detect exclusion."""

from __future__ import annotations

from unittest.mock import MagicMock

from custom_components.imou_life.button import _iter_buttons
from custom_components.imou_life.const import PARAM_SNAP_DETECT
from pyimouapi2.const import PARAM_LOCK_CLOSE, PARAM_LOCK_OPEN
from pyimouapi2.ha_device import ImouHaDevice


def _lock_device(
    *,
    buttons: dict[str, dict] | None = None,
    device_type: str = "Lock",
    channel_id: str | None = "0",
) -> ImouHaDevice:
    device = ImouHaDevice("LOCK1", "Front Door Lock", "Imou", "LC-V8i-Pro", "1.0")
    device.set_product_id("PID_LOCK")
    device.set_product_device_type(device_type)
    if channel_id is not None:
        device.set_channel_id(channel_id)
    device.buttons.update(
        buttons if buttons is not None else {PARAM_LOCK_OPEN: {}, PARAM_LOCK_CLOSE: {}}
    )
    return device


def test_lock_exposes_only_unlock_button() -> None:
    """Locks expose lock_open only; lock_close is hidden."""
    lock_dev = _lock_device()
    cam_dev = ImouHaDevice("CAM1", "Living Room", "Imou", "IPC", "1.0")
    cam_dev.set_product_id("PID_CAM")
    cam_dev.set_product_device_type("IPC")
    cam_dev.set_channel_id("0")
    coordinator = MagicMock()
    coordinator.devices = [lock_dev, cam_dev]

    pairs = _iter_buttons(coordinator)
    lock_buttons = [key for key, dev in pairs if dev is lock_dev]
    cam_buttons = [key for key, dev in pairs if dev is cam_dev]

    assert PARAM_LOCK_OPEN in lock_buttons
    assert PARAM_LOCK_CLOSE not in lock_buttons
    assert cam_buttons == [PARAM_SNAP_DETECT]


def test_legacy_lock_entity_removed_on_setup(hass) -> None:
    """Upgrading from 2.0.4 removes leftover lock.* entities from the registry."""
    from custom_components.imou_life import async_remove_replaced_legacy_entities
    from custom_components.imou_life.const import DOMAIN
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    lock_entry = registry.async_get_or_create(
        "lock", DOMAIN, "LOCK1_0$lock", config_entry=entry
    )
    button_entry = registry.async_get_or_create(
        "button", DOMAIN, "LOCK1_0$lock_open", config_entry=entry
    )

    async_remove_replaced_legacy_entities(hass, entry)

    assert registry.async_get(lock_entry.entity_id) is None
    assert registry.async_get(button_entry.entity_id) is not None
