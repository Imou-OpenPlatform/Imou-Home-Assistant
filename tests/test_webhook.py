"""Tests for Imou Life webhook handling."""

from __future__ import annotations

import asyncio
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from custom_components.imou_life.const import (
    DOMAIN,
    EVENT_IMOU_ALARM,
    EVENT_IMOU_EVENT,
    PARAM_ATTACH_DECRYPTED_THUMBNAIL,
    PARAM_NOTIFY_ON_ALARM,
)
from custom_components.imou_life.devices import registry_row_for_key
from custom_components.imou_life.runtime_data import ImouRuntimeData
from custom_components.imou_life.webhook import (
    _accepted_push,
    _async_build_notification_message,
    _format_notification_time,
    _redacted_push_for_log,
    async_handle_imou_webhook,
)
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import Event, HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import label_registry as lr
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_get_persistent_notifications,
    async_mock_service,
)

from .conftest import collect_into, register_imou_ha_device, setup_imou_runtime


def test_redacted_push_log_keeps_raw_body_without_token() -> None:
    """Debug logs must show the original push body, minus the push token."""
    event_data = {
        "msg_type": "iotEvent",
        "token": "secret-token",
        "raw": {
            "msgType": "iotEvent",
            "token": "secret-token",
            "did": "SN1",
            "content": {"event": "33000", "monitor": {"channel": 0}},
        },
    }

    safe = _redacted_push_for_log(event_data)

    assert safe["token"] == "***"
    assert safe["raw"]["msgType"] == "iotEvent"
    assert safe["raw"]["did"] == "SN1"
    assert safe["raw"]["content"]["event"] == "33000"
    assert safe["raw"]["token"] == "***"
    assert event_data["raw"]["token"] == "secret-token"


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_logs_raw_body_then_parsed_push(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    """Webhook debug logs show the raw body first, then the parsed push."""
    caplog.set_level("DEBUG", logger="custom_components.imou_life.webhook")
    setup_imou_runtime(hass, push_enabled=True, selected_devices=["SN1"])
    payload = {
        "msgType": "detection.motion.detected",
        "deviceId": "SN1",
        "channelId": "0",
        "token": "secret-token",
    }

    response = await async_handle_imou_webhook(hass, "webhook-id", MockRequest(payload))
    await hass.async_block_till_done(wait_background_tasks=True)

    assert response.status == 200
    messages = [record.message for record in caplog.records]
    raw_index = next(
        i
        for i, message in enumerate(messages)
        if message.startswith("Received Imou webhook body:")
    )
    parsed_index = next(
        i
        for i, message in enumerate(messages)
        if message.startswith("Parsed Imou push:")
    )
    assert raw_index < parsed_index
    assert "secret-token" not in caplog.text
    assert "detection.motion.detected" in caplog.text
    assert "SN1" in caplog.text


class MockRequest:
    """Minimal aiohttp request mock for webhook tests."""

    def __init__(self, payload: Any, *, raises: Exception | None = None) -> None:
        """Initialize the request mock."""
        self._payload = payload
        self._raises = raises

    async def json(self) -> Any:
        """Return the configured JSON payload."""
        if self._raises is not None:
            raise self._raises
        return self._payload


@pytest.fixture(autouse=True)
def webhook_language(hass: HomeAssistant) -> None:
    """Use English translations for webhook notification tests."""
    hass.config.language = "en"


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_respects_matching_config_entry_only(
    hass: HomeAssistant,
) -> None:
    """Push handling uses the config entry that owns the webhook_id."""
    events: list[Event] = []
    hass.bus.async_listen(EVENT_IMOU_EVENT, collect_into(events))

    setup_imou_runtime(
        hass,
        webhook_id="wh-a",
        app_id="app_a",
        selected_devices=["dev-a"],
    )
    setup_imou_runtime(
        hass,
        webhook_id="wh-b",
        app_id="app_b",
        selected_devices=["dev-b"],
    )
    entry_a = next(
        e
        for e in hass.config_entries.async_entries(DOMAIN)
        if e.data["app_id"] == "app_a"
    )
    entry_b = next(
        e
        for e in hass.config_entries.async_entries(DOMAIN)
        if e.data["app_id"] == "app_b"
    )
    register_imou_ha_device(hass, entry_a, "dev-a")
    register_imou_ha_device(hass, entry_b, "dev-b")

    response = await async_handle_imou_webhook(
        hass,
        "wh-a",
        MockRequest({"msgType": "detection.motion.detected", "deviceId": "dev-b"}),
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    assert response.status == 200
    assert events == []

    response = await async_handle_imou_webhook(
        hass,
        "wh-a",
        MockRequest({"msgType": "detection.motion.detected", "deviceId": "dev-a"}),
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    assert response.status == 200
    assert len(events) == 1


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_unknown_webhook_id_returns_ok(hass: HomeAssistant) -> None:
    """Unknown webhook_id is acknowledged without firing events."""
    events: list[Event] = []
    hass.bus.async_listen(EVENT_IMOU_EVENT, collect_into(events))
    setup_imou_runtime(hass, webhook_id="known-id")

    response = await async_handle_imou_webhook(
        hass,
        "unknown-id",
        MockRequest({"msgType": "detection.motion.detected", "deviceId": "device_1"}),
    )
    await hass.async_block_till_done(wait_background_tasks=True)

    assert response.status == 200
    assert events == []


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_ignores_invalid_json(hass: HomeAssistant) -> None:
    """Invalid JSON is acknowledged so Imou keeps pushing later events."""
    events: list[Event] = []
    hass.bus.async_listen(EVENT_IMOU_EVENT, collect_into(events))

    response = await async_handle_imou_webhook(
        hass, "webhook-id", MockRequest(None, raises=ValueError("bad json"))
    )
    await hass.async_block_till_done(wait_background_tasks=True)

    assert response.status == 200
    assert events == []


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_respects_entry_options_over_runtime_push_flag(
    hass: HomeAssistant,
) -> None:
    """Options are authoritative while reload is still catching runtime up."""
    events: list[Event] = []
    hass.bus.async_listen(EVENT_IMOU_EVENT, collect_into(events))
    runtime = setup_imou_runtime(
        hass,
        push_enabled=False,
        selected_devices=["device_1"],
        options={"enable_event_push": True},
    )
    assert runtime.push_enabled is False

    response = await async_handle_imou_webhook(
        hass,
        "webhook-id",
        MockRequest({"msgType": "online", "deviceId": "device_1"}),
    )
    await hass.async_block_till_done(wait_background_tasks=True)

    assert response.status == 200
    assert len(events) == 1


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_lifecycle_push_is_dropped(
    hass: HomeAssistant,
) -> None:
    """Non-v2 pushes like storageEmpty are dropped even when push is on."""
    events: list[Event] = []
    hass.bus.async_listen(EVENT_IMOU_EVENT, collect_into(events))
    setup_imou_runtime(
        hass,
        push_enabled=True,
        selected_devices=["device_1"],
        options={"enable_event_push": True, "event_push_types": ["device_status"]},
    )

    response = await async_handle_imou_webhook(
        hass,
        "webhook-id",
        MockRequest({"msgType": "storageEmpty", "deviceId": "device_1"}),
    )
    await hass.async_block_till_done(wait_background_tasks=True)

    assert response.status == 200
    assert events == []


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_legacy_entry_without_type_field_rejects_alarm(
    hass: HomeAssistant,
) -> None:
    """Legacy options without event_push_types reject legacy alarms."""
    events: list[Event] = []
    hass.bus.async_listen(EVENT_IMOU_EVENT, collect_into(events))
    setup_imou_runtime(
        hass,
        selected_devices=["device_1"],
        options={"enable_event_push": True},
    )

    response = await async_handle_imou_webhook(
        hass,
        "webhook-id",
        MockRequest({"msgType": "alarmLocal", "deviceId": "device_1"}),
    )
    await hass.async_block_till_done(wait_background_tasks=True)

    assert response.status == 200
    assert len(events) == 0


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_explicit_empty_type_list_rejects_alarm(
    hass: HomeAssistant,
) -> None:
    """An explicitly empty event_push_types list rejects alarms."""
    from custom_components.imou_life.const import PARAM_EVENT_PUSH_TYPES

    events: list[Event] = []
    hass.bus.async_listen(EVENT_IMOU_EVENT, collect_into(events))
    setup_imou_runtime(
        hass,
        selected_devices=["device_1"],
        options={PARAM_EVENT_PUSH_TYPES: []},
    )

    response = await async_handle_imou_webhook(
        hass,
        "webhook-id",
        MockRequest({"msgType": "alarmLocal", "deviceId": "device_1"}),
    )
    await hass.async_block_till_done(wait_background_tasks=True)

    assert response.status == 200
    assert events == []


@pytest.mark.parametrize(
    ("msg_type", "selected_type"),
    [
        ("iotProperty", None),
        ("device.property.report", "capability_event"),
        ("detection.motion.detected", "capability_event"),
        ("alarmLocal", None),
        ("online", "device_status"),
        ("storageEmpty", None),
    ],
)
@pytest.mark.parametrize(
    "configured_types",
    [
        [],
        ["capability_event"],
        ["device_status"],
        ["capability_event", "device_status"],
    ],
)
def test_subscription_category_options_matrix(
    msg_type: str,
    selected_type: str | None,
    configured_types: list[str],
) -> None:
    """Only capability_event and device_status are accepted."""
    from custom_components.imou_life.const import (
        PARAM_ENABLE_EVENT_PUSH,
        PARAM_EVENT_PUSH_TYPES,
    )

    entry = MockConfigEntry(
        domain=DOMAIN,
        data={},
        options={
            PARAM_ENABLE_EVENT_PUSH: True,
            PARAM_EVENT_PUSH_TYPES: configured_types,
        },
    )

    expected = bool(selected_type and selected_type in configured_types)
    assert _accepted_push(entry, msg_type) is expected


@pytest.mark.usefixtures("enable_custom_integrations")
@pytest.mark.parametrize(
    ("payload", "selected_type", "dispatched_type", "is_alarm"),
    [
        (
            {"msgType": "device.property.report", "properties": {}},
            "capability_event",
            "device.property.report",
            False,
        ),
        (
            {"msgType": "detection.motion.detected", "channelId": "0"},
            "capability_event",
            "detection.motion.detected",
            True,
        ),
        (
            {"msgType": "control.lock.unlockEvent"},
            "capability_event",
            "control.lock.unlockEvent",
            True,
        ),
        (
            {"msgType": "detection.door.opened"},
            "capability_event",
            "detection.door.opened",
            True,
        ),
        ({"msgType": "online"}, "device_status", "online", False),
    ],
)
@pytest.mark.parametrize(
    "configured_types",
    [
        [],
        ["capability_event"],
        ["device_status"],
        ["capability_event", "device_status"],
    ],
)
async def test_webhook_category_options_dispatch_matrix(
    hass: HomeAssistant,
    payload: dict[str, Any],
    selected_type: str | None,
    dispatched_type: str,
    is_alarm: bool,
    configured_types: list[str],
) -> None:
    """The full webhook path applies categories before event and media dispatch."""
    from custom_components.imou_life.const import (
        PARAM_ENABLE_EVENT_PUSH,
        PARAM_EVENT_PUSH_TYPES,
        imou_life_device_key,
    )
    from pyimouapi2.capability.catalog import CapabilitySet

    generic_events: list[Event] = []
    alarm_events: list[Event] = []
    hass.bus.async_listen(EVENT_IMOU_EVENT, collect_into(generic_events))
    hass.bus.async_listen(EVENT_IMOU_ALARM, collect_into(alarm_events))
    runtime = setup_imou_runtime(
        hass,
        selected_devices=["SN1"],
        notify_services=["notify.test"],
        options={
            PARAM_ENABLE_EVENT_PUSH: True,
            PARAM_EVENT_PUSH_TYPES: configured_types,
        },
    )
    if payload["msgType"] == "detection.motion.detected":
        device = MagicMock()
        device.device_id = "SN1"
        device.channel_id = "0"
        device.product_id = None
        device.device_name = "Cam"
        device.capability_set = CapabilitySet(
            properties={},
            services=frozenset(),
            events=frozenset({"detection.motion.detected"}),
        )
        device.capability_ids = frozenset({"detection.motion.detected"})
        runtime.coordinator.devices_by_key = {imou_life_device_key(device): device}
        runtime.coordinator.devices = [device]

    accepted = selected_type is None or selected_type in configured_types
    body = {"deviceId": "SN1", **payload}
    with (
        patch(
            "custom_components.imou_life.webhook.async_maybe_decrypt_thumbnail",
            new_callable=AsyncMock,
            return_value=None,
        ) as mock_thumbnail,
        patch(
            "custom_components.imou_life.webhook._async_send_notifications",
            new_callable=AsyncMock,
        ) as mock_notify,
        patch(
            "custom_components.imou_life.webhook.async_maybe_record_from_alarm",
            new_callable=AsyncMock,
        ) as mock_record,
    ):
        response = await async_handle_imou_webhook(
            hass, "webhook-id", MockRequest(body)
        )
        await hass.async_block_till_done(wait_background_tasks=True)

    assert response.status == 200
    assert [event.data["msg_type"] for event in generic_events] == (
        [dispatched_type] if accepted else []
    )
    expect_alarm_dispatch = accepted and is_alarm
    assert [event.data["msg_type"] for event in alarm_events] == (
        [dispatched_type] if expect_alarm_dispatch else []
    )
    assert mock_thumbnail.await_count == int(expect_alarm_dispatch)
    assert mock_notify.await_count == int(expect_alarm_dispatch)
    assert mock_record.await_count == int(expect_alarm_dispatch)


@pytest.mark.usefixtures("enable_custom_integrations")
@pytest.mark.parametrize("blocked_by", ["global", "account", "selected", "excluded"])
async def test_webhook_admission_filters_before_dispatch(
    hass: HomeAssistant, blocked_by: str
) -> None:
    """Global, account, and device filters reject before events or media."""
    from custom_components.imou_life.const import (
        PARAM_ENABLE_EVENT_PUSH,
        PARAM_EVENT_PUSH_TYPES,
        PARAM_EXCLUDED_DEVICES,
    )

    enabled = blocked_by != "global"
    selected_devices = ["SN1"] if blocked_by != "selected" else ["OTHER"]
    options: dict[str, Any] = {
        PARAM_ENABLE_EVENT_PUSH: enabled,
        PARAM_EVENT_PUSH_TYPES: ["capability_event"],
    }
    if blocked_by == "excluded":
        options[PARAM_EXCLUDED_DEVICES] = ["SN1"]
    setup_imou_runtime(
        hass,
        webhook_id="owned-webhook",
        push_enabled=enabled,
        selected_devices=selected_devices,
        options=options,
    )
    generic_events: list[Event] = []
    alarm_events: list[Event] = []
    hass.bus.async_listen(EVENT_IMOU_EVENT, collect_into(generic_events))
    hass.bus.async_listen(EVENT_IMOU_ALARM, collect_into(alarm_events))

    with (
        patch(
            "custom_components.imou_life.webhook.async_maybe_decrypt_thumbnail",
            new_callable=AsyncMock,
            return_value=None,
        ) as mock_thumbnail,
        patch(
            "custom_components.imou_life.webhook.async_maybe_record_from_alarm",
            new_callable=AsyncMock,
        ) as mock_record,
    ):
        response = await async_handle_imou_webhook(
            hass,
            "other-webhook" if blocked_by == "account" else "owned-webhook",
            MockRequest({"msgType": "detection.motion.detected", "deviceId": "SN1"}),
        )
        await hass.async_block_till_done(wait_background_tasks=True)

    assert response.status == 200
    assert generic_events == []
    assert alarm_events == []
    mock_thumbnail.assert_not_awaited()
    mock_record.assert_not_awaited()


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_respects_entry_options_over_runtime_selected_devices(
    hass: HomeAssistant,
) -> None:
    """A just-saved device selection must apply before reload finishes."""
    events: list[Event] = []
    hass.bus.async_listen(EVENT_IMOU_EVENT, collect_into(events))
    runtime = setup_imou_runtime(
        hass,
        push_enabled=True,
        selected_devices=["device_1", "device_2"],
        options={"selected_devices": ["device_2"]},
    )
    assert runtime.selected_devices == ["device_1", "device_2"]

    response = await async_handle_imou_webhook(
        hass,
        "webhook-id",
        MockRequest({"msgType": "detection.motion.detected", "deviceId": "device_1"}),
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    assert response.status == 200
    assert events == []

    response = await async_handle_imou_webhook(
        hass,
        "webhook-id",
        MockRequest({"msgType": "detection.motion.detected", "deviceId": "device_2"}),
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    assert response.status == 200
    assert len(events) == 1


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_ignores_push_without_ha_device(hass: HomeAssistant) -> None:
    """Pushes with no matching device registry row are ACKed but not dispatched."""
    events: list[Event] = []
    alarm_events: list[Event] = []
    hass.bus.async_listen(EVENT_IMOU_EVENT, collect_into(events))
    hass.bus.async_listen(EVENT_IMOU_ALARM, collect_into(alarm_events))
    notify_calls = async_mock_service(hass, "notify", "persistent_notification")
    setup_imou_runtime(
        hass,
        push_enabled=True,
        selected_devices=["ghost"],
        notify_services=["notify.persistent_notification"],
        register_ha_devices=False,
    )

    response = await async_handle_imou_webhook(
        hass,
        "webhook-id",
        MockRequest({"msgType": "detection.motion.detected", "deviceId": "ghost"}),
    )
    await hass.async_block_till_done(wait_background_tasks=True)

    assert response.status == 200
    assert events == []
    assert alarm_events == []
    assert notify_calls == []


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_filters_unselected_device(hass: HomeAssistant) -> None:
    """Events from unselected devices are ignored."""
    events: list[Event] = []
    hass.bus.async_listen(EVENT_IMOU_EVENT, collect_into(events))
    setup_imou_runtime(
        hass,
        push_enabled=True,
        selected_devices=["selected_device"],
    )

    response = await async_handle_imou_webhook(
        hass,
        "webhook-id",
        MockRequest(
            {"msgType": "detection.motion.detected", "deviceId": "other_device"}
        ),
    )
    await hass.async_block_till_done(wait_background_tasks=True)

    assert response.status == 200
    assert events == []


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_empty_selection_rejects_all(hass: HomeAssistant) -> None:
    """Explicit empty selected_devices must not fall back to accepting all."""
    events: list[Event] = []
    hass.bus.async_listen(EVENT_IMOU_EVENT, collect_into(events))
    setup_imou_runtime(hass, push_enabled=True, selected_devices=[])

    response = await async_handle_imou_webhook(
        hass,
        "webhook-id",
        MockRequest({"msgType": "detection.motion.detected", "deviceId": "device_1"}),
    )
    await hass.async_block_till_done(wait_background_tasks=True)

    assert response.status == 200
    assert events == []


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_property_report_updates_target_id_entity(
    hass: HomeAssistant,
) -> None:
    """device.property.report updates the matching target id entity."""
    from pyimouapi2.capability.catalog import CapabilitySet
    from pyimouapi2.const import PARAM_STATE, PARAM_V2_TARGET_ID
    from pyimouapi2.ha_device import ImouHaDevice, ImouHaDeviceManager

    events: list[Event] = []
    hass.bus.async_listen(EVENT_IMOU_EVENT, collect_into(events))
    runtime = setup_imou_runtime(
        hass,
        push_enabled=True,
        selected_devices=["dev1"],
        options={"event_push_types": ["capability_event"]},
    )
    device = ImouHaDevice("dev1", "Plug", "Imou", "Plug", "1.0")
    device.set_product_id("pid1")
    device.set_channel_id("0")
    device.set_capability_set(
        CapabilitySet(
            properties={
                "control.outlet.enabled": MagicMock(readable=True, writable=True)
            },
            services=frozenset(),
            events=frozenset(),
        )
    )
    device.switches["relay"] = {
        PARAM_V2_TARGET_ID: "control.outlet.enabled",
        PARAM_STATE: False,
    }
    runtime.coordinator.devices = [device]
    runtime.coordinator.devices_by_key = {f"{device.device_id}_0": device}
    runtime.coordinator.device_manager = ImouHaDeviceManager(MagicMock())

    response = await async_handle_imou_webhook(
        hass,
        "webhook-id",
        MockRequest(
            {
                "msgType": "device.property.report",
                "pid": "pid1",
                "did": "dev1",
                "cid": 0,
                "properties": {"control.outlet.enabled": 1},
            }
        ),
    )
    await hass.async_block_till_done(wait_background_tasks=True)

    assert response.status == 200
    assert device.switches["relay"][PARAM_STATE] is True
    assert len(events) == 1
    assert events[0].data["msg_type"] == "device.property.report"


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_online_updates_device_status(hass: HomeAssistant) -> None:
    """online push updates the status sensor and fires generic event only."""
    from pyimouapi2.const import PARAM_STATE, PARAM_STATUS
    from pyimouapi2.ha_device import DeviceStatus, ImouHaDevice, ImouHaDeviceManager

    generic_events: list[Event] = []
    alarm_events: list[Event] = []
    hass.bus.async_listen(EVENT_IMOU_EVENT, collect_into(generic_events))
    hass.bus.async_listen(EVENT_IMOU_ALARM, collect_into(alarm_events))

    runtime = setup_imou_runtime(
        hass,
        push_enabled=True,
        selected_devices=["dev1"],
        options={"event_push_types": ["device_status"]},
    )
    device = ImouHaDevice("dev1", "Camera", "Imou", "IPC", "1.0")
    device.sensors[PARAM_STATUS] = {PARAM_STATE: DeviceStatus.OFFLINE.value}
    runtime.coordinator.devices = [device]
    runtime.coordinator.devices_by_key = {f"{device.device_id}_0": device}
    runtime.coordinator.device_manager = ImouHaDeviceManager(MagicMock())

    response = await async_handle_imou_webhook(
        hass,
        "webhook-id",
        MockRequest(
            {
                "msgType": "online",
                "did": "dev1",
            }
        ),
    )
    await hass.async_block_till_done(wait_background_tasks=True)

    assert response.status == 200
    assert device.sensors[PARAM_STATUS][PARAM_STATE] == DeviceStatus.ONLINE.value
    assert len(generic_events) == 1
    assert generic_events[0].data["msg_type"] == "online"
    assert alarm_events == []


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_drops_v1_iot_property_and_legacy_alarms(
    hass: HomeAssistant,
) -> None:
    """v1 pushes are dropped: no bus events, no entity writes, no alarms."""
    from pyimouapi2.const import PARAM_REF, PARAM_STATE
    from pyimouapi2.ha_device import ImouHaDevice, ImouHaDeviceManager

    events: list[Event] = []
    alarms: list[Event] = []
    hass.bus.async_listen(EVENT_IMOU_EVENT, collect_into(events))
    hass.bus.async_listen(EVENT_IMOU_ALARM, collect_into(alarms))

    runtime = setup_imou_runtime(
        hass,
        push_enabled=True,
        selected_devices=["dev1"],
        options={"event_push_types": ["capability_event", "device_status"]},
    )
    device = ImouHaDevice("dev1", "Camera", "Imou", "IPC", "1.0")
    device.switches["motion"] = {PARAM_REF: "10001", PARAM_STATE: False}
    runtime.coordinator.devices = [device]
    runtime.coordinator.devices_by_key = {f"{device.device_id}_0": device}
    runtime.coordinator.device_manager = ImouHaDeviceManager(MagicMock())

    for payload in (
        {
            "msgType": "iotProperty",
            "did": "dev1",
            "content": {"properties": {"10001": 1}},
        },
        {
            "msgType": "videoMotion",
            "did": "dev1",
        },
    ):
        response = await async_handle_imou_webhook(
            hass, "webhook-id", MockRequest(payload)
        )
        assert response.status == 200

    await hass.async_block_till_done(wait_background_tasks=True)
    assert events == []
    assert alarms == []
    assert device.switches["motion"][PARAM_STATE] is False
    runtime.coordinator.async_update_listeners.assert_not_called()


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_capability_event_id_is_not_rewritten(
    hass: HomeAssistant,
) -> None:
    """A capability eventId stays as its dotted id on the event bus."""
    from pyimouapi2.capability.catalog import CapabilitySet
    from pyimouapi2.ha_device import ImouHaDevice, ImouHaDeviceManager

    events: list[Event] = []
    alarms: list[Event] = []
    hass.bus.async_listen(EVENT_IMOU_EVENT, collect_into(events))
    hass.bus.async_listen(EVENT_IMOU_ALARM, collect_into(alarms))

    runtime = setup_imou_runtime(
        hass,
        push_enabled=True,
        selected_devices=["dev1"],
        options={"event_push_types": ["capability_event"]},
    )
    device = ImouHaDevice("dev1", "Camera", "Imou", "IPC", "1.0")
    device.set_channel_id("0")
    device.set_capability_set(
        CapabilitySet(
            properties={},
            services=frozenset(),
            events=frozenset({"detection.motion.detected"}),
        )
    )
    runtime.coordinator.devices = [device]
    runtime.coordinator.devices_by_key = {f"{device.device_id}_0": device}
    runtime.coordinator.device_manager = ImouHaDeviceManager(MagicMock())

    response = await async_handle_imou_webhook(
        hass,
        "webhook-id",
        MockRequest(
            {
                "msgType": "detection.motion.detected",
                "did": "dev1",
                "cid": "0",
            }
        ),
    )
    await hass.async_block_till_done(wait_background_tasks=True)

    assert response.status == 200
    assert len(events) == 1
    assert events[0].data["msg_type"] == "detection.motion.detected"
    assert len(alarms) == 1
    assert alarms[0].data["msg_type"] == "detection.motion.detected"


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_capability_ids_allow_event_missing_from_detail(
    hass: HomeAssistant,
) -> None:
    """Page capability ids accept an event the capability list did not return."""
    from pyimouapi2.capability.catalog import CapabilitySet
    from pyimouapi2.ha_device import ImouHaDevice

    events: list[Event] = []
    hass.bus.async_listen(EVENT_IMOU_EVENT, collect_into(events))
    runtime = setup_imou_runtime(
        hass,
        push_enabled=True,
        selected_devices=["dev1"],
        options={"event_push_types": ["capability_event"]},
    )
    device = ImouHaDevice("dev1", "Camera", "Imou", "IPC", "1.0")
    device.set_channel_id("0")
    device.set_capability_ids({"detection.motion.detected"})
    device.set_capability_set(
        CapabilitySet(properties={}, services=frozenset(), events=frozenset())
    )
    runtime.coordinator.devices = [device]
    runtime.coordinator.devices_by_key = {f"{device.device_id}_0": device}

    response = await async_handle_imou_webhook(
        hass,
        "webhook-id",
        MockRequest(
            {
                "msgType": "detection.motion.detected",
                "did": "dev1",
                "cid": "0",
            }
        ),
    )
    await hass.async_block_till_done(wait_background_tasks=True)

    assert response.status == 200
    assert len(events) == 1
    assert events[0].data["msg_type"] == "detection.motion.detected"


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_capability_list_delivers_event_missing_from_page_ids(
    hass: HomeAssistant,
) -> None:
    """An event from device.capability.list is delivered even when page ids omit it."""
    from pyimouapi2.capability.catalog import CapabilitySet
    from pyimouapi2.ha_device import ImouHaDevice

    events: list[Event] = []
    hass.bus.async_listen(EVENT_IMOU_EVENT, collect_into(events))
    runtime = setup_imou_runtime(
        hass,
        push_enabled=True,
        selected_devices=["dev1"],
        options={"event_push_types": ["capability_event"]},
    )
    device = ImouHaDevice("dev1", "Camera", "Imou", "IPC", "1.0")
    device.set_channel_id("0")
    device.set_capability_ids(frozenset())
    device.set_capability_set(
        CapabilitySet(
            properties={},
            services=frozenset(),
            events=frozenset({"detection.motion.detected"}),
        )
    )
    runtime.coordinator.devices = [device]
    runtime.coordinator.devices_by_key = {f"{device.device_id}_0": device}

    response = await async_handle_imou_webhook(
        hass,
        "webhook-id",
        MockRequest(
            {
                "msgType": "detection.motion.detected",
                "did": "dev1",
                "cid": "0",
            }
        ),
    )
    await hass.async_block_till_done(wait_background_tasks=True)

    assert response.status == 200
    assert len(events) == 1
    assert events[0].data["msg_type"] == "detection.motion.detected"


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_notification_uses_translations(hass: HomeAssistant) -> None:
    """Alarm notifications use webhook translation strings."""
    title, message = await _async_build_notification_message(
        hass,
        {"msg_type": "alarmLocal", "device_name": "Front Door"},
    )

    assert title == "Imou Life · Local alarm"
    assert message == "Device: Front Door"


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_notification_shows_detected_and_picture(
    hass: HomeAssistant,
) -> None:
    """Detected categories and the picture sentence are separate lines."""
    _title, message = await _async_build_notification_message(
        hass,
        {
            "msg_type": "human",
            "device_name": "Front Door",
            "ai_tags": ["vehicle", "human", "package"],
            "ai_copywriting": "A person left a box",
        },
    )
    assert "**Seen** 🚶 Person · 🚗 Vehicle · 📦 Package" in message
    assert "**Picture** A person left a box" in message
    assert "AI:" not in message


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_iot_and_paas_motion_are_scene_change(
    hass: HomeAssistant,
) -> None:
    """IoT e_videoMotion and PaaS videoMotion share the same motion copy."""
    iot_title, _ = await _async_build_notification_message(
        hass, {"msg_type": "e_videoMotion", "device_name": "Cam"}
    )
    paas_title, _ = await _async_build_notification_message(
        hass, {"msg_type": "videoMotion", "device_name": "Cam"}
    )
    assert iot_title == paas_title == "Imou Life · Motion detected"


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_e_ab_alarm_sound_uses_localized_copy(
    hass: HomeAssistant,
) -> None:
    """IoT e_abAlarmSound maps to the same copy as PaaS abAlarmSound."""
    await hass.config.async_set_time_zone("UTC")
    title, message = await _async_build_notification_message(
        hass,
        {
            "msg_type": "e_abAlarmSound",
            "device_name": "Hall",
            "time": "2026-08-17T14:30:05",
        },
    )
    assert title == "Imou Life · Unusual sound detected"
    assert "Type:" not in message
    assert "Time: 2026-08-17 14:30:05" in message
    assert "Device: Hall" in message


@pytest.mark.parametrize(
    ("msg_type", "expected_fragment"),
    [
        ("e_multiVideoAiPerArea", "Person entered the area"),
        ("e_multiVideoAiPetAlarm", "Pet entered the area"),
        ("e_multiVideoAiVehAreaAlarm", "Vehicle entered the area"),
        ("e_multiVideoAreaDetect", "Intrusion detected"),
        ("e_multiOrdinaryEvent", "Ordinary recording event"),
        ("e_std_aorAlarm", "AOR recording event"),
        ("e_hxSmokeAlarm", "Smoke detected"),
        ("e_clearSmokeAlarm", "Smoke alarm cleared"),
        ("e_gasAlarm", "Gas leak detected"),
        ("e_clearGasAlarm", "Gas alarm cleared"),
        ("e_faultAlarm", "Device fault"),
        ("e_sensorAbnormal", "Tamper detected"),
        ("smoke_alarm", "Smoke detected"),
        ("fault_remind", "Fault warning"),
        ("smoke_alarm_restore", "Alarm restored"),
        ("sos_alarm", "Emergency call"),
        ("e_btnOnceAction", "Emergency button pressed"),
        ("watersensor_alarm", "Water leak detected"),
        ("high_temperature_alarm", "Temperature too high"),
        ("low_temperature_alarm", "Temperature too low"),
        ("high_humidity_alarm", "Humidity too high"),
        ("low_humidity_alarm", "Humidity too low"),
        ("pir_alarm", "PIR motion detected"),
        ("pir_cleared", "PIR alarm cleared"),
        ("e_alarmPIR", "PIR motion detected"),
        ("e_clearAlarmPIR", "PIR alarm cleared"),
        ("temper_alarm", "Tamper detected"),
        ("unlock_alarm", "Door opened"),
        ("lock_alarm", "Door closed"),
        ("e_unlockAlarm", "Door opened"),
        ("e_lockAlarm", "Door closed"),
        ("siren_warning", "Siren alarm"),
        ("siren_alarm_cleared", "Siren cleared"),
        ("siren_alarm_failed", "Siren alarm failed"),
        ("siren_alarm_clear_fail", "Siren clear failed"),
        ("e_sirenAlarm", "Siren alarm"),
        ("e_clearSirenAlarm", "Siren cleared"),
        ("e_sirenAlarmFail", "Siren alarm failed"),
        ("e_clearSirenAlarmFail", "Siren clear failed"),
        ("control.lock.unlockEvent", "Door unlocked"),
        ("control.lock.unlockRecord", "Door unlocked"),
        ("control.lock.forcedLock", "Forced lock"),
        ("detection.door.opened", "Door opened"),
        ("detection.door.closed", "Door closed"),
        ("detection.loitering.detected", "Loitering detected"),
    ],
)
@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_product_model_events_localized(
    hass: HomeAssistant, msg_type: str, expected_fragment: str
) -> None:
    """Product-model IoT identifiers from sample models have notify copy."""
    title, _ = await _async_build_notification_message(
        hass, {"msg_type": msg_type, "device_name": "Cam"}
    )
    assert title == f"Imou Life · {expected_fragment}"


@pytest.mark.parametrize(
    ("raw", "tz_name", "expected"),
    [
        (1723888205, "UTC", "2024-08-17 09:50:05"),
        (1723888205, "Asia/Shanghai", "2024-08-17 17:50:05"),
        ("2026-08-17T14:30:05", "UTC", "2026-08-17 14:30:05"),
        ("2026-08-17T14:30:05Z", "Asia/Shanghai", "2026-08-17 22:30:05"),
        ("20260817T143005", "UTC", "2026-08-17 14:30:05"),
        ("20260817T143005Z", "Asia/Shanghai", "2026-08-17 22:30:05"),
        ("14:30:05", "UTC", "14:30:05"),
        (None, "UTC", ""),
    ],
)
def test_format_notification_time_normalizes_iot_and_iso(
    raw, tz_name, expected
) -> None:
    """Normalize full datetimes to HA local time; time-only stays as-is."""
    from zoneinfo import ZoneInfo

    tz = ZoneInfo(tz_name)
    assert _format_notification_time(raw, tz) == expected


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_notify_ignores_cloud_device_name(hass: HomeAssistant) -> None:
    """Notify body never falls back to cloud dname/cname."""
    _title, message = await _async_build_notification_message(
        hass,
        {
            "msg_type": "alarmLocal",
            "name": "Cloud Dname",
            "device_id": "SN1",
        },
    )
    assert "SN1" in message
    assert "Cloud Dname" not in message


@pytest.mark.usefixtures("enable_custom_integrations")
@pytest.mark.parametrize(
    ("msg_type", "expected"),
    [
        ("human", "Person detected"),
        ("Doorbell", "Doorbell pressed"),
        ("alarmPIR", "PIR motion detected"),
        ("e_aiVehArea", "Vehicle entered the area"),
    ],
)
async def test_webhook_alarm_copy_is_an_event_sentence(
    hass: HomeAssistant, msg_type: str, expected: str
) -> None:
    """English titles follow common security-notification phrasing."""
    title, _ = await _async_build_notification_message(
        hass, {"msg_type": msg_type, "device_name": "Cam"}
    )
    assert title == f"Imou Life · {expected}"


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_unknown_msg_type_uses_unknown_alarm(
    hass: HomeAssistant,
) -> None:
    """Unmapped ids do not crash; the title uses the unknown-alarm label."""
    from custom_components.imou_life.const import DOMAIN
    from homeassistant.helpers import translation

    await translation.async_get_translations(
        hass, "en", "selector", integrations={DOMAIN}
    )
    title, message = await _async_build_notification_message(
        hass, {"msg_type": "totallyUnknownType", "device_name": "Cam"}
    )
    assert title == "Imou Life · Alarm"
    assert "Type:" not in message
    assert "Device: Cam" in message


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_notification_includes_area_when_assigned(
    hass: HomeAssistant,
) -> None:
    """HA area becomes a location line; no empty location when unset."""
    await hass.config.async_set_time_zone("UTC")
    config_entry = MockConfigEntry(domain=DOMAIN, data={})
    config_entry.add_to_hass(hass)
    registry = dr.async_get(hass)
    device = registry.async_get_or_create(
        config_entry_id=config_entry.entry_id,
        identifiers={(DOMAIN, "SN1_0")},
        name="Front Door Cam",
    )
    area = ar.async_get(hass).async_get_or_create("Front yard")
    registry.async_update_device(device.id, area_id=area.id)

    _title, message = await _async_build_notification_message(
        hass,
        {
            "msg_type": "human",
            "device_id": "SN1",
            "channel_id": "0",
            "device_name": "Front Door Cam",
        },
    )
    assert "Device: Front Door Cam" in message
    assert "Location: Front yard" in message

    registry.async_update_device(device.id, area_id=None)
    _title, message = await _async_build_notification_message(
        hass,
        {
            "msg_type": "human",
            "device_id": "SN1",
            "channel_id": "0",
            "device_name": "Front Door Cam",
        },
    )
    assert "Location:" not in message


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_notification_includes_labels_when_assigned(
    hass: HomeAssistant,
) -> None:
    """HA device labels become a labels line; omit when none."""
    await hass.config.async_set_time_zone("UTC")
    config_entry = MockConfigEntry(domain=DOMAIN, data={})
    config_entry.add_to_hass(hass)
    registry = dr.async_get(hass)
    device = registry.async_get_or_create(
        config_entry_id=config_entry.entry_id,
        identifiers={(DOMAIN, "SN1_0")},
        name="Front Door Cam",
    )
    label_reg = lr.async_get(hass)
    outdoor = label_reg.async_create("Outdoor")
    priority = label_reg.async_create("Priority")
    registry.async_update_device(
        device.id, labels={outdoor.label_id, priority.label_id}
    )

    _title, message = await _async_build_notification_message(
        hass,
        {
            "msg_type": "human",
            "device_id": "SN1",
            "channel_id": "0",
            "device_name": "Front Door Cam",
        },
    )
    assert "Device: Front Door Cam" in message
    assert "Labels: Outdoor / Priority" in message

    registry.async_update_device(device.id, labels=set())
    _title, message = await _async_build_notification_message(
        hass,
        {
            "msg_type": "human",
            "device_id": "SN1",
            "channel_id": "0",
            "device_name": "Front Door Cam",
        },
    )
    assert "Labels:" not in message


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_notify_prefers_ha_device_name(hass: HomeAssistant) -> None:
    """Notify body uses HA device_name over push name."""
    _title, message = await _async_build_notification_message(
        hass,
        {
            "msg_type": "alarmLocal",
            "device_name": "HA Front",
            "name": "Cloud Dname",
            "device_id": "SN1",
        },
    )
    assert "HA Front" in message
    assert "Cloud Dname" not in message


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_event_includes_ha_device_name(hass: HomeAssistant) -> None:
    """Bus events expose registry display name as device_name."""
    events: list[Event] = []
    hass.bus.async_listen(EVENT_IMOU_ALARM, collect_into(events))
    setup_imou_runtime(hass, push_enabled=True, selected_devices=["SN1"])
    entry = next(iter(hass.config_entries.async_entries(DOMAIN)))
    registry = dr.async_get(hass)
    device = registry.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, "SN1_0")},
        name="Cloud",
    )
    registry.async_update_device(device.id, name_by_user="HA Front")

    response = await async_handle_imou_webhook(
        hass,
        "webhook-id",
        MockRequest(
            {
                "msgType": "detection.motion.detected",
                "deviceId": "SN1",
                "channelId": "0",
                "dname": "Cloud Dname",
            }
        ),
    )
    await hass.async_block_till_done(wait_background_tasks=True)

    assert response.status == 200
    assert len(events) == 1
    assert events[0].data["device_name"] == "HA Front"
    assert events[0].data["name"] == "Cloud Dname"
    assert events[0].data["device_id"] == "SN1"


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_product_key_uses_accessory_ha_name(hass: HomeAssistant) -> None:
    """A capability event with a product id uses the accessory Home Assistant name."""
    notify_calls = async_mock_service(hass, "notify", "persistent_notification")
    setup_imou_runtime(
        hass,
        push_enabled=True,
        selected_devices=["ACC1"],
        notify_services=["notify.persistent_notification"],
        register_ha_devices=False,
    )
    entry = next(iter(hass.config_entries.async_entries(DOMAIN)))
    registry = dr.async_get(hass)
    device = registry.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, "ACC1_pidSmoke")},
        name="Cloud Smoke",
    )
    registry.async_update_device(device.id, name_by_user="厨房烟感")

    response = await async_handle_imou_webhook(
        hass,
        "webhook-id",
        MockRequest(
            {
                "msgType": "sensor.smoke.alarm",
                "pid": "pidSmoke",
                "did": "ACC1",
                "dname": "Cloud Smoke",
                "localTime": "2026-08-17T14:30:05",
                "content": {"monitor": {"channel": 0, "action": 1}},
            }
        ),
    )
    await hass.async_block_till_done(wait_background_tasks=True)

    assert response.status == 200
    assert len(notify_calls) == 1
    assert "data" not in notify_calls[0].data
    assert notify_calls[0].data["title"].startswith("Imou Life ·")
    assert "厨房烟感" in notify_calls[0].data["message"]
    assert "ACC1" not in notify_calls[0].data["message"]


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_drops_v1_envelopes_without_resolving(
    hass: HomeAssistant,
) -> None:
    """iotEvent and numeric refs are dropped and never resolved."""
    events: list[Event] = []
    alarms: list[Event] = []
    hass.bus.async_listen(EVENT_IMOU_EVENT, collect_into(events))
    hass.bus.async_listen(EVENT_IMOU_ALARM, collect_into(alarms))
    runtime = setup_imou_runtime(hass, push_enabled=True, selected_devices=["SN1"])
    runtime.coordinator.device_manager.delegate.async_resolve_event_identifier = (
        AsyncMock(side_effect=AssertionError("v1 identifier resolve must not run"))
    )

    for payload in (
        {
            "msgType": "iotEvent",
            "pid": "mhpf7Dsz",
            "did": "SN1",
            "content": {"event": "33000", "outputData": {"bar": 2}},
        },
        {
            "msgType": "iotProperty",
            "pid": "pid1",
            "deviceId": "SN1",
            "properties": {"10001": 1},
        },
        {"msgType": "videoMotion", "deviceId": "SN1"},
        {"msgType": "human", "deviceId": "SN1"},
        {"msgType": "abAlarmSound", "deviceId": "SN1"},
        {"msgType": "electricity", "deviceId": "SN1"},
        {"msgType": "closeCamera", "deviceId": "SN1"},
        {"msgType": "alarmLocal", "deviceId": "SN1"},
        {"msgType": "newAlarmFromCloud", "deviceId": "SN1"},
        {"deviceId": "SN1"},
    ):
        response = await async_handle_imou_webhook(
            hass, "webhook-id", MockRequest(payload)
        )
        assert response.status == 200

    await hass.async_block_till_done(wait_background_tasks=True)
    assert events == []
    assert alarms == []
    assert runtime.push_msg_type_counts == {}
    runtime.coordinator.device_manager.delegate.async_resolve_event_identifier.assert_not_awaited()


@pytest.mark.usefixtures("enable_custom_integrations")
@pytest.mark.parametrize("msg_type", [None, "", "  ", 1, [], {}])
async def test_webhook_malformed_msg_type_is_dropped(
    hass: HomeAssistant, msg_type: object
) -> None:
    """Malformed msgType values are acknowledged and ignored."""
    generic_events: list[Event] = []
    hass.bus.async_listen(EVENT_IMOU_EVENT, collect_into(generic_events))
    setup_imou_runtime(hass, push_enabled=True, selected_devices=["device_1"])

    response = await async_handle_imou_webhook(
        hass,
        "webhook-id",
        MockRequest({"msgType": msg_type, "deviceId": "device_1"}),
    )
    await hass.async_block_till_done(wait_background_tasks=True)

    assert response.status == 200
    assert generic_events == []


@pytest.mark.usefixtures("enable_custom_integrations")
@pytest.mark.parametrize("msg_type", ["numberstat", "e_numberstat", " E_NumberStat "])
async def test_webhook_recognized_non_alarm_operation_is_dropped(
    hass: HomeAssistant,
    msg_type: str,
) -> None:
    """Legacy operation names are not capability events."""
    generic_events: list[Event] = []
    alarm_events: list[Event] = []
    hass.bus.async_listen(EVENT_IMOU_EVENT, collect_into(generic_events))
    hass.bus.async_listen(EVENT_IMOU_ALARM, collect_into(alarm_events))
    setup_imou_runtime(hass, selected_devices=["device_1"])

    with (
        patch(
            "custom_components.imou_life.webhook.async_maybe_decrypt_thumbnail",
            new_callable=AsyncMock,
            return_value=None,
        ) as mock_thumbnail,
        patch(
            "custom_components.imou_life.webhook._async_send_notifications",
            new_callable=AsyncMock,
        ) as mock_notify,
        patch(
            "custom_components.imou_life.webhook.async_maybe_record_from_alarm",
            new_callable=AsyncMock,
        ) as mock_record,
    ):
        response = await async_handle_imou_webhook(
            hass,
            "webhook-id",
            MockRequest({"msgType": msg_type, "deviceId": "device_1"}),
        )
        await hass.async_block_till_done(wait_background_tasks=True)

    assert response.status == 200
    assert generic_events == []
    assert alarm_events == []
    mock_thumbnail.assert_not_awaited()
    mock_notify.assert_not_awaited()
    mock_record.assert_not_awaited()


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_records_msg_type_counts(hass: HomeAssistant) -> None:
    """Accepted capability events increment runtime msgType counters."""
    runtime = setup_imou_runtime(hass, push_enabled=True, selected_devices=["device_1"])

    await async_handle_imou_webhook(
        hass,
        "webhook-id",
        MockRequest({"msgType": "detection.motion.detected", "deviceId": "device_1"}),
    )
    await async_handle_imou_webhook(
        hass,
        "webhook-id",
        MockRequest({"msgType": "detection.motion.detected", "deviceId": "device_1"}),
    )
    await async_handle_imou_webhook(
        hass,
        "webhook-id",
        MockRequest({"msgType": "detection.person.detected", "deviceId": "device_1"}),
    )
    await hass.async_block_till_done(wait_background_tasks=True)

    assert runtime.push_msg_type_counts["detection.motion.detected"] == 2
    assert runtime.push_msg_type_counts["detection.person.detected"] == 1
    assert runtime.push_last_msg_type == "detection.person.detected"
    assert runtime.push_last_received_at is not None


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_filtered_device_does_not_count(
    hass: HomeAssistant,
) -> None:
    """Unselected devices do not update push counters."""
    runtime = setup_imou_runtime(
        hass,
        push_enabled=True,
        selected_devices=["selected_device"],
    )

    await async_handle_imou_webhook(
        hass,
        "webhook-id",
        MockRequest(
            {"msgType": "detection.motion.detected", "deviceId": "other_device"}
        ),
    )
    await hass.async_block_till_done(wait_background_tasks=True)

    assert runtime.push_msg_type_counts == {}
    assert runtime.push_last_msg_type is None


def test_record_push_msg_caps_distinct_keys() -> None:
    """More than 50 distinct msgTypes fold into _other."""
    runtime = ImouRuntimeData(coordinator=MagicMock())
    for i in range(50):
        runtime.record_push_msg(f"type_{i}")
    assert len(runtime.push_msg_type_counts) == 50
    runtime.record_push_msg("type_extra")
    assert runtime.push_msg_type_counts["_other"] == 1
    assert "type_extra" not in runtime.push_msg_type_counts
    assert runtime.push_last_msg_type == "type_extra"


def _register_notify_on_alarm_switch(
    hass: HomeAssistant,
    *,
    device_key: str,
    switch_on: bool | None = True,
    state: str | None = None,
) -> None:
    registry = er.async_get(hass)
    switch = registry.async_get_or_create(
        "switch",
        DOMAIN,
        f"{device_key}${PARAM_NOTIFY_ON_ALARM}",
        suggested_object_id="front_notify_on_alarm",
    )
    hass.states.async_set(
        switch.entity_id,
        state if state is not None else (STATE_ON if switch_on else STATE_OFF),
    )


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_skips_notify_when_device_switch_off(
    hass: HomeAssistant,
) -> None:
    """A per-device notify switch off still fires alarm events."""
    alarm_events: list[Event] = []
    hass.bus.async_listen(EVENT_IMOU_ALARM, collect_into(alarm_events))
    setup_imou_runtime(
        hass,
        push_enabled=True,
        selected_devices=["SN1"],
        notify_services=["notify.test"],
    )
    _register_notify_on_alarm_switch(hass, device_key="SN1_0", switch_on=False)
    calls = async_mock_service(hass, "notify", "test")

    await async_handle_imou_webhook(
        hass,
        "webhook-id",
        MockRequest(
            {
                "msgType": "detection.person.detected",
                "deviceId": "SN1",
                "channelId": "0",
            }
        ),
    )
    await hass.async_block_till_done(wait_background_tasks=True)

    assert len(alarm_events) == 1
    assert calls == []


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_notifies_when_device_switch_on(hass: HomeAssistant) -> None:
    """Account targets plus an on switch send the alarm notification."""
    setup_imou_runtime(
        hass,
        push_enabled=True,
        selected_devices=["SN1"],
        notify_services=["notify.test"],
    )
    _register_notify_on_alarm_switch(hass, device_key="SN1_0", switch_on=True)
    calls = async_mock_service(hass, "notify", "test")

    await async_handle_imou_webhook(
        hass,
        "webhook-id",
        MockRequest(
            {
                "msgType": "detection.person.detected",
                "deviceId": "SN1",
                "channelId": "0",
            }
        ),
    )
    await hass.async_block_till_done(wait_background_tasks=True)

    assert len(calls) == 1


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_notifies_when_device_switch_missing(
    hass: HomeAssistant,
) -> None:
    """No switch entity means notify stays on, matching the default."""
    setup_imou_runtime(
        hass,
        push_enabled=True,
        selected_devices=["SN1"],
        notify_services=["notify.test"],
    )
    calls = async_mock_service(hass, "notify", "test")

    await async_handle_imou_webhook(
        hass,
        "webhook-id",
        MockRequest(
            {
                "msgType": "detection.person.detected",
                "deviceId": "SN1",
                "channelId": "0",
            }
        ),
    )
    await hass.async_block_till_done(wait_background_tasks=True)

    assert len(calls) == 1


@pytest.mark.usefixtures("enable_custom_integrations")
@pytest.mark.parametrize("switch_state", [STATE_UNAVAILABLE, STATE_UNKNOWN])
async def test_webhook_notifies_when_device_switch_not_off(
    hass: HomeAssistant, switch_state: str
) -> None:
    """Unavailable/unknown switch keeps the default-on notify behavior."""
    setup_imou_runtime(
        hass,
        push_enabled=True,
        selected_devices=["SN1"],
        notify_services=["notify.test"],
    )
    _register_notify_on_alarm_switch(hass, device_key="SN1_0", state=switch_state)
    calls = async_mock_service(hass, "notify", "test")

    await async_handle_imou_webhook(
        hass,
        "webhook-id",
        MockRequest(
            {
                "msgType": "detection.person.detected",
                "deviceId": "SN1",
                "channelId": "0",
            }
        ),
    )
    await hass.async_block_till_done(wait_background_tasks=True)

    assert len(calls) == 1


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_iot_notify_uses_accessory_not_camera(
    hass: HomeAssistant,
) -> None:
    """Accessory events do not inherit the parent camera notify switch."""
    setup_imou_runtime(
        hass,
        push_enabled=True,
        selected_devices=["ACC1"],
        notify_services=["notify.test"],
        register_ha_devices=False,
    )
    entry = next(iter(hass.config_entries.async_entries(DOMAIN)))
    register_imou_ha_device(hass, entry, "ACC1", channel_id="0", name="Garden Cam")
    register_imou_ha_device(
        hass,
        entry,
        "ACC1",
        channel_id=None,
        product_id="pidSmoke",
        name="Kitchen Smoke",
    )
    _register_notify_on_alarm_switch(hass, device_key="ACC1_0", switch_on=False)
    _register_notify_on_alarm_switch(hass, device_key="ACC1_pidSmoke", switch_on=True)
    calls = async_mock_service(hass, "notify", "test")

    await async_handle_imou_webhook(
        hass,
        "webhook-id",
        MockRequest(
            {
                "msgType": "sensor.smoke.alarm",
                "pid": "pidSmoke",
                "did": "ACC1",
                "content": {"monitor": {"channel": 0, "action": 1}},
            }
        ),
    )
    await hass.async_block_till_done(wait_background_tasks=True)

    assert len(calls) == 1
    assert "Kitchen Smoke" in calls[0].data["message"]
    assert "Garden Cam" not in calls[0].data["message"]


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_iot_missing_accessory_switch_does_not_use_camera(
    hass: HomeAssistant,
) -> None:
    """Missing accessory switch defaults on; do not inherit the camera off."""
    setup_imou_runtime(
        hass,
        push_enabled=True,
        selected_devices=["ACC1"],
        notify_services=["notify.test"],
        register_ha_devices=False,
    )
    entry = next(iter(hass.config_entries.async_entries(DOMAIN)))
    register_imou_ha_device(hass, entry, "ACC1", channel_id="0", name="Garden Cam")
    register_imou_ha_device(
        hass,
        entry,
        "ACC1",
        channel_id=None,
        product_id="pidSmoke",
        name="Kitchen Smoke",
    )
    _register_notify_on_alarm_switch(hass, device_key="ACC1_0", switch_on=False)
    calls = async_mock_service(hass, "notify", "test")

    await async_handle_imou_webhook(
        hass,
        "webhook-id",
        MockRequest(
            {
                "msgType": "sensor.smoke.alarm",
                "pid": "pidSmoke",
                "did": "ACC1",
                "content": {"monitor": {"channel": 0, "action": 1}},
            }
        ),
    )
    await hass.async_block_till_done(wait_background_tasks=True)

    assert len(calls) == 1


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_companion_notify_opens_device_page(
    hass: HomeAssistant,
) -> None:
    """notify.mobile_app_* gets url and clickAction to the HA device page."""
    setup_imou_runtime(
        hass,
        push_enabled=True,
        selected_devices=["SN1"],
        notify_services=["notify.mobile_app_phone"],
    )
    device = registry_row_for_key(hass, "SN1_0")
    assert device is not None
    calls = async_mock_service(hass, "notify", "mobile_app_phone")

    await async_handle_imou_webhook(
        hass,
        "webhook-id",
        MockRequest(
            {
                "msgType": "detection.person.detected",
                "deviceId": "SN1",
                "channelId": "0",
            }
        ),
    )
    await hass.async_block_till_done(wait_background_tasks=True)

    assert len(calls) == 1
    path = f"/config/devices/device/{device.id}"
    assert calls[0].data["title"].startswith("Imou Life ·")
    assert calls[0].data["data"]["url"] == path
    assert calls[0].data["data"]["clickAction"] == path


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_non_companion_notify_has_no_click_data(
    hass: HomeAssistant,
) -> None:
    """qiyewechat.send only receives title and message."""
    setup_imou_runtime(
        hass,
        push_enabled=True,
        selected_devices=["SN1"],
        notify_services=["qiyewechat.send"],
    )
    calls = async_mock_service(hass, "qiyewechat", "send")

    await async_handle_imou_webhook(
        hass,
        "webhook-id",
        MockRequest(
            {
                "msgType": "detection.person.detected",
                "deviceId": "SN1",
                "channelId": "0",
            }
        ),
    )
    await hass.async_block_till_done(wait_background_tasks=True)

    assert len(calls) == 1
    assert "data" not in calls[0].data
    assert "url" not in calls[0].data


def _setup_thumbnail_notify(
    hass: HomeAssistant,
    *,
    attach: bool,
    notify_services: list[str],
    device_id: str = "SN1",
) -> tuple[ImouRuntimeData, MockConfigEntry]:
    runtime = setup_imou_runtime(
        hass,
        push_enabled=True,
        selected_devices=[device_id],
        notify_services=notify_services,
        options={PARAM_ATTACH_DECRYPTED_THUMBNAIL: attach},
    )
    entry = next(iter(hass.config_entries.async_entries(DOMAIN)))
    return runtime, entry


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_companion_notify_includes_decrypted_thumb(
    hass: HomeAssistant,
) -> None:
    """Companion notify merges image and attachment when decrypt returns a URL."""
    _runtime, _entry = _setup_thumbnail_notify(
        hass,
        attach=True,
        notify_services=["notify.mobile_app_phone"],
    )
    device = registry_row_for_key(hass, "SN1_0")
    assert device is not None
    hass.config.external_url = "https://ha.example.com"
    calls = async_mock_service(hass, "notify", "mobile_app_phone")
    thumb_url = "/local/imou_life/thumbs/1.jpg"
    public_url = "https://ha.example.com/local/imou_life/thumbs/1.jpg"

    async def _inject_thumb(
        _hass: HomeAssistant,
        _entry: MockConfigEntry,
        _runtime: ImouRuntimeData,
        _event_data: dict[str, Any],
    ) -> str:
        return thumb_url

    with patch(
        "custom_components.imou_life.webhook.async_maybe_decrypt_thumbnail",
        AsyncMock(side_effect=_inject_thumb),
    ) as mock_decrypt:
        await async_handle_imou_webhook(
            hass,
            "webhook-id",
            MockRequest(
                {
                    "msgType": "detection.person.detected",
                    "deviceId": "SN1",
                    "channelId": "0",
                    "id": "1",
                    "picUrlArray": ["https://a/big", "https://a/small"],
                }
            ),
        )
        await hass.async_block_till_done(wait_background_tasks=True)

    mock_decrypt.assert_awaited_once()
    assert len(calls) == 1
    path = f"/config/devices/device/{device.id}"
    data = calls[0].data["data"]
    assert data["url"] == path
    assert data["clickAction"] == path
    assert data["image"] == public_url
    assert data["attachment"]["url"] == public_url
    # iOS wants a file extension here, not a MIME type: an unrecognised value
    # makes it drop the attachment, and attachment.url overrides "image", so
    # the notification arrives with no picture at all.
    assert data["attachment"]["content-type"] == "jpg"
    assert "icon_url" not in data


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_thumb_is_attempted_even_if_old_switch_is_off(
    hass: HomeAssistant,
) -> None:
    """Alarm pictures are decrypted even when the removed switch was off."""
    _setup_thumbnail_notify(
        hass,
        attach=False,
        notify_services=["notify.mobile_app_phone"],
    )
    calls = async_mock_service(hass, "notify", "mobile_app_phone")

    with (
        patch(
            "custom_components.imou_life.pic_thumbnail.native_platform_supported",
            return_value=True,
        ),
        patch(
            "custom_components.imou_life.pic_thumbnail.LCOpenPicDecoder",
        ) as mock_decoder_cls,
        patch(
            "custom_components.imou_life.pic_thumbnail._async_download_picture",
            AsyncMock(return_value=None),
        ),
    ):
        await async_handle_imou_webhook(
            hass,
            "webhook-id",
            MockRequest(
                {
                    "msgType": "detection.person.detected",
                    "deviceId": "SN1",
                    "channelId": "0",
                    "picUrlArray": ["https://a/big", "https://a/small"],
                }
            ),
        )
        await hass.async_block_till_done(wait_background_tasks=True)

    mock_decoder_cls.assert_called()
    assert len(calls) == 1
    assert "image" not in calls[0].data.get("data", {})


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_qiyewechat_thumb_option_on_has_no_data(
    hass: HomeAssistant,
) -> None:
    """qiyewechat.send never receives a data payload, even when thumbs are on."""
    _setup_thumbnail_notify(
        hass,
        attach=True,
        notify_services=["qiyewechat.send"],
    )
    calls = async_mock_service(hass, "qiyewechat", "send")

    with patch(
        "custom_components.imou_life.webhook.async_maybe_decrypt_thumbnail",
        AsyncMock(return_value="/local/imou_life/thumbs/1.jpg"),
    ):
        await async_handle_imou_webhook(
            hass,
            "webhook-id",
            MockRequest(
                {
                    "msgType": "detection.person.detected",
                    "deviceId": "SN1",
                    "channelId": "0",
                    "picUrlArray": ["https://a/big"],
                }
            ),
        )
        await hass.async_block_till_done(wait_background_tasks=True)

    assert len(calls) == 1
    assert "data" not in calls[0].data


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_no_pic_url_array_skips_decrypt(hass: HomeAssistant) -> None:
    """Push without picUrlArray must not invoke decrypt."""
    _setup_thumbnail_notify(
        hass,
        attach=True,
        notify_services=["notify.mobile_app_phone"],
    )
    async_mock_service(hass, "notify", "mobile_app_phone")

    with patch(
        "custom_components.imou_life.pic_thumbnail.LCOpenPicDecoder",
    ) as mock_decoder_cls:
        await async_handle_imou_webhook(
            hass,
            "webhook-id",
            MockRequest(
                {
                    "msgType": "detection.person.detected",
                    "deviceId": "SN1",
                    "channelId": "0",
                }
            ),
        )
        await hass.async_block_till_done(wait_background_tasks=True)

    mock_decoder_cls.assert_not_called()


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_tcm_without_password_skips_decrypt(hass: HomeAssistant) -> None:
    """TCM devices without a password must not call the native decoder."""
    runtime, _entry = _setup_thumbnail_notify(
        hass,
        attach=True,
        notify_services=["notify.mobile_app_phone"],
    )
    device = MagicMock()
    device.device_id = "SN1"
    device.device_ability = "WLAN,TCM"
    runtime.coordinator.devices_by_key = {"SN1_0": device}
    async_mock_service(hass, "notify", "mobile_app_phone")

    with patch(
        "custom_components.imou_life.pic_thumbnail.LCOpenPicDecoder",
    ) as mock_decoder_cls:
        await async_handle_imou_webhook(
            hass,
            "webhook-id",
            MockRequest(
                {
                    "msgType": "detection.person.detected",
                    "deviceId": "SN1",
                    "channelId": "0",
                    "picUrlArray": ["https://a/big", "https://a/small"],
                }
            ),
        )
        await hass.async_block_till_done(wait_background_tasks=True)

    mock_decoder_cls.assert_not_called()


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_notify_never_calls_device_image(hass: HomeAssistant) -> None:
    """Alarm notify path must not snapshot via async_get_device_image."""
    runtime = setup_imou_runtime(
        hass,
        push_enabled=True,
        selected_devices=["SN1"],
        notify_services=["notify.mobile_app_phone"],
        options={PARAM_ATTACH_DECRYPTED_THUMBNAIL: True},
    )
    runtime.coordinator.device_manager.async_get_device_image = AsyncMock()
    async_mock_service(hass, "notify", "mobile_app_phone")

    with patch(
        "custom_components.imou_life.webhook.async_maybe_decrypt_thumbnail",
        AsyncMock(return_value=None),
    ):
        await async_handle_imou_webhook(
            hass,
            "webhook-id",
            MockRequest(
                {
                    "msgType": "detection.person.detected",
                    "deviceId": "SN1",
                    "channelId": "0",
                    "picUrlArray": ["https://a/big"],
                }
            ),
        )
        await hass.async_block_till_done(wait_background_tasks=True)

    runtime.coordinator.device_manager.async_get_device_image.assert_not_awaited()


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_decrypts_without_notify_and_sets_event_path(
    hass: HomeAssistant,
) -> None:
    """Alarm fires immediately; decrypt still dispatches the still with no notify."""
    import asyncio

    from custom_components.imou_life.const import SIGNAL_IMOU_ALARM_THUMBNAIL
    from homeassistant.helpers.dispatcher import async_dispatcher_connect

    _setup_thumbnail_notify(hass, attach=True, notify_services=[])
    events: list[Event] = []
    thumbs: list[dict[str, Any]] = []
    hass.bus.async_listen(EVENT_IMOU_ALARM, collect_into(events))
    unsub = async_dispatcher_connect(hass, SIGNAL_IMOU_ALARM_THUMBNAIL, thumbs.append)
    thumb_url = "/local/imou_life/thumbs/1.jpg"
    decrypt_started = asyncio.Event()
    allow_decrypt = asyncio.Event()

    async def _slow_decrypt(*_args: Any, **_kwargs: Any) -> str:
        decrypt_started.set()
        await allow_decrypt.wait()
        return thumb_url

    try:
        with patch(
            "custom_components.imou_life.webhook.async_maybe_decrypt_thumbnail",
            AsyncMock(side_effect=_slow_decrypt),
        ) as mock_decrypt:
            await async_handle_imou_webhook(
                hass,
                "webhook-id",
                MockRequest(
                    {
                        "msgType": "detection.person.detected",
                        "deviceId": "SN1",
                        "channelId": "0",
                        "picUrlArray": ["https://a/big?sig=secret"],
                    }
                ),
            )
            await decrypt_started.wait()
            # Yield one loop turn so bus callbacks run while decrypt stays blocked.
            await asyncio.sleep(0)
            # Alarm event must already have fired before decrypt completes.
            assert len(events) == 1
            assert events[0].data["event_category"] == "person"
            assert thumbs == []

            allow_decrypt.set()
            await hass.async_block_till_done(wait_background_tasks=True)
    finally:
        unsub()

    mock_decrypt.assert_awaited_once()
    assert len(thumbs) == 1
    assert thumbs[0]["thumbnail_path"] == thumb_url


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_bus_redacts_secrets_and_sets_event_category(
    hass: HomeAssistant,
) -> None:
    """Bus events drop top-level token, redact raw secrets, and add event_category."""
    _setup_thumbnail_notify(hass, attach=True, notify_services=[])
    events: list[Event] = []
    alarms: list[Event] = []
    hass.bus.async_listen(EVENT_IMOU_EVENT, collect_into(events))
    hass.bus.async_listen(EVENT_IMOU_ALARM, collect_into(alarms))
    seen_decrypt_raw: list[dict[str, Any]] = []

    async def _capture_decrypt(
        _hass: HomeAssistant,
        _entry: MockConfigEntry,
        _runtime: ImouRuntimeData,
        event_data: dict[str, Any],
    ) -> None:
        seen_decrypt_raw.append(event_data["raw"])
        return None

    with patch(
        "custom_components.imou_life.webhook.async_maybe_decrypt_thumbnail",
        AsyncMock(side_effect=_capture_decrypt),
    ):
        await async_handle_imou_webhook(
            hass,
            "webhook-id",
            MockRequest(
                {
                    "msgType": "detection.vehicle.detected",
                    "deviceId": "SN1",
                    "channelId": "0",
                    "token": "top-secret-token",
                    "picUrlArray": ["https://cdn.example/pic.jpg?auth=secret123"],
                }
            ),
        )
        await hass.async_block_till_done(wait_background_tasks=True)

    # Internal decrypt still receives the original signed URL.
    assert seen_decrypt_raw[0]["picUrlArray"] == [
        "https://cdn.example/pic.jpg?auth=secret123"
    ]
    for fired in (events[0].data, alarms[0].data):
        assert "token" not in fired
        assert fired["event_category"] == "vehicle"
        assert fired["raw"]["token"] == "***"
        assert fired["raw"]["picUrlArray"] == ["https://cdn.example/pic.jpg"]


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_companion_notify_groups_by_device_and_marks_urgent(
    hass: HomeAssistant,
) -> None:
    """Companion notifications group by device and elevate urgent call/hijack pushes."""
    _setup_thumbnail_notify(
        hass,
        attach=False,
        notify_services=["notify.mobile_app_phone"],
    )
    calls = async_mock_service(hass, "notify", "mobile_app_phone")

    with patch(
        "custom_components.imou_life.webhook.async_maybe_decrypt_thumbnail",
        AsyncMock(return_value=None),
    ):
        await async_handle_imou_webhook(
            hass,
            "webhook-id",
            MockRequest(
                {
                    "msgType": "detection.motion.detected",
                    "deviceId": "SN1",
                    "channelId": "0",
                }
            ),
        )
        await async_handle_imou_webhook(
            hass,
            "webhook-id",
            MockRequest(
                {
                    "msgType": "call.session.called",
                    "deviceId": "SN1",
                    "channelId": "0",
                }
            ),
        )
        await hass.async_block_till_done(wait_background_tasks=True)

    assert len(calls) == 2
    normal_data = calls[0].data["data"]
    assert normal_data["group"] == "imou_life_SN1_0"
    assert normal_data["channel"] == "imou_life_alarm"
    assert "importance" not in normal_data
    assert "push" not in normal_data

    urgent_data = calls[1].data["data"]
    assert urgent_data["group"] == "imou_life_SN1_0"
    assert urgent_data["channel"] == "imou_life_urgent"
    assert urgent_data["importance"] == "high"
    assert urgent_data["push"] == {"interruption-level": "time-sensitive"}


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_skips_local_record_for_benign_closing_events(
    hass: HomeAssistant,
) -> None:
    """Door-closed / lock-closed events must not trigger 60s alarm recording."""
    _setup_thumbnail_notify(hass, attach=False, notify_services=[])

    with (
        patch(
            "custom_components.imou_life.webhook.async_maybe_decrypt_thumbnail",
            AsyncMock(return_value=None),
        ),
        patch(
            "custom_components.imou_life.webhook.async_maybe_record_from_alarm",
            new_callable=AsyncMock,
        ) as mock_record,
    ):
        await async_handle_imou_webhook(
            hass,
            "webhook-id",
            MockRequest(
                {
                    "msgType": "detection.door.closed",
                    "deviceId": "SN1",
                    "channelId": "0",
                }
            ),
        )
        await async_handle_imou_webhook(
            hass,
            "webhook-id",
            MockRequest(
                {
                    "msgType": "detection.person.detected",
                    "deviceId": "SN1",
                    "channelId": "0",
                }
            ),
        )
        await hass.async_block_till_done(wait_background_tasks=True)

    assert mock_record.await_count == 1
    assert mock_record.call_args.args[2]["msg_type"] == "detection.person.detected"


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_web_notification_embeds_thumb(hass: HomeAssistant) -> None:
    """A drawer target gets one entry carrying the decrypted still as markdown."""
    _setup_thumbnail_notify(
        hass,
        attach=True,
        notify_services=["notify.persistent_notification"],
    )
    calls = async_mock_service(hass, "notify", "persistent_notification")
    thumb_url = "/local/imou_life/thumbs/1.jpg"

    with patch(
        "custom_components.imou_life.webhook.async_maybe_decrypt_thumbnail",
        AsyncMock(return_value=thumb_url),
    ):
        await async_handle_imou_webhook(
            hass,
            "webhook-id",
            MockRequest(
                {
                    "msgType": "detection.person.detected",
                    "deviceId": "SN1",
                    "channelId": "0",
                    "picUrlArray": ["https://a/big"],
                }
            ),
        )
        await hass.async_block_till_done(wait_background_tasks=True)

    # The image entry stands in for the target, so it must not fire as well.
    assert calls == []
    notifications = async_get_persistent_notifications(hass)
    notification = notifications["imou_life_alarm_SN1_0"]
    assert notification["message"].startswith(f"![]({thumb_url})")
    assert notification["title"].startswith("Imou Life ·")


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_no_web_notification_without_drawer_target(
    hass: HomeAssistant,
) -> None:
    """A decrypted still alone must not push into the drawer; it is opt-in."""
    _setup_thumbnail_notify(
        hass,
        attach=True,
        notify_services=["notify.mobile_app_phone"],
    )
    async_mock_service(hass, "notify", "mobile_app_phone")

    with patch(
        "custom_components.imou_life.webhook.async_maybe_decrypt_thumbnail",
        AsyncMock(return_value="/local/imou_life/thumbs/1.jpg"),
    ):
        await async_handle_imou_webhook(
            hass,
            "webhook-id",
            MockRequest(
                {
                    "msgType": "detection.person.detected",
                    "deviceId": "SN1",
                    "channelId": "0",
                    "picUrlArray": ["https://a/big"],
                }
            ),
        )
        await hass.async_block_till_done(wait_background_tasks=True)

    assert async_get_persistent_notifications(hass) == {}


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_drawer_target_still_fires_without_thumb(
    hass: HomeAssistant,
) -> None:
    """Text-only alarms leave the drawer target as the only web notification."""
    _setup_thumbnail_notify(
        hass,
        attach=True,
        notify_services=["notify.persistent_notification"],
    )
    calls = async_mock_service(hass, "notify", "persistent_notification")

    with patch(
        "custom_components.imou_life.webhook.async_maybe_decrypt_thumbnail",
        AsyncMock(return_value=None),
    ):
        await async_handle_imou_webhook(
            hass,
            "webhook-id",
            MockRequest(
                {
                    "msgType": "detection.person.detected",
                    "deviceId": "SN1",
                    "channelId": "0",
                }
            ),
        )
        await hass.async_block_till_done(wait_background_tasks=True)

    assert len(calls) == 1
    assert "imou_life_alarm_SN1_0" not in async_get_persistent_notifications(hass)


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_bounds_concurrent_dispatch(hass: HomeAssistant) -> None:
    """Accepted pushes must not pile unbounded background work."""
    from custom_components.imou_life.const import PUSH_DISPATCH_LIMIT

    setup_imou_runtime(hass, selected_devices=["SN1"])
    started = 0
    max_seen = 0
    release = asyncio.Event()

    async def _slow_dispatch(*_args: object, **_kwargs: object) -> None:
        nonlocal started, max_seen
        started += 1
        max_seen = max(max_seen, started)
        await release.wait()
        started -= 1

    with patch(
        "custom_components.imou_life.webhook._async_dispatch_imou_push",
        side_effect=_slow_dispatch,
    ):
        for _ in range(PUSH_DISPATCH_LIMIT + 4):
            await async_handle_imou_webhook(
                hass,
                "webhook-id",
                MockRequest(
                    {
                        "msgType": "detection.person.detected",
                        "deviceId": "SN1",
                        "channelId": "0",
                    }
                ),
            )
            for _ in range(20):
                await asyncio.sleep(0)
                if max_seen >= PUSH_DISPATCH_LIMIT:
                    break
        assert max_seen == PUSH_DISPATCH_LIMIT
        release.set()
        await hass.async_block_till_done(wait_background_tasks=True)


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_zh_cn_uses_simplified_chinese_copy(
    hass: HomeAssistant,
) -> None:
    """zh-CN must resolve to zh-Hans notify templates."""
    from custom_components.imou_life.const import DOMAIN
    from homeassistant.helpers import translation

    hass.config.language = "zh-CN"
    await translation.async_get_translations(
        hass, "zh-Hans", "selector", integrations={DOMAIN}
    )
    title, message = await _async_build_notification_message(
        hass, {"msg_type": "videoMotion", "device_name": "Cam"}
    )
    assert title.startswith("Imou Life ·")
    assert "设备\uff1aCam" in message


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_german_device_line(hass: HomeAssistant) -> None:
    """de.json must drive the notify body, not the English fallback."""
    from custom_components.imou_life.const import DOMAIN
    from homeassistant.helpers import translation

    hass.config.language = "de"
    await translation.async_get_translations(
        hass, "de", "selector", integrations={DOMAIN}
    )
    _title, message = await _async_build_notification_message(
        hass, {"msg_type": "videoMotion", "device_name": "Cam"}
    )
    assert "Gerät: Cam" in message
    assert "Device: Cam" not in message


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_v2_capability_push_requires_subscription(
    hass: HomeAssistant,
) -> None:
    """V2 capabilityEvent pushes are ignored when capability_event is not selected."""
    from custom_components.imou_life.const import PARAM_EVENT_PUSH_TYPES

    events: list[Event] = []
    hass.bus.async_listen(EVENT_IMOU_EVENT, collect_into(events))
    setup_imou_runtime(
        hass,
        selected_devices=["SN1"],
        options={PARAM_EVENT_PUSH_TYPES: ["device_status"]},
    )

    response = await async_handle_imou_webhook(
        hass,
        "webhook-id",
        MockRequest(
            {
                "msgType": "detection.motion.detected",
                "deviceId": "SN1",
                "channelId": "0",
            }
        ),
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    assert response.status == 200
    assert events == []


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_v2_capability_push_gated_by_device_events(
    hass: HomeAssistant,
) -> None:
    """V2 eventId must appear in the device capability list."""
    from unittest.mock import MagicMock

    from custom_components.imou_life.const import (
        PARAM_EVENT_PUSH_TYPES,
        imou_life_device_key,
    )
    from pyimouapi2.capability.catalog import CapabilitySet

    events: list[Event] = []
    hass.bus.async_listen(EVENT_IMOU_EVENT, collect_into(events))
    runtime = setup_imou_runtime(
        hass,
        selected_devices=["SN1"],
        options={
            PARAM_EVENT_PUSH_TYPES: ["capability_event"],
        },
    )
    device = MagicMock()
    device.device_id = "SN1"
    device.channel_id = "0"
    device.product_id = None
    device.device_name = "Cam"
    device.capability_set = CapabilitySet(
        properties={},
        services=frozenset(),
        events=frozenset({"detection.person.detected"}),
    )
    device.capability_ids = frozenset({"detection.person.detected"})
    key = imou_life_device_key(device)
    runtime.coordinator.devices_by_key = {key: device}
    runtime.coordinator.devices = [device]

    response = await async_handle_imou_webhook(
        hass,
        "webhook-id",
        MockRequest(
            {
                "msgType": "detection.motion.detected",
                "deviceId": "SN1",
                "channelId": "0",
            }
        ),
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    assert response.status == 200
    assert events == []


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_v2_motion_maps_to_legacy_msg_type(
    hass: HomeAssistant,
) -> None:
    """A capability event id is delivered unchanged."""
    from unittest.mock import MagicMock

    from custom_components.imou_life.const import (
        PARAM_EVENT_PUSH_TYPES,
        imou_life_device_key,
    )
    from pyimouapi2.capability.catalog import CapabilitySet

    events: list[Event] = []
    hass.bus.async_listen(EVENT_IMOU_EVENT, collect_into(events))
    runtime = setup_imou_runtime(
        hass,
        selected_devices=["SN1"],
        options={
            PARAM_EVENT_PUSH_TYPES: ["capability_event"],
        },
    )
    device = MagicMock()
    device.device_id = "SN1"
    device.channel_id = "0"
    device.product_id = None
    device.device_name = "Cam"
    device.capability_set = CapabilitySet(
        properties={},
        services=frozenset(),
        events=frozenset({"detection.motion.detected"}),
    )
    device.capability_ids = frozenset({"detection.motion.detected"})
    key = imou_life_device_key(device)
    runtime.coordinator.devices_by_key = {key: device}
    runtime.coordinator.devices = [device]

    response = await async_handle_imou_webhook(
        hass,
        "webhook-id",
        MockRequest(
            {
                "msgType": "detection.motion.detected",
                "deviceId": "SN1",
                "channelId": "0",
            }
        ),
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    assert response.status == 200
    assert len(events) == 1
    assert events[0].data["msg_type"] == "detection.motion.detected"


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_v2_property_report_updates_switch(
    hass: HomeAssistant,
) -> None:
    """V2 property report updates entities when capability_event is selected."""
    from unittest.mock import MagicMock

    from custom_components.imou_life.const import (
        PARAM_EVENT_PUSH_TYPES,
        imou_life_device_key,
    )
    from pyimouapi2.capability.catalog import CapabilitySet, PropertyCapability
    from pyimouapi2.const import PARAM_STATE, PARAM_V2_TARGET_ID
    from pyimouapi2.ha_device import ImouHaDevice, ImouHaDeviceManager
    from pyimouapi2.push import V2_PROPERTY_REPORT_MSG_TYPE

    events: list[Event] = []
    hass.bus.async_listen(EVENT_IMOU_EVENT, collect_into(events))
    runtime = setup_imou_runtime(
        hass,
        selected_devices=["SN1"],
        options={PARAM_EVENT_PUSH_TYPES: ["capability_event"]},
    )
    device = ImouHaDevice("SN1", "Cam", "Imou", "IPC", "1.0")
    device.set_channel_id("0")
    device.set_product_id(None)
    target = "privacy.cover.enabled"
    device.switches["close_camera"] = {
        PARAM_V2_TARGET_ID: target,
        PARAM_STATE: False,
    }
    device.set_capability_set(
        CapabilitySet(
            properties={target: PropertyCapability(target, "rw", "struct")},
            services=frozenset(),
            events=frozenset(),
        )
    )
    key = imou_life_device_key(device)
    runtime.coordinator.devices_by_key = {key: device}
    runtime.coordinator.devices = [device]
    runtime.coordinator.device_manager = ImouHaDeviceManager(MagicMock())

    with (
        patch(
            "custom_components.imou_life.webhook.async_maybe_decrypt_thumbnail",
            new_callable=AsyncMock,
        ) as mock_thumbnail,
        patch(
            "custom_components.imou_life.webhook.async_maybe_record_from_alarm",
            new_callable=AsyncMock,
        ) as mock_record,
        patch("custom_components.imou_life.webhook._async_publish_alarm") as mock_alarm,
    ):
        payload = {
            "msgType": V2_PROPERTY_REPORT_MSG_TYPE,
            "deviceId": "SN1",
            "channelId": 0,
            "properties": {target: {"enabled": 1}},
        }
        response = await async_handle_imou_webhook(
            hass, "webhook-id", MockRequest(payload)
        )
        await async_handle_imou_webhook(hass, "webhook-id", MockRequest(payload))
        await hass.async_block_till_done(wait_background_tasks=True)

    assert response.status == 200
    assert device.switches["close_camera"][PARAM_STATE] is True
    runtime.coordinator.async_update_listeners.assert_called_once()
    assert [event.data["msg_type"] for event in events] == [
        V2_PROPERTY_REPORT_MSG_TYPE,
        V2_PROPERTY_REPORT_MSG_TYPE,
    ]
    mock_thumbnail.assert_not_awaited()
    mock_alarm.assert_not_called()
    mock_record.assert_not_awaited()


@pytest.mark.usefixtures("enable_custom_integrations")
@pytest.mark.parametrize("capability_available", [True, False])
async def test_webhook_v2_property_report_fires_event_without_mutation(
    hass: HomeAssistant, capability_available: bool
) -> None:
    """Admission does not depend on capability metadata or a mapped property."""
    from custom_components.imou_life.const import (
        PARAM_EVENT_PUSH_TYPES,
        imou_life_device_key,
    )
    from pyimouapi2.capability.catalog import CapabilitySet, PropertyCapability
    from pyimouapi2.const import PARAM_REF, PARAM_STATE, PARAM_V2_TARGET_ID
    from pyimouapi2.ha_device import ImouHaDevice, ImouHaDeviceManager
    from pyimouapi2.push import V2_PROPERTY_REPORT_MSG_TYPE

    events: list[Event] = []
    hass.bus.async_listen(EVENT_IMOU_EVENT, collect_into(events))
    runtime = setup_imou_runtime(
        hass,
        selected_devices=["SN1"],
        options={PARAM_EVENT_PUSH_TYPES: ["capability_event"]},
    )
    device = ImouHaDevice("SN1", "Cam", "Imou", "IPC", "1.0")
    device.set_channel_id("0")
    device.set_product_id(None)
    device.switches["close_camera"] = {
        PARAM_REF: "unknown.property",
        PARAM_V2_TARGET_ID: "privacy.cover.enabled",
        PARAM_STATE: False,
    }
    if capability_available:
        device.set_capability_set(
            CapabilitySet(
                properties={
                    "privacy.cover.enabled": PropertyCapability(
                        "privacy.cover.enabled", "rw", "struct"
                    )
                },
                services=frozenset(),
                events=frozenset(),
            )
        )
    key = imou_life_device_key(device)
    runtime.coordinator.devices_by_key = {key: device}
    runtime.coordinator.devices = [device]
    runtime.coordinator.device_manager = ImouHaDeviceManager(MagicMock())

    response = await async_handle_imou_webhook(
        hass,
        "webhook-id",
        MockRequest(
            {
                "msgType": "  device.property.report  ",
                "deviceId": "SN1",
                "channelId": 0,
                "properties": {"unknown.property": 1},
            }
        ),
    )
    await hass.async_block_till_done(wait_background_tasks=True)

    assert response.status == 200
    assert len(events) == 1
    assert events[0].data["msg_type"] == V2_PROPERTY_REPORT_MSG_TYPE
    assert device.switches["close_camera"][PARAM_STATE] is False
    runtime.coordinator.async_update_listeners.assert_not_called()


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_v2_property_report_requires_subscription(
    hass: HomeAssistant,
) -> None:
    """Property reports are rejected before dispatch without the subscription."""
    from custom_components.imou_life.const import PARAM_EVENT_PUSH_TYPES
    from pyimouapi2.push import V2_PROPERTY_REPORT_MSG_TYPE

    events: list[Event] = []
    hass.bus.async_listen(EVENT_IMOU_EVENT, collect_into(events))
    setup_imou_runtime(
        hass,
        selected_devices=["SN1"],
        options={PARAM_EVENT_PUSH_TYPES: ["device_status"]},
    )

    response = await async_handle_imou_webhook(
        hass,
        "webhook-id",
        MockRequest(
            {
                "msgType": V2_PROPERTY_REPORT_MSG_TYPE,
                "deviceId": "SN1",
                "properties": {"privacy.cover.enabled": {"enabled": 1}},
            }
        ),
    )
    await hass.async_block_till_done(wait_background_tasks=True)

    assert response.status == 200
    assert events == []


@pytest.mark.usefixtures("enable_custom_integrations")
@pytest.mark.parametrize(
    ("include_properties", "properties"),
    [(False, None), (True, None), (True, []), (True, "invalid")],
    ids=["missing", "null", "list", "string"],
)
async def test_webhook_v2_property_report_rejects_invalid_properties_envelope(
    hass: HomeAssistant, include_properties: bool, properties: object
) -> None:
    """A property report requires a top-level properties object."""
    from custom_components.imou_life.const import PARAM_EVENT_PUSH_TYPES
    from pyimouapi2.push import V2_PROPERTY_REPORT_MSG_TYPE

    events: list[Event] = []
    hass.bus.async_listen(EVENT_IMOU_EVENT, collect_into(events))
    setup_imou_runtime(
        hass,
        selected_devices=["SN1"],
        options={PARAM_EVENT_PUSH_TYPES: ["capability_event"]},
    )
    payload: dict[str, object] = {
        "msgType": V2_PROPERTY_REPORT_MSG_TYPE,
        "deviceId": "SN1",
    }
    if include_properties:
        payload["properties"] = properties

    response = await async_handle_imou_webhook(hass, "webhook-id", MockRequest(payload))
    await hass.async_block_till_done(wait_background_tasks=True)

    assert response.status == 200
    assert events == []


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_v2_property_report_accepts_empty_properties_object(
    hass: HomeAssistant,
) -> None:
    """An empty properties object is a valid report with no entity mutation."""
    from custom_components.imou_life.const import PARAM_EVENT_PUSH_TYPES
    from pyimouapi2.push import V2_PROPERTY_REPORT_MSG_TYPE

    events: list[Event] = []
    hass.bus.async_listen(EVENT_IMOU_EVENT, collect_into(events))
    runtime = setup_imou_runtime(
        hass,
        selected_devices=["SN1"],
        options={PARAM_EVENT_PUSH_TYPES: ["capability_event"]},
    )

    with (
        patch(
            "custom_components.imou_life.webhook.async_maybe_decrypt_thumbnail",
            new_callable=AsyncMock,
        ) as mock_thumbnail,
        patch(
            "custom_components.imou_life.webhook.async_maybe_record_from_alarm",
            new_callable=AsyncMock,
        ) as mock_record,
        patch("custom_components.imou_life.webhook._async_publish_alarm") as mock_alarm,
    ):
        response = await async_handle_imou_webhook(
            hass,
            "webhook-id",
            MockRequest(
                {
                    "msgType": V2_PROPERTY_REPORT_MSG_TYPE,
                    "deviceId": "SN1",
                    "properties": {},
                }
            ),
        )
        await hass.async_block_till_done(wait_background_tasks=True)

    assert response.status == 200
    assert len(events) == 1
    runtime.coordinator.async_update_listeners.assert_not_called()
    mock_thumbnail.assert_not_awaited()
    mock_alarm.assert_not_called()
    mock_record.assert_not_awaited()


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_accepts_legacy_call_and_lock_pushes_and_drops_iot_event(
    hass: HomeAssistant,
) -> None:
    """Allowlisted legacy call/lock pushes fire alarms while iotEvent stays dropped."""
    from pyimouapi2.ha_device import ImouHaDevice

    events: list[Event] = []
    alarms: list[Event] = []
    hass.bus.async_listen(EVENT_IMOU_EVENT, collect_into(events))
    hass.bus.async_listen(EVENT_IMOU_ALARM, collect_into(alarms))

    runtime = setup_imou_runtime(
        hass,
        push_enabled=True,
        selected_devices=["BELL1", "LOCK1"],
        options={"event_push_types": ["capability_event"]},
    )
    bell = ImouHaDevice("BELL1", "Doorbell", "Imou", "VM118SHX", "1.0")
    bell.set_channel_id("0")
    lock = ImouHaDevice("LOCK1", "Front Lock", "Imou", "LC-V8i-Pro", "1.0")
    runtime.coordinator.devices = [bell, lock]
    runtime.coordinator.devices_by_key = {
        "BELL1_0": bell,
        "LOCK1_0": lock,
    }

    with (
        patch(
            "custom_components.imou_life.webhook.async_maybe_decrypt_thumbnail",
            new_callable=AsyncMock,
            return_value=None,
        ),
        patch(
            "custom_components.imou_life.webhook.async_maybe_record_from_alarm",
            new_callable=AsyncMock,
        ),
    ):
        for payload in (
            {
                "accessType": "IOT",
                "action": "call",
                "cid": 0,
                "desc": {"mode": "phone", "type": "CallBellEvent"},
                "did": "BELL1",
                "msgType": "callEvent",
            },
            {
                "msgType": "iotEvent",
                "did": "BELL1",
                "content": {"event": "309101"},
            },
            {
                "msgType": "unlock",
                "did": "LOCK1",
                "localTime": "2026-12-22T10:00:00",
            },
            {
                "msgType": "lock",
                "did": "LOCK1",
                "localTime": "2026-12-22T10:00:02",
            },
        ):
            response = await async_handle_imou_webhook(
                hass, "webhook-id", MockRequest(payload)
            )
            assert response.status == 200

    await hass.async_block_till_done(wait_background_tasks=True)
    assert [e.data["msg_type"] for e in events] == ["callEvent", "unlock", "lock"]
    assert [a.data["msg_type"] for a in alarms] == ["callEvent", "unlock", "lock"]
    assert runtime.push_unhandled_counts.get("type_not_accepted") == 1


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_deduplicates_v1_and_v2_call_and_lock_pushes(
    hass: HomeAssistant,
) -> None:
    """Equivalent v1/v2 call or lock pushes within 5s only dispatch once."""
    from pyimouapi2.ha_device import ImouHaDevice

    alarms: list[Event] = []
    hass.bus.async_listen(EVENT_IMOU_ALARM, collect_into(alarms))

    runtime = setup_imou_runtime(
        hass,
        push_enabled=True,
        selected_devices=["BELL1", "LOCK1"],
        options={"event_push_types": ["capability_event"]},
    )
    bell = ImouHaDevice("BELL1", "Doorbell", "Imou", "VM118SHX", "1.0")
    bell.set_channel_id("0")
    bell_ch1 = ImouHaDevice("BELL1", "Doorbell Ch1", "Imou", "VM118SHX", "1.0")
    bell_ch1.set_channel_id("1")
    lock = ImouHaDevice("LOCK1", "Front Lock", "Imou", "LC-V8i-Pro", "1.0")
    runtime.coordinator.devices = [bell, bell_ch1, lock]
    runtime.coordinator.devices_by_key = {
        "BELL1_0": bell,
        "BELL1_1": bell_ch1,
        "LOCK1_0": lock,
    }

    now = [100.0]
    with (
        patch(
            "custom_components.imou_life.webhook.time.monotonic",
            side_effect=lambda: now[0],
        ),
        patch(
            "custom_components.imou_life.webhook.async_maybe_decrypt_thumbnail",
            new_callable=AsyncMock,
            return_value=None,
        ),
        patch(
            "custom_components.imou_life.webhook.async_maybe_record_from_alarm",
            new_callable=AsyncMock,
        ),
    ):
        # Legacy callEvent then v2 call.session.called 1s later -> second dropped.
        await async_handle_imou_webhook(
            hass,
            "webhook-id",
            MockRequest({"msgType": "callEvent", "did": "BELL1", "cid": 0}),
        )
        now[0] = 101.0
        await async_handle_imou_webhook(
            hass,
            "webhook-id",
            MockRequest(
                {
                    "msgType": "call.session.called",
                    "deviceId": "BELL1",
                    "channelId": "0",
                }
            ),
        )
        # Different channel still fires.
        await async_handle_imou_webhook(
            hass,
            "webhook-id",
            MockRequest({"msgType": "callEvent", "did": "BELL1", "cid": 1}),
        )
        # Legacy unlock then v2 control.lock.unlockEvent 1s later -> second dropped.
        await async_handle_imou_webhook(
            hass,
            "webhook-id",
            MockRequest({"msgType": "unlock", "did": "LOCK1"}),
        )
        now[0] = 102.0
        await async_handle_imou_webhook(
            hass,
            "webhook-id",
            MockRequest(
                {"msgType": "control.lock.unlockEvent", "deviceId": "LOCK1", "cid": 0}
            ),
        )
        # After the 5s window expires, a new unlock fires again.
        now[0] = 108.0
        await async_handle_imou_webhook(
            hass,
            "webhook-id",
            MockRequest({"msgType": "unlock", "did": "LOCK1"}),
        )

    await hass.async_block_till_done(wait_background_tasks=True)
    assert [(a.data["device_id"], a.data["msg_type"]) for a in alarms] == [
        ("BELL1", "callEvent"),
        ("BELL1", "callEvent"),
        ("LOCK1", "unlock"),
        ("LOCK1", "unlock"),
    ]
    assert runtime.push_unhandled_counts.get("duplicate") == 2
