"""Device registry rows for Imou devices, and the links between them."""

from __future__ import annotations

import inspect
from collections.abc import Iterable, Sequence
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceEntry, DeviceInfo
from pyimouapi2.ha_device import ImouHaDevice

from .const import DOMAIN, imou_life_device_key, imou_life_device_keys_from_ids


def multi_channel_device_ids(devices: Iterable[ImouHaDevice]) -> set[str]:
    """Return account device ids that Home Assistant splits into channels.

    An NVR, and a camera with more than one lens, arrives as a single account
    device carrying several channels, and every channel becomes its own Home
    Assistant device.
    """
    channels_by_id: dict[str, set[str]] = {}
    for device in devices:
        if device.channel_id is None:
            continue
        channels_by_id.setdefault(device.device_id, set()).add(str(device.channel_id))
    return {
        device_id for device_id, channels in channels_by_id.items() if len(channels) > 1
    }


def parent_device_key(
    devices: Sequence[ImouHaDevice], device: ImouHaDevice
) -> str | None:
    """Return the registry key of the device this one belongs to, or None.

    An accessory paired to a gateway carries its parent's ids, and is only
    linked when that gateway is one of the devices here; a channel of a
    multi-channel device is linked to the account device it is part of.
    """
    own_key = imou_life_device_key(device)
    if device.parent_device_id:
        known = {imou_life_device_key(item) for item in devices}
        for candidate in imou_life_device_keys_from_ids(
            device.parent_device_id, None, device.parent_product_id
        ):
            if candidate != own_key and candidate in known:
                return candidate
        return None
    if device.channel_id is None:
        return None
    if device.device_id in multi_channel_device_ids(devices):
        return device.device_id
    return None


def imou_device_info(device: ImouHaDevice) -> DeviceInfo:
    """Return the registry row for one channel or accessory.

    Parent links are applied in ``async_register_imou_devices`` before platforms
    run; entities must not pass deprecated ``via_device`` in device info.
    """
    return DeviceInfo(
        identifiers={(DOMAIN, imou_life_device_key(device))},
        name=device.channel_name or device.device_name,
        manufacturer=device.manufacturer,
        model=device.model,
        sw_version=device.swversion,
        serial_number=device.device_id,
    )


def _registry_device_id(
    registry: dr.DeviceRegistry,
    config_entry_id: str,
    registry_key: str,
) -> str | None:
    """Return the device registry id for an Imou registry key, if registered."""
    row = registry_row_for_key_on_entry(registry, config_entry_id, registry_key)
    return row.id if row is not None else None


def registry_row_for_key_on_entry(
    registry: dr.DeviceRegistry,
    config_entry_id: str,
    registry_key: str,
) -> DeviceEntry | None:
    """Return the registry row for a key owned by one config entry."""
    identifier = (DOMAIN, registry_key)
    by_identifier = getattr(registry, "async_get_device_by_identifier", None)
    if by_identifier is not None:
        return by_identifier(identifier, config_entry_id)
    return registry.async_get_device(identifiers={identifier})


def registry_row_for_key(hass: HomeAssistant, registry_key: str) -> DeviceEntry | None:
    """Return the registry row for an Imou key on any loaded Imou entry.

    Home Assistant 2026.9+ rejects ``async_get_device`` for custom integrations;
    prefer ``async_get_device_by_identifier`` scoped to each Imou config entry.
    """
    registry = dr.async_get(hass)
    by_identifier = getattr(registry, "async_get_device_by_identifier", None)
    if by_identifier is not None:
        identifier = (DOMAIN, registry_key)
        for entry in hass.config_entries.async_entries(DOMAIN):
            row = by_identifier(identifier, entry.entry_id)
            if row is not None:
                return row
        return None
    return registry.async_get_device(identifiers={(DOMAIN, registry_key)})


def _supports_via_device_id(registry: dr.DeviceRegistry) -> bool:
    """Return True when this Home Assistant accepts via_device_id on create.

    CI and hacs.json still target 2025.4, which only knows ``via_device``.
    Home Assistant 2026.9+ rejects ``via_device`` as a hard error, so callers
    must pick the argument the running core still accepts.
    """
    return "via_device_id" in inspect.signature(registry.async_get_or_create).parameters


def is_account_device_row(entry: DeviceEntry) -> bool:
    """Return True for the row standing for a whole multi-channel device.

    Channels and accessories carry a suffixed identifier, so only the account
    device's own row has an identifier equal to its serial number.
    """
    serial = entry.serial_number
    if not serial:
        return False
    return any(
        domain == DOMAIN and ident == serial for domain, ident in entry.identifiers
    )


@callback
def async_remove_account_placeholder_device(
    hass: HomeAssistant, entry: ConfigEntry
) -> None:
    """Drop the old account row that only held integration-level entities."""
    registry = dr.async_get(hass)
    device = registry_row_for_key_on_entry(registry, entry.entry_id, entry.entry_id)
    if device is None:
        return
    registry.async_update_device(device.id, remove_config_entry_id=entry.entry_id)


@callback
def async_register_imou_devices(
    hass: HomeAssistant, entry: ConfigEntry, devices: Sequence[ImouHaDevice]
) -> None:
    """Create the registry rows for these devices, parents first.

    Platforms create a row for whatever device an entity belongs to, but a row
    can only point at a parent that already exists, and nothing says a gateway
    is set up before its accessories. Registering here, before the platforms
    run, gives every link something to resolve.
    """
    registry = dr.async_get(hass)
    multi_channel = multi_channel_device_ids(devices)
    seen: set[str] = set()
    for device in devices:
        if device.device_id not in multi_channel or device.device_id in seen:
            continue
        seen.add(device.device_id)
        registry.async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={(DOMAIN, device.device_id)},
            name=device.device_name,
            manufacturer=device.manufacturer,
            model=device.model,
            sw_version=device.swversion,
            serial_number=device.device_id,
        )
    prefer_via_device_id = _supports_via_device_id(registry)
    for device in sorted(devices, key=lambda item: bool(item.parent_device_id)):
        parent = parent_device_key(devices, device)
        create_kwargs: dict[str, Any] = {
            "config_entry_id": entry.entry_id,
            "identifiers": {(DOMAIN, imou_life_device_key(device))},
            "name": device.channel_name or device.device_name,
            "manufacturer": device.manufacturer,
            "model": device.model,
            "sw_version": device.swversion,
            "serial_number": device.device_id,
        }
        if parent is not None:
            if prefer_via_device_id:
                via_device_id = _registry_device_id(registry, entry.entry_id, parent)
                if via_device_id is not None:
                    create_kwargs["via_device_id"] = via_device_id
            else:
                create_kwargs["via_device"] = (DOMAIN, parent)
        registry.async_get_or_create(**create_kwargs)
