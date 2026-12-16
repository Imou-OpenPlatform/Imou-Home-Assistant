"""Refusal memory and per-device write serialisation."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest
from custom_components.imou_life.const import DOMAIN, PARAM_MOTION_DETECT
from custom_components.imou_life.entity import ImouEntity
from custom_components.imou_life.refusals import (
    PERMANENT_WRITE_API_CODES,
    WriteRefusalMemory,
    is_permanent_write_refusal,
)
from homeassistant.exceptions import HomeAssistantError
from pyimouapi2.exceptions import RequestFailedException
from pyimouapi2.ha_device import ImouHaDevice
from pytest_homeassistant_custom_component.common import MockConfigEntry

from . import USER_INPUT


def test_permanent_write_codes() -> None:
    """Neighbouring wrong codes must not be treated as permanent."""
    for code in PERMANENT_WRITE_API_CODES:
        assert is_permanent_write_refusal(code)
    assert not is_permanent_write_refusal("DV1027")  # off-by-one neighbour
    assert not is_permanent_write_refusal("OP1013")
    assert not is_permanent_write_refusal(None)


def test_write_refusal_memory_remembers_once() -> None:
    memory = WriteRefusalMemory()
    memory.remember("did_0", PARAM_MOTION_DETECT, "DV1026")
    assert memory.is_refused("did_0", PARAM_MOTION_DETECT)
    assert memory.reason("did_0", PARAM_MOTION_DETECT) == "DV1026"
    assert not memory.is_refused("did_0", "pet_detect")
    assert memory.as_diagnostics() == [
        {
            "device_key": "did_0",
            "entity_type": PARAM_MOTION_DETECT,
            "api_code": "DV1026",
        }
    ]


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_device_write_skips_after_permanent_refusal(hass) -> None:
    """A remembered refusal must not call the cloud again."""
    entry = MockConfigEntry(domain=DOMAIN, data=USER_INPUT)
    entry.add_to_hass(hass)
    coordinator = MagicMock()
    coordinator.write_refusals = WriteRefusalMemory()
    coordinator.write_refusals.remember("SN_0", PARAM_MOTION_DETECT, "DV1026")
    lock = asyncio.Lock()
    coordinator.device_write_lock = MagicMock(return_value=lock)
    device = ImouHaDevice("SN", "Cam", "Imou", "IPC", "1.0")
    device.set_channel_id("0")
    entity = ImouEntity(coordinator, entry, PARAM_MOTION_DETECT, device)
    entity.hass = hass

    called = False

    async def _op() -> None:
        nonlocal called
        called = True

    with pytest.raises(HomeAssistantError):
        await entity._async_device_write(_op, translation_key="switch_operation_failed")
    assert called is False


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_device_write_remembers_dv1026(hass) -> None:
    """DV1026 from the cloud is remembered for later skips."""
    entry = MockConfigEntry(domain=DOMAIN, data=USER_INPUT)
    entry.add_to_hass(hass)
    coordinator = MagicMock()
    coordinator.write_refusals = WriteRefusalMemory()
    coordinator.device_write_lock = MagicMock(return_value=asyncio.Lock())
    coordinator.hass = hass
    device = ImouHaDevice("SN", "Cam", "Imou", "IPC", "1.0")
    device.set_channel_id("0")
    entity = ImouEntity(coordinator, entry, PARAM_MOTION_DETECT, device)
    entity.hass = hass
    entity._config_entry = entry

    async def _op() -> None:
        raise RequestFailedException("unsupported", api_code="DV1026")

    with pytest.raises(HomeAssistantError):
        await entity._async_device_write(_op, translation_key="switch_operation_failed")

    assert coordinator.write_refusals.is_refused(
        entity._device_key, PARAM_MOTION_DETECT
    )


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_switch_operation_passes_exact_entity_type(hass) -> None:
    """False-success guard: the library must receive the real switch key."""
    from custom_components.imou_life.switch import ImouSwitch
    from homeassistant.components.switch import SwitchEntityDescription

    entry = MockConfigEntry(domain=DOMAIN, data=USER_INPUT)
    entry.add_to_hass(hass)
    coordinator = MagicMock()
    coordinator.write_refusals = WriteRefusalMemory()
    coordinator.device_write_lock = MagicMock(return_value=asyncio.Lock())
    coordinator.device_manager.async_switch_operation = AsyncMock()
    device = ImouHaDevice("SN", "Cam", "Imou", "IPC", "1.0")
    device.set_channel_id("0")
    device.switches[PARAM_MOTION_DETECT] = {"state": False}
    from custom_components.imou_life.const import imou_life_device_key

    coordinator.devices_by_key = {imou_life_device_key(device): device}
    description = SwitchEntityDescription(
        key=PARAM_MOTION_DETECT, translation_key=PARAM_MOTION_DETECT
    )
    entity = ImouSwitch(coordinator, entry, description, device)
    entity.hass = hass
    entity.async_write_ha_state = MagicMock()

    await entity._async_switch_operation(True)

    coordinator.device_manager.async_switch_operation.assert_awaited_once_with(
        device,
        PARAM_MOTION_DETECT,
        True,
    )
    # Neighbouring wrong key must not have been used.
    args = coordinator.device_manager.async_switch_operation.await_args
    assert args.args[1] != "motion_detectt"
    assert args.args[1] != "pet_detect"
