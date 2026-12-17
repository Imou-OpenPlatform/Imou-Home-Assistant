"""Tests for Imou Life diagnostics."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from custom_components.imou_life.const import (
    DOMAIN,
    PARAM_ATTACH_DECRYPTED_THUMBNAIL,
    PARAM_DEFAULT_DEVICE_PASSWORD,
    PARAM_DEVICE_PASSWORDS,
    PARAM_EVENT_PUSH_TYPES,
    PARAM_WEBHOOK_ID,
    imou_life_device_key,
)
from custom_components.imou_life.diagnostics import (
    async_get_config_entry_diagnostics,
    async_get_device_diagnostics,
)
from custom_components.imou_life.runtime_data import ImouRuntimeData
from homeassistant.helpers import device_registry as dr
from pyimouapi2.const import PARAM_REF, PARAM_STATE, PARAM_SUPPORTED, PARAM_VALUE_TYPE
from pyimouapi2.ha_device import DeviceStatus, ImouHaDevice
from pytest_homeassistant_custom_component.common import MockConfigEntry

from . import USER_INPUT


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_diagnostics_redacts_secrets(hass) -> None:
    """Diagnostics must not expose App Secret."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={**USER_INPUT, PARAM_WEBHOOK_ID: "abcd1234efgh5678"},
        options={"enable_event_push": True},
    )
    entry.add_to_hass(hass)
    coordinator = MagicMock()
    coordinator.last_update_success = True
    entry.runtime_data = ImouRuntimeData(coordinator=coordinator)

    result = await async_get_config_entry_diagnostics(hass, entry)

    assert "app_secret" not in result
    assert result["app_id"] == "test…"
    assert result["webhook_id"] == "abcd1234…"
    assert result["event_push_enabled"] is True
    assert result["last_update_success"] is True
    assert "pyimouapi_version" in result
    assert result["event_push"]["enabled"] is True
    assert result["event_push"]["recent_msg_type_counts"] == {}


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_diagnostics_includes_push_msg_counts(hass) -> None:
    """Diagnostics expose runtime push msgType counters."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={**USER_INPUT, PARAM_WEBHOOK_ID: "abcd1234efgh5678"},
        options={
            "enable_event_push": True,
            PARAM_EVENT_PUSH_TYPES: ["alarm", "device_status"],
            "webhook_url": "https://example.com/hook",
        },
    )
    entry.add_to_hass(hass)
    runtime = ImouRuntimeData(coordinator=MagicMock())
    runtime.record_push_msg("closeCamera")
    runtime.record_push_msg("abAlarmSound")
    entry.runtime_data = runtime

    result = await async_get_config_entry_diagnostics(hass, entry)
    event_push = result["event_push"]

    assert event_push["enabled"] is True
    assert event_push["webhook_url_configured"] is True
    # Legacy "alarm" maps to device capability events for runtime.
    assert event_push["configured"] == [
        "capability_event",
        "device_status",
    ]
    assert event_push["event_push_types"] == [
        "capability_event",
        "device_status",
    ]
    assert event_push["subscribed"] == []
    assert event_push["arrived_unhandled"] == {}
    assert event_push["base_push"] == "1"
    assert event_push["recent_msg_type_counts"] == {
        "closeCamera": 1,
        "abAlarmSound": 1,
    }
    assert event_push["last_msg_type"] == "abAlarmSound"
    assert event_push["last_received_at"] is not None
    assert result["effective"]["enable_event_push"] is True
    assert result["effective"]["event_push_types"] == [
        "capability_event",
        "device_status",
    ]
    assert result["effective"]["enable_polling"] is True


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_device_diagnostics_includes_device_fields(hass) -> None:
    """Device diagnostics must carry ids, model, and entity summaries."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={**USER_INPUT, PARAM_WEBHOOK_ID: "abcd1234efgh5678"},
        options={"selected_devices": ["SN123"]},
    )
    entry.add_to_hass(hass)

    device = ImouHaDevice("SN123", "Front", "Imou", "IPC-A1", "1.0.0")
    device.set_channel_id("0")
    device.set_product_id("PROD1")
    device.set_capability_ids({"detection.motion.enabled", "detection.person.enabled"})
    device.set_device_capability_ids({"power.battery.level"})
    device.sensors["status"] = {PARAM_STATE: DeviceStatus.ONLINE.value}
    device.switches["motion_detect"] = {PARAM_STATE: True}
    device_key = imou_life_device_key(device)

    coordinator = MagicMock()
    coordinator.devices_by_key = {device_key: device}
    coordinator.last_update_success = True
    entry.runtime_data = ImouRuntimeData(
        coordinator=coordinator, selected_devices=["SN123"]
    )

    device_registry = dr.async_get(hass)
    device_entry = device_registry.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, device_key)},
        name="Front",
        serial_number="SN123",
    )

    result = await async_get_device_diagnostics(hass, entry, device_entry)

    assert result["device_id"] == "SN123"
    assert result["channel_id"] == "0"
    assert result["product_id"] == "PROD1"
    assert result["model"] == "IPC-A1"
    assert result["manufacturer"] == "Imou"
    assert result["sw_version"] == "1.0.0"
    assert result["device_key"] == device_key
    assert result["present_in_coordinator"] is True
    assert result["selected"] is True
    assert result["status"] == DeviceStatus.ONLINE.value
    assert result["capability_ids"] == [
        "detection.motion.enabled",
        "detection.person.enabled",
    ]
    assert result["device_capability_ids"] == ["power.battery.level"]
    assert result["entities"]["switches"] == {"motion_detect": True}
    assert result["entities"]["alarm_control_panel"] is None

    panel = {
        PARAM_REF: "15200",
        PARAM_STATE: "away",
        PARAM_SUPPORTED: ["home", "away", "disarm"],
        PARAM_VALUE_TYPE: "int",
    }
    device.alarm_control_panel = panel
    result = await async_get_device_diagnostics(hass, entry, device_entry)
    assert result["entities"]["alarm_control_panel"] == panel
    assert "app_secret" not in result


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_diagnostics_redacts_device_passwords(hass) -> None:
    """Diagnostics must not expose stored device password values."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={**USER_INPUT, PARAM_WEBHOOK_ID: "abcd1234efgh5678"},
        options={
            PARAM_ATTACH_DECRYPTED_THUMBNAIL: True,
            PARAM_DEFAULT_DEVICE_PASSWORD: "default-secret-pw",
            PARAM_DEVICE_PASSWORDS: {"SN1": "per-device-secret-pw"},
        },
    )
    entry.add_to_hass(hass)
    coordinator = MagicMock()
    coordinator.last_update_success = True
    entry.runtime_data = ImouRuntimeData(coordinator=coordinator)

    result = await async_get_config_entry_diagnostics(hass, entry)
    dump = str(result)

    assert "default-secret-pw" not in dump
    assert "per-device-secret-pw" not in dump
    assert "default_device_password" not in result
    assert PARAM_DEVICE_PASSWORDS not in result
    assert result["attach_decrypted_thumbnail"] is True
    assert result["device_password_serials"] == ["SN1"]
    assert "native_libs_present" in result
    assert "native_platform" in result
    assert "native_platform_supported" in result


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_diagnostics_push_triage_and_safe_without_coordinator(hass) -> None:
    """Triage fields work; broken coordinator accessors must not raise."""

    class _BoomCoordinator:
        last_update_success = True

        @property
        def devices_by_key(self):
            raise RuntimeError("boom")

    entry = MockConfigEntry(
        domain=DOMAIN,
        data={**USER_INPUT, PARAM_WEBHOOK_ID: "abcd1234efgh5678"},
        options={
            "enable_event_push": True,
            PARAM_EVENT_PUSH_TYPES: ["capability_event", "device_status"],
            "enable_polling": False,
            "update_interval": 120,
            "local_record_duration": 45,
        },
    )
    entry.add_to_hass(hass)
    runtime = ImouRuntimeData(coordinator=_BoomCoordinator())  # type: ignore[arg-type]
    runtime.set_push_subscribed_types(["capability_event"])
    runtime.record_unhandled_push("unselected_device", "human")
    entry.runtime_data = runtime

    result = await async_get_config_entry_diagnostics(hass, entry)

    assert result["event_push"]["configured"] == [
        "capability_event",
        "device_status",
    ]
    assert result["event_push"]["subscribed"] == ["capability_event"]
    assert result["event_push"]["arrived_unhandled"] == {"unselected_device": 1}
    assert result["event_push"]["arrived_unhandled_last_reason"] == "unselected_device"
    assert result["event_push"]["arrived_unhandled_last_msg_type"] == "human"
    assert result["effective"]["enable_polling"] is False
    assert result["effective"]["update_interval_seconds"] is None
    assert result["effective"]["local_record_duration_seconds"] == 45
    assert result["coordinator_device_count"] == 0


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_diagnostics_keeps_subscribed_types_across_reload(hass) -> None:
    """Cloud-confirmed subscribed types survive entry reload into a fresh runtime."""
    from custom_components.imou_life.event_push import (
        async_setup_event_push,
        remember_push_subscribed_types,
    )

    entry = MockConfigEntry(
        domain=DOMAIN,
        data={**USER_INPUT, PARAM_WEBHOOK_ID: "abcd1234efgh5678"},
        options={
            "enable_event_push": True,
            PARAM_EVENT_PUSH_TYPES: ["capability_event", "device_status"],
            "webhook_url": "https://example.com/hook",
        },
    )
    entry.add_to_hass(hass)
    old_runtime = ImouRuntimeData(coordinator=MagicMock())
    entry.runtime_data = old_runtime
    remember_push_subscribed_types(
        hass, entry, ["capability_event", "device_status"], old_runtime
    )

    reloaded_runtime = ImouRuntimeData(coordinator=MagicMock())
    entry.runtime_data = reloaded_runtime
    await async_setup_event_push(hass, entry, MagicMock(), reloaded_runtime)

    result = await async_get_config_entry_diagnostics(hass, entry)
    assert result["event_push"]["subscribed"] == ["capability_event", "device_status"]
