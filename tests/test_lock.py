"""Remote lock control as a standard HA lock entity."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest
from custom_components.imou_life.button import _iter_buttons
from custom_components.imou_life.const import DOMAIN, PARAM_LOCK
from custom_components.imou_life.lock import ImouLock, _iter_locks
from custom_components.imou_life.refusals import WriteRefusalMemory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from pyimouapi2.const import PARAM_LOCK_CLOSE, PARAM_LOCK_OPEN
from pyimouapi2.ha_device import ImouHaDevice
from pytest_homeassistant_custom_component.common import MockConfigEntry

from . import USER_INPUT


def _device(
    *,
    device_id: str = "LOCK1",
    buttons: dict | None = None,
) -> MagicMock:
    device = MagicMock(spec=ImouHaDevice)
    device.device_id = device_id
    device.channel_id = None
    device.product_id = "pid"
    device.device_name = "Front Door"
    device.channel_name = "Front Door"
    device.manufacturer = "Imou"
    device.model = "Lock"
    device.swversion = "1.0"
    device.sensors = {}
    device.buttons = (
        buttons if buttons is not None else {PARAM_LOCK_OPEN: {}, PARAM_LOCK_CLOSE: {}}
    )
    return device


def _coordinator(devices: list[MagicMock]) -> MagicMock:
    coordinator = MagicMock()
    coordinator.devices = devices
    coordinator.devices_by_key = {}
    coordinator.last_update_success = True
    coordinator.device_manager.async_press_button = AsyncMock()
    coordinator.write_refusals = WriteRefusalMemory()
    coordinator.device_write_lock = MagicMock(return_value=asyncio.Lock())
    return coordinator


def test_lock_entities_created_and_hidden_from_buttons() -> None:
    lock_dev = _device()
    other_dev = _device(device_id="CAM1", buttons={"restart_device": {}})
    coordinator = _coordinator([lock_dev, other_dev])

    assert _iter_locks(coordinator) == [(PARAM_LOCK, lock_dev)]
    button_keys = [key for key, _ in _iter_buttons(coordinator)]
    assert PARAM_LOCK_OPEN not in button_keys
    assert PARAM_LOCK_CLOSE not in button_keys
    assert "restart_device" in button_keys


@pytest.mark.asyncio
async def test_lock_unlock_and_lock_calls_press_button(hass: HomeAssistant) -> None:
    device = _device()
    coordinator = _coordinator([device])
    entry = MockConfigEntry(domain=DOMAIN, data=USER_INPUT)
    entry.add_to_hass(hass)

    entity = ImouLock(coordinator, entry, PARAM_LOCK, device)
    entity.hass = hass
    entity.entity_id = "lock.front_door_lock"
    entity.async_write_ha_state = MagicMock()

    assert entity.assumed_state is True
    assert entity.is_locked is True

    await entity.async_unlock()
    coordinator.device_manager.async_press_button.assert_awaited_once_with(
        device, PARAM_LOCK_OPEN, 0
    )
    assert entity.is_locked is False

    coordinator.device_manager.async_press_button.reset_mock()
    await entity.async_lock()
    coordinator.device_manager.async_press_button.assert_awaited_once_with(
        device, PARAM_LOCK_CLOSE, 0
    )
    assert entity.is_locked is True


@pytest.mark.asyncio
async def test_lock_raises_when_close_not_supported(hass: HomeAssistant) -> None:
    device = _device(buttons={PARAM_LOCK_OPEN: {}})
    coordinator = _coordinator([device])
    entry = MockConfigEntry(domain=DOMAIN, data=USER_INPUT)
    entry.add_to_hass(hass)

    entity = ImouLock(coordinator, entry, PARAM_LOCK, device)
    entity.hass = hass
    entity.entity_id = "lock.front_door_lock"
    entity.async_write_ha_state = MagicMock()

    with pytest.raises(HomeAssistantError) as exc_info:
        await entity.async_lock()
    assert exc_info.value.translation_key == "lock_action_unsupported"
    coordinator.device_manager.async_press_button.assert_not_called()


def test_lock_reads_real_status_and_jammed_state(hass: HomeAssistant) -> None:
    from pyimouapi2.const import PARAM_LOCK_STATUS, PARAM_STATE, PARAM_V2_TARGET_ID

    device = _device()
    device.sensors[PARAM_LOCK_STATUS] = {
        PARAM_V2_TARGET_ID: "control.lock.state",
        PARAM_STATE: "0",
    }
    coordinator = _coordinator([device])
    entry = MockConfigEntry(domain=DOMAIN, data=USER_INPUT)
    entry.add_to_hass(hass)

    entity = ImouLock(coordinator, entry, PARAM_LOCK, device)
    assert entity.assumed_state is False
    assert entity.is_locked is True
    assert entity.is_jammed is False

    device.sensors[PARAM_LOCK_STATUS][PARAM_STATE] = "1"
    assert entity.is_locked is False
    assert entity.is_jammed is False

    device.sensors[PARAM_LOCK_STATUS][PARAM_STATE] = "2"
    assert entity.is_locked is None
    assert entity.is_jammed is True

    device.sensors[PARAM_LOCK_STATUS][PARAM_V2_TARGET_ID] = "control.lock.status"
    assert entity.is_locked is None
    assert entity.is_jammed is False


@pytest.mark.asyncio
async def test_lock_updates_from_alarm_push_events(hass: HomeAssistant) -> None:
    from custom_components.imou_life.const import EVENT_IMOU_ALARM

    device = _device()
    coordinator = _coordinator([device])
    entry = MockConfigEntry(domain=DOMAIN, data=USER_INPUT)
    entry.add_to_hass(hass)

    entity = ImouLock(coordinator, entry, PARAM_LOCK, device)
    entity.hass = hass
    entity.entity_id = "lock.front_door_lock"
    entity.async_write_ha_state = MagicMock()
    await entity.async_added_to_hass()
    try:
        hass.bus.async_fire(
            EVENT_IMOU_ALARM,
            {"device_id": "LOCK1", "msg_type": "control.lock.unlockEvent"},
        )
        await hass.async_block_till_done()
        assert entity.is_locked is False
        assert entity.is_jammed is False

        hass.bus.async_fire(
            EVENT_IMOU_ALARM,
            {"device_id": "LOCK1", "msg_type": "control.lock.blocked"},
        )
        await hass.async_block_till_done()
        assert entity.is_jammed is True

        hass.bus.async_fire(
            EVENT_IMOU_ALARM,
            {"device_id": "LOCK1", "msg_type": "lock_alarm"},
        )
        await hass.async_block_till_done()
        assert entity.is_locked is True
        assert entity.is_jammed is False

        # Bare legacy unlock / lock / apOpenDoor push types update lock state.
        hass.bus.async_fire(
            EVENT_IMOU_ALARM,
            {"device_id": "LOCK1", "msg_type": "unlock"},
        )
        await hass.async_block_till_done()
        assert entity.is_locked is False

        hass.bus.async_fire(
            EVENT_IMOU_ALARM,
            {"device_id": "LOCK1", "msg_type": "lock"},
        )
        await hass.async_block_till_done()
        assert entity.is_locked is True

        hass.bus.async_fire(
            EVENT_IMOU_ALARM,
            {"device_id": "LOCK1", "msg_type": "apOpenDoor"},
        )
        await hass.async_block_till_done()
        assert entity.is_locked is False

        # Jammed push flag clears when polling reports normal state.
        from pyimouapi2.const import PARAM_LOCK_STATUS, PARAM_STATE

        device.sensors[PARAM_LOCK_STATUS] = {PARAM_STATE: "0"}
        hass.bus.async_fire(
            EVENT_IMOU_ALARM,
            {"device_id": "LOCK1", "msg_type": "control.lock.blocked"},
        )
        await hass.async_block_till_done()
        assert entity.is_jammed is True
        entity._handle_coordinator_update()
        assert entity.is_jammed is False
    finally:
        if entity._on_remove:
            while entity._on_remove:
                entity._on_remove.pop()()
