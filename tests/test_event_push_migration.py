"""Legacy 1.x alarm push type migration."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from custom_components.imou_life.const import (
    BASE_PUSH_ALWAYS,
    DOMAIN,
    EVENT_PUSH_TYPE_CAPABILITY_EVENT,
    EVENT_PUSH_TYPE_DEVICE_STATUS,
    PARAM_ENABLE_EVENT_PUSH,
    PARAM_EVENT_PUSH_TYPES,
    PARAM_WEBHOOK_ID,
    migrate_legacy_event_push_types,
)
from custom_components.imou_life.event_push import async_setup_event_push
from custom_components.imou_life.helpers import (
    configured_event_push_types,
    stored_event_push_types_needs_migration,
)
from custom_components.imou_life.runtime_data import ImouRuntimeData
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from . import USER_INPUT


def test_migrate_legacy_alarm_only_to_capability_event() -> None:
    """A 1.x install that only subscribed to alarm still receives alarms."""
    assert migrate_legacy_event_push_types(["alarm"]) == [
        EVENT_PUSH_TYPE_CAPABILITY_EVENT
    ]


def test_migrate_legacy_alarm_keeps_device_status() -> None:
    """Other valid types stay selected after mapping alarm."""
    assert migrate_legacy_event_push_types(["alarm", "device_status"]) == [
        EVENT_PUSH_TYPE_CAPABILITY_EVENT,
        EVENT_PUSH_TYPE_DEVICE_STATUS,
    ]


def test_migrate_skips_when_already_migrated() -> None:
    """Sanitized options without legacy keys are unchanged."""
    types = [EVENT_PUSH_TYPE_CAPABILITY_EVENT, EVENT_PUSH_TYPE_DEVICE_STATUS]
    assert migrate_legacy_event_push_types(types) == types


@pytest.mark.usefixtures("enable_custom_integrations")
def test_configured_types_use_migration(hass: HomeAssistant) -> None:
    """Runtime helpers treat legacy alarm like capability events."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=USER_INPUT,
        options={
            "enable_event_push": True,
            PARAM_EVENT_PUSH_TYPES: ["alarm", "device_status"],
        },
    )
    entry.add_to_hass(hass)
    assert configured_event_push_types(entry) == [
        EVENT_PUSH_TYPE_CAPABILITY_EVENT,
        EVENT_PUSH_TYPE_DEVICE_STATUS,
    ]
    assert stored_event_push_types_needs_migration(entry) == [
        EVENT_PUSH_TYPE_CAPABILITY_EVENT,
        EVENT_PUSH_TYPE_DEVICE_STATUS,
    ]


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_setup_syncs_cloud_capability_event_on_legacy_alarm_upgrade(
    hass: HomeAssistant,
) -> None:
    """1.x -> 2.0 upgrade adds capabilityEvent on the cloud once."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={**USER_INPUT, PARAM_WEBHOOK_ID: "wh-migrate"},
        options={
            PARAM_ENABLE_EVENT_PUSH: True,
            PARAM_EVENT_PUSH_TYPES: ["alarm", "device_status", "iot"],
        },
        version=2,
    )
    entry.add_to_hass(hass)
    client = MagicMock()
    client.async_get_message_callback = AsyncMock(
        return_value={
            "callbackFlag": "alarm,deviceStatus,iot",
            "callbackUrl": "https://cloud.example.test/api/webhook/wh-migrate",
        }
    )
    client.async_set_message_callback = AsyncMock()
    runtime = ImouRuntimeData(coordinator=MagicMock())

    with patch(
        "custom_components.imou_life.event_push.async_register_imou_webhook",
        return_value="https://local.example.test/api/webhook/wh-migrate",
    ):
        await async_setup_event_push(hass, entry, client, runtime)

    client.async_get_message_callback.assert_awaited_once()
    client.async_set_message_callback.assert_awaited_once_with(
        status="on",
        callback_url="https://cloud.example.test/api/webhook/wh-migrate",
        callback_flag=["alarm", "capabilityEvent", "deviceStatus", "iot"],
        base_push=BASE_PUSH_ALWAYS,
    )
    assert entry.options[PARAM_EVENT_PUSH_TYPES] == [
        EVENT_PUSH_TYPE_CAPABILITY_EVENT,
        EVENT_PUSH_TYPE_DEVICE_STATUS,
    ]
    assert runtime.push_subscribed_types == [
        EVENT_PUSH_TYPE_CAPABILITY_EVENT,
        EVENT_PUSH_TYPE_DEVICE_STATUS,
    ]


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_setup_keeps_legacy_option_for_retry_when_cloud_sync_fails(
    hass: HomeAssistant,
) -> None:
    """Transient cloud sync failure leaves legacy options intact for retry."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={**USER_INPUT, PARAM_WEBHOOK_ID: "wh-retry"},
        options={
            PARAM_ENABLE_EVENT_PUSH: True,
            PARAM_EVENT_PUSH_TYPES: ["alarm"],
        },
        version=2,
    )
    entry.add_to_hass(hass)
    client = MagicMock()
    client.async_get_message_callback = AsyncMock(side_effect=RuntimeError("offline"))
    client.async_set_message_callback = AsyncMock()
    runtime = ImouRuntimeData(coordinator=MagicMock())

    with patch(
        "custom_components.imou_life.event_push.async_register_imou_webhook",
        return_value="https://local.example.test/api/webhook/wh-retry",
    ):
        await async_setup_event_push(hass, entry, client, runtime)

    client.async_set_message_callback.assert_not_awaited()
    assert entry.options[PARAM_EVENT_PUSH_TYPES] == ["alarm"]


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_setup_skips_cloud_write_when_capability_event_already_subscribed(
    hass: HomeAssistant,
) -> None:
    """Skip cloud write when capabilityEvent and alarm are already subscribed."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={**USER_INPUT, PARAM_WEBHOOK_ID: "wh-already"},
        options={
            PARAM_ENABLE_EVENT_PUSH: True,
            PARAM_EVENT_PUSH_TYPES: ["alarm", "device_status"],
        },
        version=2,
    )
    entry.add_to_hass(hass)
    client = MagicMock()
    client.async_get_message_callback = AsyncMock(
        return_value={"callbackFlag": "alarm,capabilityEvent,deviceStatus"}
    )
    client.async_set_message_callback = AsyncMock()
    runtime = ImouRuntimeData(coordinator=MagicMock())

    with patch(
        "custom_components.imou_life.event_push.async_register_imou_webhook",
        return_value="https://local.example.test/api/webhook/wh-already",
    ):
        await async_setup_event_push(hass, entry, client, runtime)

    client.async_get_message_callback.assert_awaited_once()
    client.async_set_message_callback.assert_not_awaited()
    assert entry.options[PARAM_EVENT_PUSH_TYPES] == [
        EVENT_PUSH_TYPE_CAPABILITY_EVENT,
        EVENT_PUSH_TYPE_DEVICE_STATUS,
    ]


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_setup_adds_companion_alarm_flag_for_2_0_4_install(
    hass: HomeAssistant,
) -> None:
    """A 2.0.x install with only capabilityEvent on cloud adds alarm once."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={**USER_INPUT, PARAM_WEBHOOK_ID: "wh-204"},
        options={
            PARAM_ENABLE_EVENT_PUSH: True,
            PARAM_EVENT_PUSH_TYPES: [
                EVENT_PUSH_TYPE_CAPABILITY_EVENT,
                EVENT_PUSH_TYPE_DEVICE_STATUS,
            ],
            "capability_event_cloud_synced": True,
        },
        version=2,
    )
    entry.add_to_hass(hass)
    client = MagicMock()
    client.async_get_message_callback = AsyncMock(
        return_value={
            "callbackFlag": "capabilityEvent,deviceStatus",
            "callbackUrl": "https://cloud.example.test/api/webhook/wh-204",
        }
    )
    client.async_set_message_callback = AsyncMock()
    runtime = ImouRuntimeData(coordinator=MagicMock())

    with patch(
        "custom_components.imou_life.event_push.async_register_imou_webhook",
        return_value="https://local.example.test/api/webhook/wh-204",
    ):
        await async_setup_event_push(hass, entry, client, runtime)
        await async_setup_event_push(hass, entry, client, runtime)

    client.async_get_message_callback.assert_awaited_once()
    client.async_set_message_callback.assert_awaited_once_with(
        status="on",
        callback_url="https://cloud.example.test/api/webhook/wh-204",
        callback_flag=["alarm", "capabilityEvent", "deviceStatus"],
        base_push=BASE_PUSH_ALWAYS,
    )
    assert entry.options["compat_alarm_flag_added"] is True
    assert entry.options["compat_alarm_cloud_synced"] is True


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_setup_syncs_cloud_capability_event_after_2_0_3_upgrade(
    hass: HomeAssistant,
) -> None:
    """Upgrading from 2.0.0-2.0.3 still enables cloud capabilityEvent once."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={**USER_INPUT, PARAM_WEBHOOK_ID: "wh-203"},
        options={
            PARAM_ENABLE_EVENT_PUSH: True,
            PARAM_EVENT_PUSH_TYPES: [
                EVENT_PUSH_TYPE_CAPABILITY_EVENT,
                EVENT_PUSH_TYPE_DEVICE_STATUS,
            ],
        },
        version=2,
    )
    entry.add_to_hass(hass)
    client = MagicMock()
    client.async_get_message_callback = AsyncMock(
        return_value={
            "callbackFlag": "alarm,deviceStatus,iot",
            "callbackUrl": "https://cloud.example.test/api/webhook/wh-203",
        }
    )
    client.async_set_message_callback = AsyncMock()
    runtime = ImouRuntimeData(coordinator=MagicMock())

    with patch(
        "custom_components.imou_life.event_push.async_register_imou_webhook",
        return_value="https://local.example.test/api/webhook/wh-203",
    ):
        await async_setup_event_push(hass, entry, client, runtime)
        await async_setup_event_push(hass, entry, client, runtime)

    client.async_get_message_callback.assert_awaited_once()
    client.async_set_message_callback.assert_awaited_once_with(
        status="on",
        callback_url="https://cloud.example.test/api/webhook/wh-203",
        callback_flag=["alarm", "capabilityEvent", "deviceStatus", "iot"],
        base_push=BASE_PUSH_ALWAYS,
    )
    assert entry.options["capability_event_cloud_synced"] is True
