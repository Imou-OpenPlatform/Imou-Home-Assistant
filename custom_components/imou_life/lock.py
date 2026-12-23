"""Imou lock entities."""

from __future__ import annotations

from typing import Any

from homeassistant.components.lock import LockEntity
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from pyimouapi2.const import (
    PARAM_LOCK_CLOSE,
    PARAM_LOCK_OPEN,
    PARAM_LOCK_STATUS,
    PARAM_STATE,
    PARAM_V2_TARGET_ID,
)
from pyimouapi2.ha_device import ImouHaDevice

from .const import DOMAIN, EVENT_IMOU_ALARM, PARAM_LOCK
from .coordinator import ImouConfigEntry, ImouDataUpdateCoordinator
from .entity import ImouEntity, async_add_imou_entities

PARALLEL_UPDATES = 1

_UNLOCK_EVENTS = frozenset(
    {
        "control.lock.unlockevent",
        "control.lock.unlockrecord",
        "unlock",
        "unlock_alarm",
        "e_unlockalarm",
        "apopendoor",
    }
)
_LOCK_EVENTS = frozenset({"lock", "lock_alarm", "e_lockalarm"})
_JAMMED_EVENTS = frozenset({"control.lock.blocked"})


def _iter_locks(
    coordinator: ImouDataUpdateCoordinator,
) -> list[tuple[str, ImouHaDevice]]:
    """One lock entity per device that exposes remote lock control or state."""
    return [
        (PARAM_LOCK, device)
        for device in coordinator.devices
        if (
            PARAM_LOCK_OPEN in device.buttons
            or PARAM_LOCK_CLOSE in device.buttons
            or PARAM_LOCK_STATUS in device.sensors
        )
    ]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ImouConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Imou lock entities."""
    async_add_imou_entities(entry, async_add_entities, ImouLock, _iter_locks)


class ImouLock(ImouEntity, LockEntity):
    """Remote lock control via v2 control.lock.* services and status properties."""

    _attr_is_locked = True
    _push_jammed = False

    async def async_added_to_hass(self) -> None:
        """Listen for lock alarm pushes to update state immediately."""
        await super().async_added_to_hass()
        self.async_on_remove(
            self.hass.bus.async_listen(EVENT_IMOU_ALARM, self._handle_alarm_event)
        )

    @callback
    def _handle_coordinator_update(self) -> None:
        """Clear stale jammed push flag when polling reports normal locked/unlocked."""
        meta = self.device.sensors.get(PARAM_LOCK_STATUS)
        if meta is not None and str(meta.get(PARAM_STATE)).strip() in ("0", "1"):
            self._push_jammed = False
        super()._handle_coordinator_update()

    @callback
    def _handle_alarm_event(self, event: Event) -> None:
        data = event.data
        if data.get("device_id") != self.device.device_id:
            return
        msg_type = str(data.get("msg_type") or "").strip().lower()
        if msg_type in _UNLOCK_EVENTS:
            self._push_jammed = False
            self._apply_lock_state(locked=False)
        elif msg_type in _LOCK_EVENTS:
            self._push_jammed = False
            self._apply_lock_state(locked=True)
        elif msg_type in _JAMMED_EVENTS:
            self._push_jammed = True
            self.async_write_ha_state()

    def _apply_lock_state(self, *, locked: bool) -> None:
        if PARAM_LOCK_STATUS in self.device.sensors:
            self.device.sensors[PARAM_LOCK_STATUS][PARAM_STATE] = "0" if locked else "1"
        else:
            self._attr_is_locked = locked
        self.async_write_ha_state()

    @property
    def assumed_state(self) -> bool:
        """True when the device does not report control.lock.status/state."""
        return PARAM_LOCK_STATUS not in self.device.sensors

    @property
    def is_locked(self) -> bool | None:
        """Return lock state from control.lock.status/state, or local assumed state."""
        meta = self.device.sensors.get(PARAM_LOCK_STATUS)
        if meta is None:
            return self._attr_is_locked
        raw = meta.get(PARAM_STATE)
        if raw is None:
            return None
        text = str(raw).strip()
        if text == "0":
            return True
        if text == "1":
            return False
        return None

    @property
    def is_jammed(self) -> bool:
        """True when control.lock.state reports abnormal (2) or blocked push arrived."""
        if self._push_jammed:
            return True
        meta = self.device.sensors.get(PARAM_LOCK_STATUS)
        if meta is None:
            return False
        return (
            meta.get(PARAM_V2_TARGET_ID) == "control.lock.state"
            and str(meta.get(PARAM_STATE)).strip() == "2"
        )

    async def async_unlock(self, **kwargs: Any) -> None:
        """Unlock the door remotely."""
        await self._async_lock_operation(unlock=True)

    async def async_lock(self, **kwargs: Any) -> None:
        """Lock the door remotely."""
        await self._async_lock_operation(unlock=False)

    async def _async_lock_operation(self, *, unlock: bool) -> None:
        button_type = PARAM_LOCK_OPEN if unlock else PARAM_LOCK_CLOSE
        if button_type not in self.device.buttons:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="lock_action_unsupported",
                translation_placeholders={"name": self.device.device_name},
            )

        async def _op() -> None:
            await self.coordinator.device_manager.async_press_button(
                self.device,
                button_type,
                0,
            )

        await self._async_device_write(_op, translation_key="button_press_failed")
        self._push_jammed = False
        self._apply_lock_state(locked=not unlock)
