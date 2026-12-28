"""Imou button entities."""

from __future__ import annotations

import logging

import voluptuous as vol
from homeassistant.components.button import ButtonDeviceClass, ButtonEntity
from homeassistant.const import ATTR_ENTITY_ID, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_platform
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from pyimouapi2.const import (
    PARAM_DURATION,
    PARAM_LOCK_CLOSE,
    PARAM_LOCK_OPEN,
    PARAM_SIREN_START,
    PARAM_SIREN_STOP,
)
from pyimouapi2.exceptions import ImouException
from pyimouapi2.ha_device import ImouHaDevice

from .const import (
    DOMAIN,
    EVENT_AI_INSIGHT_TRIAL,
    PARAM_AI_INSIGHT_TRIAL,
    PARAM_PTZ,
    PARAM_RESTART_DEVICE,
    PARAM_SNAP_DETECT,
    PARAM_TRIAL_CONTACT_URL,
    SERVICE_CONTROL_MOVE_PTZ,
    SERVICE_DEVICE_SNAP_DETECT,
)
from .coordinator import ImouConfigEntry, ImouDataUpdateCoordinator
from .entity import ImouEntity, async_add_imou_entities
from .helpers import camera_channel_devices
from .insight_account import ImouAccountEntity, async_trial_dialog_copy

_LOGGER = logging.getLogger(__package__)

PARALLEL_UPDATES = 1

_SIREN_BUTTONS = frozenset({PARAM_SIREN_START, PARAM_SIREN_STOP})
_WHITE_LIGHT_BUTTONS = frozenset({"white_light_start", "white_light_stop"})
_LOCK_BUTTONS = frozenset({PARAM_LOCK_CLOSE})
_HIDDEN_BUTTONS = _SIREN_BUTTONS | _WHITE_LIGHT_BUTTONS | _LOCK_BUTTONS


def _iter_buttons(
    coordinator: ImouDataUpdateCoordinator,
) -> list[tuple[str, ImouHaDevice]]:
    """Return (button_type, device) pairs for supported buttons."""
    buttons = [
        (button_type, device)
        for device in coordinator.devices
        for button_type in device.buttons
        if button_type not in _HIDDEN_BUTTONS
    ]
    buttons.extend(
        (PARAM_SNAP_DETECT, device)
        for device in camera_channel_devices(coordinator.devices)
    )
    return buttons


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ImouConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Imou button entities."""
    async_add_imou_entities(entry, async_add_entities, ImouButton, _iter_buttons)
    async_add_entities(
        [ImouAiInsightTrialButton(entry.runtime_data.coordinator, entry)]
    )

    platform = entity_platform.async_get_current_platform()
    platform.async_register_entity_service(
        SERVICE_CONTROL_MOVE_PTZ,
        {
            vol.Required(PARAM_DURATION, default=500): vol.All(
                vol.Coerce(int), vol.Range(min=100, max=10000)
            ),
        },
        "async_handle_control_move_ptz",
    )


class ImouAiInsightTrialButton(ImouAccountEntity, ButtonEntity):
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self,
        coordinator: ImouDataUpdateCoordinator,
        config_entry: ImouConfigEntry,
    ) -> None:
        super().__init__(coordinator, config_entry, PARAM_AI_INSIGHT_TRIAL)

    async def async_press(self) -> None:
        url = str(self._config_entry.options.get(PARAM_TRIAL_CONTACT_URL) or "").strip()
        title, message = await async_trial_dialog_copy(self.hass, self._config_entry)
        if url:
            message = f"{message}\n\n{url}"
        self.hass.bus.async_fire(
            EVENT_AI_INSIGHT_TRIAL,
            {"title": title, "message": message},
        )


class ImouButton(ImouEntity, ButtonEntity):
    """Representation of an Imou button."""

    async def async_press(self) -> None:
        """Handle the button press."""
        if self._entity_type == PARAM_SNAP_DETECT:
            await self.hass.services.async_call(
                DOMAIN,
                SERVICE_DEVICE_SNAP_DETECT,
                {ATTR_ENTITY_ID: self.entity_id},
                blocking=True,
            )
            return
        await self._async_do_press(500)

    @property
    def icon(self) -> str | None:
        """Return button icons for actions without a device class."""
        if self._entity_type == PARAM_SNAP_DETECT:
            return "mdi:image-search"
        if self._entity_type == PARAM_LOCK_OPEN:
            return "mdi:lock-open-variant"
        return None

    @property
    def device_class(self) -> ButtonDeviceClass | None:
        """Return restart class for the reboot button."""
        if self._entity_type == PARAM_RESTART_DEVICE:
            return ButtonDeviceClass.RESTART
        return None

    @property
    def entity_category(self) -> EntityCategory | None:
        """Keep the reboot button out of the way of the PTZ controls."""
        if self._entity_type == PARAM_RESTART_DEVICE:
            return EntityCategory.CONFIG
        return None

    async def async_handle_control_move_ptz(self, duration: int) -> None:
        """Service: move PTZ for the given duration."""
        _LOGGER.debug(
            "PTZ move for %sms on entity type %s", duration, self._entity_type
        )
        if PARAM_PTZ not in self._entity_type:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="not_a_ptz_button",
                translation_placeholders={"entity_id": self.entity_id},
            )
        await self._async_do_press(duration)

    async def _async_do_press(self, duration: int) -> None:
        """Send button command to the cloud API."""
        try:
            await self.coordinator.device_manager.async_press_button(
                self.device,
                self._entity_type,
                duration,
            )
        except ImouException as e:
            self._raise_imou_ha_error(e, "button_press_failed")
