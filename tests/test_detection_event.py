"""Camera AI & motion detection event entities."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from unittest.mock import MagicMock

import pytest
from custom_components.imou_life.const import (
    DOMAIN,
    EVENT_IMOU_ALARM,
    EVENT_PUSH_TYPES_ALL,
    PARAM_DETECTION,
    PARAM_ENABLE_EVENT_PUSH,
    PARAM_EVENT_PUSH_TYPES,
    PARAM_STATUS,
)
from custom_components.imou_life.event import (
    ImouDetectionEvent,
    _iter_detection_events,
    detection_event_type,
    detection_event_types_for_device,
)
from homeassistant.core import HomeAssistant
from pyimouapi2.const import PARAM_STATE
from pyimouapi2.ha_device import DeviceStatus, ImouHaDevice
from pytest_homeassistant_custom_component.common import MockConfigEntry

from . import USER_INPUT


def _device(
    *,
    channel_id: object | None = "0",
    device_id: str = "SN1",
    capability_ids: tuple[str, ...] = (),
) -> MagicMock:
    device = MagicMock(spec=ImouHaDevice)
    device.device_id = device_id
    device.channel_id = channel_id
    device.product_id = None
    device.is_ipc = channel_id is not None
    device.capability_ids = frozenset(capability_ids) if capability_ids else None
    device.capability_set = None
    device.device_name = "Front"
    device.channel_name = "Front"
    device.manufacturer = "Imou"
    device.model = "IPC"
    device.swversion = "1.0"
    device.sensors = {PARAM_STATUS: {PARAM_STATE: DeviceStatus.ONLINE.value}}
    return device


def _coordinator(devices: list[MagicMock]) -> MagicMock:
    coordinator = MagicMock()
    coordinator.devices = devices
    coordinator.devices_by_key = {
        f"{d.device_id}_{d.channel_id}": d for d in devices if d.channel_id is not None
    }
    coordinator.last_update_success = True
    return coordinator


@asynccontextmanager
async def _listening_detection(
    hass: HomeAssistant, entity: ImouDetectionEvent
) -> AsyncIterator[ImouDetectionEvent]:
    entity.hass = hass
    entity.entity_id = "event.front_detection"
    await entity.async_added_to_hass()
    try:
        yield entity
    finally:
        if entity._on_remove is not None:
            while entity._on_remove:
                entity._on_remove.pop()()


@pytest.mark.parametrize(
    ("msg_type", "expected"),
    [
        ("detection.motion.detected", "motion"),
        ("detection.person.detected", "person"),
        ("detection.vehicle.detected", "vehicle"),
        ("detection.pet.detected", "pet"),
        ("detection.loitering.detected", "loitering"),
        ("detection.sound.detected", "sound"),
        ("alarmPir", "motion"),
        ("call.session.called", None),
        ("control.lock.unlockEvent", None),
        (None, None),
    ],
)
def test_detection_event_type_mapping(
    msg_type: str | None, expected: str | None
) -> None:
    """Detection event_type maps v2/v1 detection alarms and ignores non-detections."""
    assert detection_event_type(msg_type) == expected


def test_detection_event_types_follow_camera_capabilities() -> None:
    """Only capabilities supported by the channel become event_types."""
    cam = _device(
        capability_ids=(
            "detection.motion.enabled",
            "detection.person.detected",
            "detection.vehicle.detected",
            "detection.pet.enabled",
        )
    )
    plug = _device(
        channel_id=None,
        device_id="PLUG1",
        capability_ids=("detection.motion.detected",),
    )
    no_detect = _device(device_id="CAM2", capability_ids=("ptz.aim.step",))

    assert detection_event_types_for_device(cam) == [
        "motion",
        "person",
        "vehicle",
        "pet",
    ]
    assert detection_event_types_for_device(plug) == []
    assert _iter_detection_events(_coordinator([cam, plug, no_detect])) == [
        (PARAM_DETECTION, cam)
    ]


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_detection_event_fires_for_supported_type_with_ai_attrs(
    hass: HomeAssistant,
) -> None:
    """Matching alarm triggers the detection event entity with msg_type and AI attrs."""
    device = _device(
        capability_ids=("detection.motion.detected", "detection.person.detected")
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=USER_INPUT,
        options={
            PARAM_ENABLE_EVENT_PUSH: True,
            PARAM_EVENT_PUSH_TYPES: list(EVENT_PUSH_TYPES_ALL),
        },
    )
    entry.add_to_hass(hass)
    entity = ImouDetectionEvent(_coordinator([device]), entry, PARAM_DETECTION, device)
    assert entity.available is True
    assert entity.event_types == ["motion", "person"]

    async with _listening_detection(hass, entity):
        # Unsupported type ("pet") for this camera is ignored.
        hass.bus.async_fire(
            EVENT_IMOU_ALARM,
            {
                "device_id": "SN1",
                "channel_id": "0",
                "msg_type": "detection.pet.detected",
            },
        )
        await hass.async_block_till_done()
        assert entity.state is None

        # Supported type ("person") fires with metadata.
        hass.bus.async_fire(
            EVENT_IMOU_ALARM,
            {
                "device_id": "SN1",
                "channel_id": "0",
                "msg_type": "detection.person.detected",
                "ai_tags": ["person"],
                "ai_copywriting": "有人经过门口",
            },
        )
        await hass.async_block_till_done()
        assert entity.state is not None
        assert entity.state_attributes["event_type"] == "person"
        assert entity.state_attributes["msg_type"] == "detection.person.detected"
        assert entity.state_attributes["ai_tags"] == ["person"]
        assert entity.state_attributes["ai_copywriting"] == "有人经过门口"
