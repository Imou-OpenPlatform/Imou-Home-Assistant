"""Imou call event entities."""

from __future__ import annotations

from typing import Any

from homeassistant.components.event import EventEntity
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from pyimouapi2.ha_device import ImouHaDevice

from .const import EVENT_IMOU_ALARM, PARAM_CALL, PARAM_DETECTION
from .coordinator import ImouConfigEntry, ImouDataUpdateCoordinator
from .entity import ImouEntity, async_add_imou_entities
from .helpers import alarm_push_active
from .webhook import alarm_event_category

PARALLEL_UPDATES = 0

_DETECTION_CAPABILITIES: tuple[tuple[str, frozenset[str]], ...] = (
    (
        "motion",
        frozenset(
            {
                "detection.motion.detected",
                "detection.motion.enabled",
                "detection.intrusion.enabled",
                "detection.pir.enabled",
            }
        ),
    ),
    (
        "person",
        frozenset(
            {
                "detection.person.detected",
                "detection.person.enabled",
                "detection.intrusion.personFilter",
            }
        ),
    ),
    (
        "vehicle",
        frozenset(
            {
                "detection.vehicle.detected",
                "detection.vehicle.enabled",
            }
        ),
    ),
    (
        "pet",
        frozenset(
            {
                "detection.pet.detected",
                "detection.pet.enabled",
                "detection.intrusion.petFilter",
            }
        ),
    ),
    (
        "loitering",
        frozenset(
            {
                "detection.loitering.detected",
                "detection.loitering.enabled",
            }
        ),
    ),
    (
        "sound",
        frozenset(
            {
                "detection.sound.detected",
                "detection.sound.enabled",
            }
        ),
    ),
)

_DETECTION_EVENT_CATEGORIES = frozenset(
    {"motion", "person", "vehicle", "pet", "loitering", "sound"}
)


def detection_event_type(msg_type: str | None) -> str | None:
    """Map an alarm msg_type onto one ImouDetectionEvent event_type, if any."""
    category = alarm_event_category(msg_type)
    if category == "pir":
        return "motion"
    if category in _DETECTION_EVENT_CATEGORIES:
        return category
    return None


def detection_event_types_for_device(device: ImouHaDevice) -> list[str]:
    """Return supported detection event types for a camera channel."""
    if device.channel_id is None:
        return []
    capability_ids = device.capability_ids
    if capability_ids is None:
        capability = device.capability_set
        if capability is None:
            return []
        known: set[str] = set(capability.events) | set(capability.properties)
    else:
        known = set(capability_ids)
    if not known:
        return []
    return [
        event_type
        for event_type, triggers in _DETECTION_CAPABILITIES
        if triggers.intersection(known)
    ]


def _iter_detection_events(
    coordinator: ImouDataUpdateCoordinator,
) -> list[tuple[str, ImouHaDevice]]:
    """One detection event entity per channel with at least one detection capability."""
    return [
        (PARAM_DETECTION, device)
        for device in coordinator.devices
        if detection_event_types_for_device(device)
    ]


_DOORBELL_CALL = frozenset(
    {
        "callbellevent",
        "call.session.called",
        "callevent",
        "callquickevent",
        "callsupplyevent",
        "calleventcall",
        "309100",
        "309200",
        "311000",
    }
)


def is_call_msg_type(msg_type: str | None) -> bool:
    """Return True when msg_type is an incoming call."""
    if not msg_type:
        return False
    key = msg_type.lower()
    if key.startswith("e_"):
        key = key[2:]
    return key in _DOORBELL_CALL


_CALL_SESSION_EVENT = "call.session.called"
_CALL_SESSION_SERVICES = frozenset(
    {
        "call.session.answer",
        "call.session.hangup",
        "call.session.refuse",
    }
)


def _iter_call_events(
    coordinator: ImouDataUpdateCoordinator,
) -> list[tuple[str, ImouHaDevice]]:
    """One call event per channel that reports a call feature."""
    return [
        (PARAM_CALL, device)
        for device in coordinator.devices
        if _device_offers_call(device)
    ]


def _device_offers_call(device: ImouHaDevice) -> bool:
    """True when this channel lists an incoming-call event or call controls."""
    if device.channel_id is None:
        return False
    capability_ids = device.capability_ids
    if capability_ids is None:
        capability = device.capability_set
        if capability is None:
            return False
        if _CALL_SESSION_EVENT in capability.events:
            return True
        return bool(_CALL_SESSION_SERVICES.intersection(capability.services))
    if _CALL_SESSION_EVENT in capability_ids:
        return True
    return bool(_CALL_SESSION_SERVICES.intersection(capability_ids))


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ImouConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Imou event entities."""
    async_add_imou_entities(entry, async_add_entities, ImouCallEvent, _iter_call_events)
    async_add_imou_entities(
        entry, async_add_entities, ImouDetectionEvent, _iter_detection_events
    )


class ImouCallEvent(ImouEntity, EventEntity):
    """Incoming call. Not a doorbell: recorders and cameras share this."""

    def __init__(
        self,
        coordinator: ImouDataUpdateCoordinator,
        config_entry: ImouConfigEntry,
        entity_type: str,
        device: ImouHaDevice,
    ) -> None:
        """Initialize the call event entity."""
        super().__init__(coordinator, config_entry, entity_type, device)
        self._attr_event_types = ["call"]

    @property
    def available(self) -> bool:
        """Unavailable when alarm push is off: we cannot hear a call."""
        return super().available and alarm_push_active(self._config_entry)

    async def async_added_to_hass(self) -> None:
        """Listen for alarm pushes that belong to this device."""
        await super().async_added_to_hass()
        self.async_on_remove(
            self.hass.bus.async_listen(EVENT_IMOU_ALARM, self._async_handle_alarm)
        )

    @callback
    def _async_handle_alarm(self, event: Event[dict[str, Any]]) -> None:
        """Fire when a classified call push matches this channel."""
        event_data = event.data
        if not self._event_matches_this_device(event_data):
            return
        msg_type = event_data.get("msg_type")
        if not is_call_msg_type(msg_type):
            return
        self._trigger_event("call", {"msg_type": msg_type})
        if self.platform is not None:
            self.async_write_ha_state()


class ImouDetectionEvent(ImouEntity, EventEntity):
    """Per-camera AI and motion detection event entity for UI automations."""

    def __init__(
        self,
        coordinator: ImouDataUpdateCoordinator,
        config_entry: ImouConfigEntry,
        entity_type: str,
        device: ImouHaDevice,
    ) -> None:
        """Initialize the detection event entity."""
        super().__init__(coordinator, config_entry, entity_type, device)
        self._attr_event_types = detection_event_types_for_device(device)

    @property
    def available(self) -> bool:
        """Unavailable when alarm push is off: detection events cannot arrive."""
        return super().available and alarm_push_active(self._config_entry)

    async def async_added_to_hass(self) -> None:
        """Listen for alarm pushes that belong to this device."""
        await super().async_added_to_hass()
        self.async_on_remove(
            self.hass.bus.async_listen(EVENT_IMOU_ALARM, self._async_handle_alarm)
        )

    @callback
    def _async_handle_alarm(self, event: Event[dict[str, Any]]) -> None:
        """Fire when a classified detection push matches this channel."""
        event_data = event.data
        if not self._event_matches_this_device(event_data):
            return
        msg_type = event_data.get("msg_type")
        event_type = detection_event_type(msg_type)
        if event_type is None or event_type not in self._attr_event_types:
            return
        attrs: dict[str, Any] = {"msg_type": msg_type}
        ai_tags = event_data.get("ai_tags")
        if isinstance(ai_tags, list) and ai_tags:
            attrs["ai_tags"] = ai_tags
        ai_copywriting = event_data.get("ai_copywriting")
        if isinstance(ai_copywriting, str) and ai_copywriting:
            attrs["ai_copywriting"] = ai_copywriting
        self._trigger_event(event_type, attrs)
        if self.platform is not None:
            self.async_write_ha_state()
