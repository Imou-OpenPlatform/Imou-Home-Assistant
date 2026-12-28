"""Support for Imou devices."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Mapping
from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceEntry

from .config_entry import ImouConfigEntry
from .const import (
    DEFAULT_UPDATE_INTERVAL,
    DOMAIN,
    PARAM_API_URL,
    PARAM_APP_ID,
    PARAM_APP_SECRET,
    PARAM_CALL,
    PARAM_DETECTION,
    PARAM_ENABLE_EVENT_PUSH,
    PARAM_ENABLE_POLLING,
    PARAM_EVENT_PUSH_TYPES,
    PARAM_EXCLUDED_DEVICES,
    PARAM_MOTION,
    PARAM_NOTIFY_ON_ALARM,
    PARAM_OVERCHARGE_SWITCH,
    PARAM_SELECTED_DEVICES,
    PARAM_UPDATE_INTERVAL,
    PARAM_WEBHOOK_ID,
    PARAM_WEBHOOK_URL,
    imou_life_device_key,
)
from .helpers import (
    get_excluded_device_ids,
    get_selected_device_ids,
    notify_services_from_entry_options,
)
from .runtime_data import get_runtime_data

_LOGGER: logging.Logger = logging.getLogger(__package__)

_UNSET = object()

_REPLACED_BUTTON_SUFFIXES = (
    "$siren_start",
    "$siren_stop",
    "$white_light_start",
    "$white_light_stop",
    "$lock_open",
    "$lock_close",
)
_REPLACED_SWITCH_SUFFIXES = ("$white_light", "$wide_dynamic", "$lock_remote")
_REPLACED_DOORBELL_SUFFIX = "$doorbell"
_REPLACED_MOTION_EVENT_SUFFIX = "$motion"
# Hidden until the platform returns control.lock.state for locks.
_HIDDEN_SENSOR_SUFFIXES = ("$lock_status",)


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Register integration-wide repair issues."""
    from .repairs import async_refresh_pyimouapi_dependency_issue

    await async_refresh_pyimouapi_dependency_issue(hass)
    return True


def async_remove_replaced_legacy_entities(
    hass: HomeAssistant, entry: ConfigEntry
) -> None:
    """Drop leftover entities replaced by newer platforms across upgrades."""
    registry = er.async_get(hass)
    for entity_entry in er.async_entries_for_config_entry(registry, entry.entry_id):
        unique_id = entity_entry.unique_id
        drop_select = entity_entry.domain == "select" and unique_id.endswith("$mode")
        drop_button = entity_entry.domain == "button" and unique_id.endswith(
            _REPLACED_BUTTON_SUFFIXES
        )
        drop_text = entity_entry.domain == "text"
        drop_switch = entity_entry.domain == "switch" and unique_id.endswith(
            _REPLACED_SWITCH_SUFFIXES
        )
        drop_doorbell = entity_entry.domain == "event" and unique_id.endswith(
            _REPLACED_DOORBELL_SUFFIX
        )
        drop_motion_event = entity_entry.domain == "event" and unique_id.endswith(
            _REPLACED_MOTION_EVENT_SUFFIX
        )
        drop_lock = entity_entry.domain == "lock"
        drop_sensor = entity_entry.domain == "sensor" and unique_id.endswith(
            _HIDDEN_SENSOR_SUFFIXES
        )
        if (
            drop_select
            or drop_button
            or drop_text
            or drop_switch
            or drop_doorbell
            or drop_motion_event
            or drop_lock
            or drop_sensor
        ):
            registry.async_remove(entity_entry.entity_id)


def async_remove_v2_replaced_numbers(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Drop legacy overcharge_switch number rows on V2 devices (now a switch)."""
    registry = er.async_get(hass)
    for device in entry.runtime_data.coordinator.devices:
        if device.capability_set is None:
            continue
        device_key = imou_life_device_key(device)
        entity_id = registry.async_get_entity_id(
            "number",
            DOMAIN,
            f"{device_key}${PARAM_OVERCHARGE_SWITCH}",
        )
        if entity_id is None:
            continue
        entity_entry = registry.async_get(entity_id)
        if entity_entry is None or entity_entry.config_entry_id != entry.entry_id:
            continue
        registry.async_remove(entity_id)


def async_remove_bulb_relay_switches(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Drop the old relay switch and alarm notify on a color bulb."""
    registry = er.async_get(hass)
    for device in entry.runtime_data.coordinator.devices:
        if device.bulb_light is None:
            continue
        device_key = imou_life_device_key(device)
        for suffix in ("switch", PARAM_NOTIFY_ON_ALARM):
            entity_id = registry.async_get_entity_id(
                "switch",
                DOMAIN,
                f"{device_key}${suffix}",
            )
            if entity_id is None:
                continue
            entity_entry = registry.async_get(entity_id)
            if entity_entry is None or entity_entry.config_entry_id != entry.entry_id:
                continue
            registry.async_remove(entity_id)


def async_remove_ungated_push_entities(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Drop Motion sensors and Call events this channel no longer offers.

    Only currently loaded devices are considered. A device left unchecked is
    already removed from the device list before this runs.
    """
    coordinator = entry.runtime_data.coordinator
    from .binary_sensor import _iter_motion_sensors
    from .event import _iter_call_events, _iter_detection_events

    allowed_motion = {
        imou_life_device_key(device) for _, device in _iter_motion_sensors(coordinator)
    }
    allowed_call = {
        imou_life_device_key(device) for _, device in _iter_call_events(coordinator)
    }
    allowed_detection = {
        imou_life_device_key(device)
        for _, device in _iter_detection_events(coordinator)
    }
    known = set(coordinator.devices_by_key)
    registry = er.async_get(hass)
    for entity_entry in er.async_entries_for_config_entry(registry, entry.entry_id):
        unique_id = entity_entry.unique_id
        device_key, sep, entity_type = unique_id.rpartition("$")
        if not sep or device_key not in known:
            continue
        drop = (
            (
                entity_entry.domain == "binary_sensor"
                and entity_type == PARAM_MOTION
                and device_key not in allowed_motion
            )
            or (
                entity_entry.domain == "event"
                and entity_type == PARAM_CALL
                and device_key not in allowed_call
            )
            or (
                entity_entry.domain == "event"
                and entity_type == PARAM_DETECTION
                and device_key not in allowed_detection
            )
        )
        if drop:
            registry.async_remove(entity_entry.entity_id)


def options_reload_signature(options: Mapping[str, Any]) -> tuple[object, ...]:
    """Return the subset of options that require unload and setup to apply.

    Everything else (decrypt switch and passwords, notify targets, camera
    defaults, local-record path) is read from ``entry.options`` on use, or
    refreshed on the live runtime, so changing it must not cost a full
    ``setMessageCallback`` off/on cycle and a rediscovery.
    """
    selected = options.get(PARAM_SELECTED_DEVICES, _UNSET)
    if selected is _UNSET:
        selected_sig: object = None
    elif isinstance(selected, list):
        # Order must not force a reload when the same set was re-saved.
        selected_sig = tuple(sorted(str(item) for item in selected))
    else:
        selected_sig = selected
    event_types = options.get(PARAM_EVENT_PUSH_TYPES) or []
    excluded = options.get(PARAM_EXCLUDED_DEVICES) or []
    excluded_sig = (
        tuple(sorted(str(item) for item in excluded))
        if isinstance(excluded, list)
        else ()
    )
    return (
        bool(options.get(PARAM_ENABLE_POLLING, True)),
        int(options.get(PARAM_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL)),
        selected_sig,
        bool(options.get(PARAM_ENABLE_EVENT_PUSH)),
        str(options.get(PARAM_WEBHOOK_URL) or ""),
        tuple(event_types),
        excluded_sig,
    )


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Migrate config entries to the current schema."""
    if entry.version >= 2:
        return True

    data = dict(entry.data)
    if not data.get(PARAM_WEBHOOK_ID):
        data[PARAM_WEBHOOK_ID] = uuid.uuid4().hex
        _LOGGER.debug("Added missing webhook_id to config entry %s", entry.entry_id)

    hass.config_entries.async_update_entry(entry, data=data, version=2)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ImouConfigEntry) -> bool:
    """Set up Imou Life from a config entry."""
    from .pyimouapi_deps import REQUIRED_PYIMOUAPI_VERSION, pyimouapi_dependency_status
    from .repairs import async_refresh_pyimouapi_dependency_issue

    ok, _raw = await hass.async_add_executor_job(pyimouapi_dependency_status)
    if not ok:
        await async_refresh_pyimouapi_dependency_issue(hass)
        _LOGGER.error(
            "Cannot set up Imou Life: pyimouapi2 %s is missing or incompatible",
            REQUIRED_PYIMOUAPI_VERSION,
        )
        return False

    from homeassistant.helpers.aiohttp_client import async_get_clientsession
    from pyimouapi2.device import ImouDeviceManager
    from pyimouapi2.ha_device import ImouHaDevice, ImouHaDeviceManager
    from pyimouapi2.openapi import ImouOpenApiClient

    from .const import PLATFORMS
    from .coordinator import ImouDataUpdateCoordinator
    from .devices import (
        async_register_imou_devices,
        async_remove_account_placeholder_device,
    )
    from .event_push import async_setup_event_push
    from .helpers import dormant_write_retry_wait_seconds
    from .insight_dashboard import async_setup_insight_dashboard
    from .insight_frontend import async_register_insight_trial_frontend
    from .insight_workbench import async_register_insight_workbench_services
    from .repairs import async_refresh_decrypt_library_issues
    from .runtime_data import ImouRuntimeData
    from .snap_detect import async_register_snap_detect_service
    from .webhook import async_flush_pending_alarms

    _LOGGER.debug("Setting up imou_life")
    imou_client = ImouOpenApiClient(
        entry.data[PARAM_APP_ID],
        entry.data[PARAM_APP_SECRET],
        entry.data[PARAM_API_URL],
        session=async_get_clientsession(hass),
    )
    # Registered before anything can fail so a retried setup never leaks a session.
    entry.async_on_unload(imou_client.async_close)
    device_manager = ImouDeviceManager(imou_client)
    imou_device_manager = ImouHaDeviceManager(
        device_manager,
        dormant_write_retry_wait_seconds=dormant_write_retry_wait_seconds(entry),
    )
    coordinator = ImouDataUpdateCoordinator(hass, imou_device_manager, entry)
    runtime = ImouRuntimeData(coordinator=coordinator, client=imou_client)
    entry.runtime_data = runtime
    runtime.push_ready = False

    try:
        await async_setup_event_push(hass, entry, imou_client, runtime)
    except Exception:
        _LOGGER.exception(
            "Failed to set up event push (non-fatal, integration continues normally)"
        )
    runtime.reload_signature = options_reload_signature(entry.options)

    await async_register_insight_trial_frontend(hass)
    await coordinator.async_config_entry_first_refresh()
    async_remove_replaced_legacy_entities(hass, entry)
    async_remove_ungated_push_entities(hass, entry)
    async_remove_bulb_relay_switches(hass, entry)
    async_remove_v2_replaced_numbers(hass, entry)

    @callback
    def _async_register_devices(devices: list[ImouHaDevice]) -> None:
        async_register_imou_devices(hass, entry, coordinator.devices)

    @callback
    def _async_drop_register_callback() -> None:
        if _async_register_devices in coordinator.new_device_callbacks:
            coordinator.new_device_callbacks.remove(_async_register_devices)

    # Discovery callbacks run in the order they were added, so registering here
    # keeps a device discovered later ahead of the platforms adding entities.
    coordinator.new_device_callbacks.append(_async_register_devices)
    entry.async_on_unload(_async_drop_register_callback)
    async_register_imou_devices(hass, entry, coordinator.devices)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    async_remove_account_placeholder_device(hass, entry)
    runtime.push_ready = True
    async_flush_pending_alarms(hass, runtime)

    @callback
    def _async_keep_polling() -> None:
        pass

    entry.async_on_unload(coordinator.async_add_listener(_async_keep_polling))
    entry.async_on_unload(entry.add_update_listener(async_update_options))
    entry.async_on_unload(runtime.countdown.async_unload)
    async_register_snap_detect_service(hass)
    async_register_insight_workbench_services(hass)
    await async_setup_insight_dashboard(hass, entry)
    await async_refresh_decrypt_library_issues(hass)
    await async_refresh_pyimouapi_dependency_issue(hass)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ImouConfigEntry) -> bool:
    """Unload a config entry."""
    from pyimouapi2.openapi import ImouOpenApiClient

    from .const import (
        PLATFORMS,
        SERVICE_DEVICE_SNAP_DETECT,
        SERVICE_REFRESH_AI_INSIGHT_BRIEFING,
        SERVICE_SEARCH_AI_ALARMS,
    )
    from .event_push import async_teardown_event_push
    from .insight_dashboard import async_unload_insight_dashboard
    from .record_cover import async_remove_record_covers
    from .record_hls_proxy import async_remove_record_hls_proxy_sessions
    from .record_playback_hls import async_remove_record_playback_sources
    from .repairs import async_delete_decrypt_library_issues, async_delete_quota_issue

    _LOGGER.debug("Unloading entry %s", entry.entry_id)
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    async_delete_quota_issue(hass, entry)
    other_active = any(
        candidate.entry_id != entry.entry_id
        and candidate.state
        in (ConfigEntryState.LOADED, ConfigEntryState.SETUP_IN_PROGRESS)
        for candidate in hass.config_entries.async_entries(DOMAIN)
    )
    if not other_active:
        async_delete_decrypt_library_issues(hass)
        if hass.services.has_service(DOMAIN, SERVICE_DEVICE_SNAP_DETECT):
            hass.services.async_remove(DOMAIN, SERVICE_DEVICE_SNAP_DETECT)
        if hass.services.has_service(DOMAIN, SERVICE_SEARCH_AI_ALARMS):
            hass.services.async_remove(DOMAIN, SERVICE_SEARCH_AI_ALARMS)
        if hass.services.has_service(DOMAIN, SERVICE_REFRESH_AI_INSIGHT_BRIEFING):
            hass.services.async_remove(DOMAIN, SERVICE_REFRESH_AI_INSIGHT_BRIEFING)
    await async_unload_insight_dashboard(hass, entry)
    await async_remove_record_playback_sources(hass, entry.entry_id)
    await async_remove_record_hls_proxy_sessions(hass, entry.entry_id)
    async_remove_record_covers(hass, entry.entry_id)

    webhook_id = entry.data.get(PARAM_WEBHOOK_ID, "")
    if not webhook_id:
        return True

    # Turning event push off in the options saves them before the reload, so
    # entry.options already says "off" by the time we get here. What has to be
    # switched off in the cloud is what setup actually turned on, which is the
    # only thing the runtime records.
    runtime = get_runtime_data(entry)
    if runtime is None or not runtime.push_enabled:
        await async_teardown_event_push(hass, entry)
        return True

    # Reuse the setup client so its accessToken is still valid; a fresh client
    # would have to fetch a token before it could disable the callback.
    client = runtime.client
    spare_client = None
    if client is None:
        spare_client = client = ImouOpenApiClient(
            entry.data[PARAM_APP_ID],
            entry.data[PARAM_APP_SECRET],
            entry.data[PARAM_API_URL],
        )
    try:
        await async_teardown_event_push(hass, entry, client)
    except Exception:
        _LOGGER.exception("Failed to tear down Imou event push during unload")
    finally:
        if spare_client is not None:
            await spare_client.async_close()

    return True


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Clean up process-level caches when a config entry is permanently removed."""
    from .event_push import forget_push_subscribed_types

    forget_push_subscribed_types(hass, entry)


async def async_update_options(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Apply option changes, reloading only when setup-time settings change."""
    from .helpers import (
        alarm_pictures_enabled,
        dormant_write_retry_wait_seconds,
    )

    runtime = get_runtime_data(entry)
    new_signature = options_reload_signature(entry.options)
    if runtime is not None and runtime.defer_reload:
        runtime.reload_pending = new_signature != runtime.reload_signature
        runtime.notify_services = notify_services_from_entry_options(
            hass, entry.options
        )
        runtime.selected_devices = get_selected_device_ids(entry)
        runtime.coordinator.device_manager.set_dormant_write_retry_wait_seconds(
            dormant_write_retry_wait_seconds(entry)
        )
        return
    if runtime is not None and runtime.reload_signature == new_signature:
        runtime.notify_services = notify_services_from_entry_options(
            hass, entry.options
        )
        runtime.selected_devices = get_selected_device_ids(entry)
        runtime.coordinator.device_manager.set_dormant_write_retry_wait_seconds(
            dormant_write_retry_wait_seconds(entry)
        )
        # Soft path never rebuilds the decoder. Clearing the sticky failure
        # flag lets a later alarm retry after the user drops the .so files in.
        if alarm_pictures_enabled(entry.options):
            runtime.pic_decoder_failed = False
            runtime.pic_decoder = None
        _LOGGER.debug(
            "Applied soft option changes for entry %s without reload", entry.entry_id
        )
        return

    _LOGGER.debug("Reloading entry %s after option changes", entry.entry_id)
    await hass.config_entries.async_reload(entry.entry_id)


async def async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload config entry."""
    _LOGGER.debug("Reloading entry %s", entry.entry_id)
    await hass.config_entries.async_reload(entry.entry_id)


def _device_id_from_entry(device_entry: DeviceEntry) -> str | None:
    """Extract Imou device_id from a HA device registry entry."""
    if device_entry.serial_number:
        return device_entry.serial_number
    for domain, ident in device_entry.identifiers:
        if domain == DOMAIN:
            return ident.split("_", 1)[0]
    return None


def _sibling_channel_names(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    device_entry: DeviceEntry,
    device_id: str,
) -> list[str]:
    """Return the other Home Assistant devices sharing one Imou device id.

    An NVR, and a camera with more than one lens, is reported by the account
    as one device carrying several channels, and each channel becomes its own
    device here.
    """
    from .devices import is_account_device_row

    device_registry = dr.async_get(hass)
    return sorted(
        entry.name_by_user or entry.name or entry.id
        for entry in dr.async_entries_for_config_entry(
            device_registry, config_entry.entry_id
        )
        if entry.id != device_entry.id
        and _device_id_from_entry(entry) == device_id
        and not is_account_device_row(entry)
    )


async def async_remove_config_entry_device(
    hass: HomeAssistant, config_entry: ConfigEntry, device_entry: DeviceEntry
) -> bool:
    """Persist exclusion so the next poll does not re-add the device."""
    from .devices import is_account_device_row

    device_name = device_entry.name_by_user or device_entry.name or device_entry.id
    device_id = _device_id_from_entry(device_entry)
    if not device_id:
        raise HomeAssistantError(
            f"Cannot remove device {device_name}: missing Imou device id",
            translation_domain=DOMAIN,
            translation_key="remove_device_missing_id",
            translation_placeholders={"name": device_name},
        )

    # Exclusion is recorded per account device, which is the granularity the
    # cloud and the push messages use. One channel of a multi-channel device
    # cannot be expressed in it, and removing the whole device id here would
    # take its sibling channels out of Home Assistant along with whatever the
    # user had named or automated on them. Removing the row that stands for the
    # whole account device is that exclusion, so it is allowed to proceed.
    siblings = (
        []
        if is_account_device_row(device_entry)
        else _sibling_channel_names(hass, config_entry, device_entry, device_id)
    )
    if siblings:
        siblings_text = ", ".join(siblings)
        raise HomeAssistantError(
            f"Cannot remove {device_name}: it is one channel of Imou device "
            f"{device_id}, which also covers {siblings_text}. Deselect the whole "
            "device in the integration options to stop polling it, or disable "
            "this channel's entities to hide it",
            translation_domain=DOMAIN,
            translation_key="remove_device_has_siblings",
            translation_placeholders={
                "name": device_name,
                "device_id": device_id,
                "siblings": siblings_text,
            },
        )

    selected = get_selected_device_ids(config_entry)
    if selected is None:
        runtime = get_runtime_data(config_entry)
        if runtime is None:
            raise HomeAssistantError(
                f"Cannot remove device {device_name}: integration is not loaded",
                translation_domain=DOMAIN,
                translation_key="remove_device_no_runtime",
                translation_placeholders={"name": device_name},
            )
        all_ids = {d.device_id for d in runtime.coordinator.devices_by_key.values()}
        # Already absent from the live map (deleted in the Imou app, or never
        # discovered this session): nothing to exclude — allow the registry drop.
        if device_id not in all_ids:
            return True
        # Remember the exclusion. Writing the rest of the account as an
        # allow-list would hide devices bound later.
        excluded = sorted(get_excluded_device_ids(config_entry) | {device_id})
        hass.config_entries.async_update_entry(
            config_entry,
            options={**config_entry.options, PARAM_EXCLUDED_DEVICES: excluded},
        )
        _LOGGER.debug("Excluded device %s while polling all devices", device_id)
        return True

    selected = [i for i in selected if i != device_id]
    hass.config_entries.async_update_entry(
        config_entry,
        options={**config_entry.options, PARAM_SELECTED_DEVICES: selected},
    )
    runtime = get_runtime_data(config_entry)
    if runtime is not None:
        runtime.selected_devices = selected

    _LOGGER.debug("Removed device %s from selected_devices", device_id)
    return True
