"""Shared helpers for Imou Life."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import translation
from homeassistant.helpers.selector import SelectOptionDict
from pyimouapi2.device import ImouDeviceSummary
from pyimouapi2.ha_device import ImouHaDevice
from pyimouapi2.openapi import ImouOpenApiClient

from .const import (
    DEFAULT_DORMANT_WRITE_RETRY_WAIT,
    DEFAULT_EVENT_PUSH_TYPES,
    DEFAULT_LOCAL_RECORD_DURATION,
    DEFAULT_UPDATE_INTERVAL,
    DOMAIN,
    EVENT_PUSH_TYPE_CAPABILITY_EVENT,
    PARAM_DORMANT_WRITE_RETRY_WAIT,
    PARAM_ENABLE_EVENT_PUSH,
    PARAM_ENABLE_POLLING,
    PARAM_EVENT_PUSH_TYPES,
    PARAM_EXCLUDED_DEVICES,
    PARAM_LOCAL_RECORD_DURATION,
    PARAM_NOTIFY_SERVICES,
    PARAM_SELECTED_DEVICES,
    PARAM_UPDATE_INTERVAL,
    imou_life_device_keys_from_ids,
    migrate_legacy_event_push_types,
)
from .devices import registry_row_for_key


def dormant_write_retry_wait_seconds(entry: ConfigEntry) -> int:
    """Seconds to wait before retrying a control on a sleeping device."""
    return int(
        entry.options.get(
            PARAM_DORMANT_WRITE_RETRY_WAIT, DEFAULT_DORMANT_WRITE_RETRY_WAIT
        )
    )


def get_selected_device_ids(entry: ConfigEntry) -> list[str] | None:
    """Return selected device ids, or None when selection means all devices.

    Empty list means poll/accept none. Missing key means no filter (all).
    Options take precedence over data; an explicit empty list is preserved.
    """
    if PARAM_SELECTED_DEVICES in entry.options:
        return list(entry.options[PARAM_SELECTED_DEVICES])
    if PARAM_SELECTED_DEVICES in entry.data:
        return list(entry.data[PARAM_SELECTED_DEVICES])
    return None


def get_excluded_device_ids(entry: ConfigEntry) -> set[str]:
    """Return device ids removed while the account was set to all devices."""
    raw = entry.options.get(PARAM_EXCLUDED_DEVICES) or []
    if not isinstance(raw, list):
        return set()
    return {str(item) for item in raw}


def event_push_type_active(entry: ConfigEntry, push_type: str) -> bool:
    """Return True when event push is on and this subscribe type is selected."""
    if not entry.options.get(PARAM_ENABLE_EVENT_PUSH):
        return False
    return push_type in configured_event_push_types(entry)


def iot_property_push_active(entry: ConfigEntry) -> bool:
    """Legacy helper: always False now that v1 iotProperty is dropped."""
    del entry
    return False


def alarm_push_active(entry: ConfigEntry) -> bool:
    """Return True when capability events are active so alarm entities listen."""
    return event_push_type_active(entry, EVENT_PUSH_TYPE_CAPABILITY_EVENT)


def alarm_pictures_enabled(options: Mapping[str, Any]) -> bool:
    """Alarm pictures are always decrypted on this Home Assistant."""
    del options
    return True


def configured_event_push_types(entry: ConfigEntry) -> list[str]:
    """Return effective push types, including 1.x alarm → capability_event."""
    raw = entry.options.get(PARAM_EVENT_PUSH_TYPES, DEFAULT_EVENT_PUSH_TYPES)
    strings = [str(value) for value in raw] if raw else []
    return migrate_legacy_event_push_types(strings)


def stored_event_push_types_needs_migration(entry: ConfigEntry) -> list[str] | None:
    """Return migrated types when options should be rewritten, else None."""
    raw = entry.options.get(PARAM_EVENT_PUSH_TYPES, DEFAULT_EVENT_PUSH_TYPES)
    strings = [str(value) for value in raw] if raw else []
    migrated = migrate_legacy_event_push_types(strings)
    if migrated == strings:
        return None
    return migrated


def migrate_stored_event_push_types(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Persist migrated push types so Configure matches runtime behaviour."""
    migrated = stored_event_push_types_needs_migration(entry)
    if migrated is None:
        return
    options = dict(entry.options)
    options[PARAM_EVENT_PUSH_TYPES] = migrated
    hass.config_entries.async_update_entry(entry, options=options)


def effective_entry_config(entry: ConfigEntry) -> dict[str, Any]:
    """Return the options that actually drive runtime behaviour."""
    selected = get_selected_device_ids(entry)
    enable_polling = bool(entry.options.get(PARAM_ENABLE_POLLING, True))
    update_interval = int(
        entry.options.get(PARAM_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL)
    )
    enable_push = bool(entry.options.get(PARAM_ENABLE_EVENT_PUSH))
    return {
        "enable_polling": enable_polling,
        "update_interval_seconds": update_interval if enable_polling else None,
        "enable_event_push": enable_push,
        "event_push_types": configured_event_push_types(entry) if enable_push else [],
        "alarm_pictures": alarm_pictures_enabled(entry.options),
        "local_record_duration_seconds": int(
            entry.options.get(
                PARAM_LOCAL_RECORD_DURATION, DEFAULT_LOCAL_RECORD_DURATION
            )
        ),
        "selected_devices_count": None if selected is None else len(selected),
        "dormant_write_retry_wait_seconds": dormant_write_retry_wait_seconds(entry),
    }


def decrypt_pictures_active(entry: ConfigEntry) -> bool:
    """Return True when this entry can decrypt alarm stills onto the host."""
    return alarm_push_active(entry) and alarm_pictures_enabled(entry.options)


def camera_channel_devices(devices: Iterable[ImouHaDevice]) -> list[ImouHaDevice]:
    """Return camera channels, not plugs or other accessories."""
    return [device for device in devices if device.channel_id is not None]


def resolve_ha_device_key(
    hass: HomeAssistant,
    device_id: str | None,
    channel_id: object | None = None,
    product_id: str | None = None,
) -> str | None:
    """Return the first registry key that matches a registered HA device."""
    for key in imou_life_device_keys_from_ids(device_id, channel_id, product_id):
        if registry_row_for_key(hass, key) is not None:
            return key
    return None


def resolve_ha_device_entry(
    hass: HomeAssistant,
    device_id: str | None,
    channel_id: object | None = None,
    product_id: str | None = None,
) -> dr.DeviceEntry | None:
    """Return the HA device registry row for Imou ids, if registered."""
    key = resolve_ha_device_key(hass, device_id, channel_id, product_id)
    if key is None:
        return None
    return registry_row_for_key(hass, key)


def resolve_ha_device_name(
    hass: HomeAssistant,
    device_id: str | None,
    channel_id: object | None = None,
    product_id: str | None = None,
) -> str | None:
    """Return HA device display name for Imou ids, or None if not registered."""
    device = resolve_ha_device_entry(hass, device_id, channel_id, product_id)
    if device is None:
        return None
    return device.name_by_user or device.name


def resolve_ui_language(language: str | None) -> str:
    """Map HA language tags onto translation filenames."""
    if not isinstance(language, str) or not language.strip():
        return "en"
    if language.lower().startswith("zh"):
        return "zh-Hans"
    return language


def display_language(system: str | None, user: str | None) -> str:
    """Prefer the signed-in user's language, then the system language."""
    if isinstance(user, str) and user.strip():
        return resolve_ui_language(user)
    return resolve_ui_language(system)


def translated_name_override(original: str | None, translated: str) -> str | None:
    """Registry override for a name, or None when the original already matches."""
    if original == translated:
        return None
    return translated


async def async_display_language(hass: HomeAssistant) -> str:
    """Language for dashboards and names: the owner's profile, else the system."""
    return display_language(hass.config.language, await _owner_ui_language(hass))


async def _owner_ui_language(hass: HomeAssistant) -> str | None:
    """Return the owner's frontend language, if a profile has one."""
    try:
        owner = await hass.auth.async_get_owner()
    except Exception:
        return None
    if owner is None:
        return None
    try:
        from homeassistant.components.frontend.storage import async_user_store

        user_store = await async_user_store(hass, owner.id)
    except Exception:
        return None
    user_data = (
        user_store[1]
        if isinstance(user_store, tuple) and len(user_store) == 2
        else getattr(user_store, "data", None)
    )
    if not isinstance(user_data, dict):
        return None
    raw = user_data.get("language")
    if not isinstance(raw, dict):
        return None
    value = raw.get("language")
    if isinstance(value, str) and value.strip():
        return value
    return None


def fill_template(template: str, fallback: str, **values: str) -> str:
    """Format a translation template; never raise for bad placeholders."""
    try:
        return template.format(**values)
    except (KeyError, IndexError, ValueError):
        try:
            return fallback.format(**values)
        except (KeyError, IndexError, ValueError):
            return fallback


def alarm_type_option_key(msg_type: str) -> str:
    """Map a protocol id onto a hassfest-safe selector option key."""
    return msg_type.lower().replace(".", "-")


def selector_option_label(
    hass: HomeAssistant,
    language: str | None,
    selector: str,
    key: str,
    fallback: str,
) -> str:
    """Return a selector option label, or fallback if the cache has no key."""
    resolved = resolve_ui_language(language)
    translations = translation.async_get_cached_translations(
        hass, resolved, "selector", DOMAIN
    )
    translation_key = f"component.{DOMAIN}.selector.{selector}.options.{key}"
    return translations.get(translation_key, fallback)


def format_device_label(hass: HomeAssistant, summary: ImouDeviceSummary) -> str:
    """Build a human-readable device label for config/options selectors."""
    translations = translation.async_get_cached_translations(
        hass, resolve_ui_language(hass.config.language), "selector", DOMAIN
    )
    name = summary.name
    label = (
        f"{name} ({summary.model})"
        if summary.model and summary.model != "unknown"
        else name
    )
    status_key = f"component.{DOMAIN}.selector.device_status.options.{summary.status}"
    status_text = translations.get(status_key)
    if status_text:
        label += f" [{status_text}]"
    return label


def _enabled_notify_entities(hass: HomeAssistant) -> list[er.RegistryEntry]:
    """Enabled notify entities, which are the current notification targets."""
    registry = er.async_get(hass)
    return [
        entry
        for entry in registry.entities.values()
        if entry.domain == "notify" and entry.disabled_by is None
    ]


def _notify_entity_label(hass: HomeAssistant, entry: er.RegistryEntry) -> str:
    state = hass.states.get(entry.entity_id)
    if state is not None and state.name and state.name != entry.entity_id:
        return state.name
    if entry.original_name:
        return entry.original_name
    return entry.entity_id


def notify_entity_target(hass: HomeAssistant, target: str) -> str | None:
    """Return a notify entity id when this target is not also a notify service.

    A same-named service keeps the service path, which can carry the alarm
    picture. An entity is delivered with ``notify.send_message``.
    """
    entry = er.async_get(hass).async_get(target)
    if entry is None or entry.domain != "notify" or entry.disabled_by is not None:
        return None
    parts = _split_notify_target(target)
    if parts is not None and hass.services.has_service(*parts):
        return None
    return entry.entity_id


def default_notify_service_targets(hass: HomeAssistant) -> list[str]:
    """Default alarm/detect notify targets: web drawer + companion app services.

    Companion apps also expose notify entities, but their services reach the
    same phones; keeping the default to service ids avoids two messages per
    alarm while notify entities remain selectable for other integrations.
    """
    targets = ["notify.persistent_notification"]
    notify = hass.services.async_services().get("notify", {})
    targets.extend(
        f"notify.{name}" for name in notify if name.startswith("mobile_app_")
    )
    return sorted(targets)


async def async_deliver_message_to_targets(
    hass: HomeAssistant,
    title: str,
    message: str,
    notify_services: list[str],
    *,
    image_url: str | None = None,
) -> None:
    """Send a title/message to configured notify or persistent_notification targets."""
    for svc in notify_services:
        parts = _split_notify_target(svc)
        if parts is None:
            continue
        domain, service = parts
        if domain == "persistent_notification" and service == "create":
            persistent_notification.async_create(hass, message, title=title)
            continue
        if domain == "notify" and service == "persistent_notification":
            await hass.services.async_call(
                "notify",
                "persistent_notification",
                {"message": message, "title": title},
                blocking=False,
            )
            continue
        if entity_id := notify_entity_target(hass, svc):
            await hass.services.async_call(
                "notify",
                "send_message",
                {"entity_id": entity_id, "message": message, "title": title},
                blocking=False,
            )
            continue
        if domain == "notify":
            data: dict[str, Any] = {"message": message, "title": title}
            if image_url and service.startswith("mobile_app_"):
                data["data"] = {"image": image_url}
            await hass.services.async_call(domain, service, data, blocking=False)


def _split_notify_target(target: str) -> tuple[str, str] | None:
    """Split a configured target into (domain, service); bare names are notify."""
    target = target.strip()
    if not target:
        return None
    if "." in target:
        domain, service = target.split(".", 1)
        return domain, service
    return "notify", target


def parse_notify_services(raw: Any) -> list[str]:
    """Normalize stored notify options to a list of domain.service ids."""
    if isinstance(raw, list):
        return [str(item).strip() for item in raw if str(item).strip()]
    if isinstance(raw, str) and raw.strip():
        return [part.strip() for part in raw.split(",") if part.strip()]
    return []


def notify_services_from_entry_options(
    hass: HomeAssistant, options: Mapping[str, Any]
) -> list[str]:
    """Return configured notify targets, or the integration default when unset."""
    if PARAM_NOTIFY_SERVICES not in options:
        return default_notify_service_targets(hass)
    return parse_notify_services(options.get(PARAM_NOTIFY_SERVICES))


_NOTIFY_SERVICES_NOT_TARGETS = frozenset({"send_message"})


def notify_service_selector_options(
    hass: HomeAssistant, stored: list[str]
) -> list[SelectOptionDict]:
    """Return notify targets plus any saved non-notify actions.

    ``notify.send_message`` is a generic action, not a destination, so it is
    omitted unless the user already saved it.
    """
    notify = hass.services.async_services().get("notify", {})
    labels: dict[str, str] = {}
    for name in notify:
        if name in _NOTIFY_SERVICES_NOT_TARGETS:
            continue
        service_id = f"notify.{name}"
        labels[service_id] = service_id
    for entry in _enabled_notify_entities(hass):
        labels.setdefault(entry.entity_id, _notify_entity_label(hass, entry))
    for extra in stored:
        labels.setdefault(extra, extra)
    return [SelectOptionDict(value=item, label=labels[item]) for item in sorted(labels)]


async def async_build_device_map(
    hass: HomeAssistant, api_client: ImouOpenApiClient
) -> dict[str, str]:
    """Fetch device summaries and return {device_id: label}."""
    from pyimouapi2.device import ImouDeviceManager

    manager = ImouDeviceManager(api_client)
    summaries = await manager.async_get_device_summaries()
    return {s.device_id: format_device_label(hass, s) for s in summaries}
