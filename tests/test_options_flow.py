"""Tests for Imou Life options flow."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
import voluptuous as vol
from custom_components.imou_life import config_flow
from custom_components.imou_life.config_flow import (
    SECTION_CAMERA_DEFAULTS,
    SECTION_EVENT_PUSH_NOTIFICATIONS,
)
from custom_components.imou_life.const import (
    CONF_HD,
    CONF_SD,
    DOMAIN,
    PARAM_ATTACH_DECRYPTED_THUMBNAIL,
    PARAM_DEFAULT_DEVICE_PASSWORD,
    PARAM_DEVICE_PASSWORDS,
    PARAM_DORMANT_WRITE_RETRY_WAIT,
    PARAM_DOWNLOAD_SNAP_WAIT_TIME,
    PARAM_ENABLE_EVENT_PUSH,
    PARAM_ENABLE_POLLING,
    PARAM_EVENT_PUSH_TYPES,
    PARAM_LIVE_RESOLUTION,
    PARAM_LOCAL_RECORD_DURATION,
    PARAM_NOTIFY_SERVICES,
    PARAM_SELECTED_DEVICES,
    PARAM_UPDATE_INTERVAL,
    PARAM_WEBHOOK_ID,
    PARAM_WEBHOOK_URL,
)
from homeassistant.core import ServiceCall
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.selector import (
    SelectSelector,
    SelectSelectorMode,
)
from pyimouapi2.exceptions import RequestFailedException
from pytest_homeassistant_custom_component.common import MockConfigEntry

from . import USER_INPUT


def _notify_selector_options(form_schema) -> list[str]:
    """Return the notify_services SelectSelector option values."""
    section_marker = form_schema.schema[SECTION_EVENT_PUSH_NOTIFICATIONS]
    for key, validator in section_marker.schema.schema.items():
        if getattr(key, "schema", None) == PARAM_NOTIFY_SERVICES:
            assert isinstance(validator, SelectSelector)
            assert validator.config["multiple"] is True
            assert validator.config["mode"] == SelectSelectorMode.DROPDOWN
            values: list[str] = []
            for item in validator.config["options"]:
                if isinstance(item, dict):
                    assert item["label"] == item["value"]
                    values.append(item["value"])
                else:
                    values.append(item)
            return values
    raise AssertionError("notify_services selector missing")


async def _register_notify(hass, name: str) -> None:
    async def _handler(_call: ServiceCall) -> None:
        return None

    hass.services.async_register("notify", name, _handler)


def _event_push_input(**overrides) -> dict:
    """Required alarm-page fields; optional overrides for top-level keys."""
    payload = {
        PARAM_ENABLE_EVENT_PUSH: False,
        PARAM_EVENT_PUSH_TYPES: ["capability_event", "device_status"],
        SECTION_EVENT_PUSH_NOTIFICATIONS: {
            PARAM_NOTIFY_SERVICES: [],
        },
    }
    for key in (PARAM_ENABLE_EVENT_PUSH, PARAM_WEBHOOK_URL, PARAM_EVENT_PUSH_TYPES):
        if key in overrides:
            payload[key] = overrides.pop(key)
    payload.update(overrides)
    return payload


async def _open_poll_devices(hass, flow_id):
    """Open polling settings, which include the device list."""
    result = await hass.config_entries.options.async_configure(
        flow_id, {"next_step_id": "general_settings"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "general_settings"
    return result


def _assert_returned_to_menu(result) -> None:
    """A page that saved successfully hands control back to the options menu."""
    assert result["type"] is FlowResultType.MENU
    assert result["step_id"] == "init"


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_options_flow_init_shows_menu(hass) -> None:
    """Options init is a menu to pick which settings to edit."""
    entry = MockConfigEntry(domain=DOMAIN, data=USER_INPUT, options={})
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.MENU
    assert result["step_id"] == "init"
    assert set(result["menu_options"]) == {
        "general_settings",
        "event_push",
        "bind_device",
        "finish",
    }
    placeholders = result.get("description_placeholders") or {}
    assert "native_hint" not in placeholders
    # The menu summarises what is on, so no page has to be opened to check.
    assert placeholders["push_state"] == "off"
    assert "decrypt_state" not in placeholders
    assert placeholders["polling_state"] == "on, all devices"
    assert "device_state" not in placeholders


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_options_menu_shows_selected_device_count(hass) -> None:
    """Polling-on with a whitelist shows how many devices are polled."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=USER_INPUT,
        options={
            PARAM_ENABLE_POLLING: True,
            PARAM_SELECTED_DEVICES: ["SN1", "SN2"],
        },
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    placeholders = result.get("description_placeholders") or {}
    assert placeholders["polling_state"] == "on, 2 devices"


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_options_menu_shows_no_devices_when_whitelist_empty(hass) -> None:
    """Polling-on with an empty whitelist is spelled out in the summary."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=USER_INPUT,
        options={
            PARAM_ENABLE_POLLING: True,
            PARAM_SELECTED_DEVICES: [],
        },
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    placeholders = result.get("description_placeholders") or {}
    assert placeholders["polling_state"] == "on, no devices selected"


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_options_menu_hides_device_count_when_polling_is_off(hass) -> None:
    """Polling-off must not still show a selected-device count."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=USER_INPUT,
        options={
            PARAM_ENABLE_POLLING: False,
            PARAM_SELECTED_DEVICES: ["SN1", "SN2"],
        },
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    placeholders = result.get("description_placeholders") or {}
    assert placeholders["polling_state"] == "off"
    assert "device_state" not in placeholders


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_options_finish_closes_the_dialog(hass) -> None:
    """Done is the only exit now that each page returns to the menu."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=USER_INPUT,
        options={PARAM_UPDATE_INTERVAL: 60},
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "finish"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][PARAM_UPDATE_INTERVAL] == 60


def _schema_suggested(schema: vol.Schema, field: str) -> object:
    """Return suggested_value for a voluptuous schema field."""
    for key in schema.schema:
        if getattr(key, "schema", key) == field:
            return (key.description or {}).get("suggested_value")
    return None


def _schema_field_names(schema: vol.Schema) -> set[object]:
    """Return schema marker names."""
    return {getattr(key, "schema", key) for key in schema.schema}


@pytest.mark.usefixtures("enable_custom_integrations", "imou_config_flow")
async def test_options_general_settings_saves_without_devices(hass) -> None:
    """Editing general settings alone must not require the devices steps."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=USER_INPUT,
        options={
            PARAM_ENABLE_EVENT_PUSH: True,
            PARAM_SELECTED_DEVICES: ["device_1"],
            PARAM_UPDATE_INTERVAL: 60,
        },
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"next_step_id": "general_settings"},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "general_settings"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            PARAM_ENABLE_POLLING: True,
            PARAM_UPDATE_INTERVAL: 120,
            SECTION_CAMERA_DEFAULTS: {
                PARAM_DOWNLOAD_SNAP_WAIT_TIME: 3,
                PARAM_DORMANT_WRITE_RETRY_WAIT: 12,
                PARAM_LIVE_RESOLUTION: CONF_HD,
            },
        },
    )
    _assert_returned_to_menu(result)
    assert entry.options[PARAM_UPDATE_INTERVAL] == 120
    assert entry.options[PARAM_DORMANT_WRITE_RETRY_WAIT] == 12
    assert entry.options[PARAM_ENABLE_EVENT_PUSH] is True
    assert entry.options[PARAM_SELECTED_DEVICES] == ["device_1"]


@pytest.mark.usefixtures("enable_custom_integrations", "imou_config_flow")
async def test_options_general_omitting_camera_defaults_keeps_stored(hass) -> None:
    """Collapsed camera defaults omitted on submit must keep saved values."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=USER_INPUT,
        options={
            PARAM_LIVE_RESOLUTION: CONF_SD,
            PARAM_DORMANT_WRITE_RETRY_WAIT: 20,
        },
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"next_step_id": "general_settings"},
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            PARAM_ENABLE_POLLING: True,
            PARAM_UPDATE_INTERVAL: 180,
        },
    )
    _assert_returned_to_menu(result)
    assert entry.options[PARAM_UPDATE_INTERVAL] == 180
    assert entry.options[PARAM_LIVE_RESOLUTION] == CONF_SD
    assert entry.options[PARAM_DORMANT_WRITE_RETRY_WAIT] == 20


@pytest.mark.usefixtures("enable_custom_integrations", "imou_config_flow_with_devices")
async def test_options_event_push_saves_record_duration(hass) -> None:
    """Clip length is edited on Alarm push and notifications."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=USER_INPUT,
        options={
            PARAM_ENABLE_EVENT_PUSH: True,
            PARAM_SELECTED_DEVICES: ["device_1"],
        },
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"next_step_id": "event_push"},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "event_push"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        _event_push_input(
            **{
                PARAM_ENABLE_EVENT_PUSH: True,
                PARAM_WEBHOOK_URL: "https://example.test/hook",
                PARAM_LOCAL_RECORD_DURATION: 45,
            }
        ),
    )

    _assert_returned_to_menu(result)
    assert entry.options[PARAM_LOCAL_RECORD_DURATION] == 45
    assert entry.options[PARAM_ENABLE_EVENT_PUSH] is True
    assert entry.options[PARAM_SELECTED_DEVICES] == ["device_1"]


@pytest.mark.usefixtures("enable_custom_integrations", "imou_config_flow_with_devices")
async def test_options_flow_event_push_step_shows_all_sections(hass) -> None:
    """Event push step shows the callback, the subscriptions, and notify targets."""
    entry = MockConfigEntry(domain=DOMAIN, data=USER_INPUT, options={})
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"next_step_id": "event_push"},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "event_push"
    schema = result.get("data_schema") or result.get("schema")
    assert schema is not None
    schema_keys = [getattr(key, "schema", key) for key in schema.schema]
    assert schema_keys == [
        PARAM_ENABLE_EVENT_PUSH,
        PARAM_WEBHOOK_URL,
        PARAM_EVENT_PUSH_TYPES,
        PARAM_LOCAL_RECORD_DURATION,
        SECTION_EVENT_PUSH_NOTIFICATIONS,
    ]
    notifications = schema.schema[SECTION_EVENT_PUSH_NOTIFICATIONS]
    assert notifications.options.get("collapsed") is False
    placeholders = result["description_placeholders"]
    assert placeholders["suggested_url"]


@pytest.mark.usefixtures("enable_custom_integrations", "imou_config_flow_with_devices")
async def test_options_flow_event_push_step_when_enabled(hass) -> None:
    """Event push step keeps subscription defaults when push is already enabled."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=USER_INPUT,
        options={PARAM_ENABLE_EVENT_PUSH: True},
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"next_step_id": "event_push"},
    )
    schema = result.get("data_schema") or result.get("schema")
    assert schema is not None
    assert PARAM_EVENT_PUSH_TYPES in schema.schema


@pytest.mark.usefixtures("enable_custom_integrations", "imou_config_flow_with_devices")
async def test_options_flow_event_push_flattens_sections(hass) -> None:
    """Section-based event push input is stored as flat options."""
    entry = MockConfigEntry(domain=DOMAIN, data=USER_INPUT, options={})
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"next_step_id": "event_push"},
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        _event_push_input(
            **{
                PARAM_ENABLE_EVENT_PUSH: True,
                PARAM_WEBHOOK_URL: "https://example.test/hook",
            }
        ),
    )
    _assert_returned_to_menu(result)
    assert entry.options[PARAM_ENABLE_EVENT_PUSH] is True
    assert entry.options[PARAM_WEBHOOK_URL] == "https://example.test/hook"
    assert entry.options[PARAM_EVENT_PUSH_TYPES] == [
        "capability_event",
        "device_status",
    ]


@pytest.mark.usefixtures("enable_custom_integrations", "imou_config_flow_with_devices")
async def test_options_event_push_saves_notify_services_as_list(hass) -> None:
    """Alarm notify picker stores selected notify.* services as a list."""
    await _register_notify(hass, "mobile_app_phone")
    entry = MockConfigEntry(domain=DOMAIN, data=USER_INPUT, options={})
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "event_push"}
    )
    assert "notify.mobile_app_phone" in _notify_selector_options(
        result.get("data_schema") or result.get("schema")
    )

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        _event_push_input(
            **{
                PARAM_WEBHOOK_URL: "",
                SECTION_EVENT_PUSH_NOTIFICATIONS: {
                    PARAM_NOTIFY_SERVICES: ["notify.mobile_app_phone"],
                },
            }
        ),
    )
    _assert_returned_to_menu(result)
    assert entry.options[PARAM_NOTIFY_SERVICES] == ["notify.mobile_app_phone"]


@pytest.mark.usefixtures("enable_custom_integrations", "imou_config_flow_with_devices")
async def test_saved_notify_targets_are_not_replaced_with_every_app(hass) -> None:
    """A saved target list stays put, including web-only."""
    await _register_notify(hass, "mobile_app_phone")
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=USER_INPUT,
        options={PARAM_NOTIFY_SERVICES: ["notify.persistent_notification"]},
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "event_push"}
    )
    schema = result.get("data_schema") or result.get("schema")
    section = schema.schema[SECTION_EVENT_PUSH_NOTIFICATIONS].schema
    assert _schema_suggested(section, PARAM_NOTIFY_SERVICES) == [
        "notify.persistent_notification"
    ]


@pytest.mark.usefixtures("enable_custom_integrations", "imou_config_flow_with_devices")
async def test_options_event_push_migrates_comma_notify_string(hass) -> None:
    """Opening and saving converts a legacy comma-separated string to a list."""
    await _register_notify(hass, "mobile_app_phone")
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=USER_INPUT,
        options={
            PARAM_NOTIFY_SERVICES: "notify.mobile_app_phone, qiyewechat.send",
        },
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "event_push"}
    )
    options = _notify_selector_options(
        result.get("data_schema") or result.get("schema")
    )
    assert "notify.mobile_app_phone" in options
    assert "qiyewechat.send" in options

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        _event_push_input(
            **{
                PARAM_WEBHOOK_URL: "",
                SECTION_EVENT_PUSH_NOTIFICATIONS: {
                    PARAM_NOTIFY_SERVICES: [
                        "notify.mobile_app_phone",
                        "qiyewechat.send",
                    ],
                },
            }
        ),
    )
    _assert_returned_to_menu(result)
    assert entry.options[PARAM_NOTIFY_SERVICES] == [
        "notify.mobile_app_phone",
        "qiyewechat.send",
    ]


@pytest.mark.usefixtures("enable_custom_integrations", "imou_config_flow_with_devices")
async def test_options_event_push_keeps_custom_webhook_url(hass) -> None:
    """Expanded callback saves the custom URL shown on the form."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=USER_INPUT,
        options={PARAM_WEBHOOK_URL: "https://example.test/kept"},
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "event_push"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        _event_push_input(
            **{
                PARAM_WEBHOOK_URL: "https://example.test/kept",
            }
        ),
    )
    _assert_returned_to_menu(result)
    assert entry.options[PARAM_WEBHOOK_URL] == "https://example.test/kept"


@pytest.mark.usefixtures("enable_custom_integrations", "imou_config_flow_with_devices")
async def test_options_event_push_preserves_decrypt_settings(hass) -> None:
    """Saving event push must not disturb anything the decrypt page owns."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=USER_INPUT,
        options={
            PARAM_DEVICE_PASSWORDS: {"SN1": "x"},
            PARAM_ATTACH_DECRYPTED_THUMBNAIL: True,
            PARAM_DEFAULT_DEVICE_PASSWORD: "secret-pw",
        },
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "event_push"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        _event_push_input(**{PARAM_WEBHOOK_URL: ""}),
    )
    _assert_returned_to_menu(result)
    assert entry.options[PARAM_DEVICE_PASSWORDS] == {"SN1": "x"}
    assert entry.options[PARAM_ATTACH_DECRYPTED_THUMBNAIL] is True
    assert entry.options[PARAM_DEFAULT_DEVICE_PASSWORD] == "secret-pw"


@pytest.mark.usefixtures("enable_custom_integrations", "imou_config_flow_with_devices")
async def test_options_event_push_preserves_general_and_devices(hass) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=USER_INPUT,
        options={
            PARAM_UPDATE_INTERVAL: 90,
            PARAM_SELECTED_DEVICES: ["device_1"],
        },
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "event_push"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        _event_push_input(
            **{
                PARAM_ENABLE_EVENT_PUSH: True,
                PARAM_WEBHOOK_URL: "https://example.test/hook",
            }
        ),
    )
    _assert_returned_to_menu(result)
    assert entry.options[PARAM_ENABLE_EVENT_PUSH] is True
    assert entry.options[PARAM_WEBHOOK_URL] == "https://example.test/hook"
    assert entry.options[PARAM_UPDATE_INTERVAL] == 90
    assert entry.options[PARAM_SELECTED_DEVICES] == ["device_1"]


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_options_event_push_callback_failure_stays_on_form(
    hass, imou_config_flow_with_devices
) -> None:
    """A failed setMessageCallback must not save as success with no error."""
    client = imou_config_flow_with_devices.return_value
    client.async_set_message_callback = AsyncMock(
        side_effect=RequestFailedException("OP1013 quota exceeded")
    )
    entry = MockConfigEntry(domain=DOMAIN, data=USER_INPUT, options={})
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "event_push"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        _event_push_input(
            **{
                PARAM_ENABLE_EVENT_PUSH: True,
                PARAM_WEBHOOK_URL: "https://example.test/hook",
            }
        ),
    )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "event_push"
    assert result["errors"] == {"base": "callback_failed"}
    assert "OP1013" in result["description_placeholders"]["error"]
    assert entry.options.get(PARAM_ENABLE_EVENT_PUSH) is not True
    client.async_set_message_callback.assert_awaited_once()


@pytest.mark.usefixtures("enable_custom_integrations", "imou_config_flow_with_devices")
async def test_options_event_push_requires_callback_url_when_enabled(hass) -> None:
    """Enabling event push with a blank callback URL must stay on the form."""
    entry = MockConfigEntry(domain=DOMAIN, data=USER_INPUT, options={})
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "event_push"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        _event_push_input(
            **{
                PARAM_ENABLE_EVENT_PUSH: True,
                PARAM_WEBHOOK_URL: "",
            }
        ),
    )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "event_push"
    assert result["errors"] == {PARAM_WEBHOOK_URL: "callback_url_missing"}
    assert entry.options.get(PARAM_ENABLE_EVENT_PUSH) is not True


@pytest.mark.usefixtures("enable_custom_integrations", "imou_config_flow")
async def test_options_event_push_prefills_generated_callback_url(
    hass,
) -> None:
    """The generated address lands in the field, not just in the description.

    Turning push on with an empty field only ever produced a validation error
    the user had to fix by copying the address out of the text above it.
    """
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={**USER_INPUT, PARAM_WEBHOOK_ID: "hook-id"},
        options={},
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    with patch(
        "custom_components.imou_life.config_flow.webhook.async_generate_url",
        return_value="http://192.168.1.2:8123/api/webhook/hook-id",
    ):
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"next_step_id": "event_push"}
        )

    assert result["description_placeholders"]["suggested_url"] == (
        "http://192.168.1.2:8123/api/webhook/hook-id"
    )
    schema = result.get("data_schema") or result.get("schema")
    assert _schema_suggested(schema, PARAM_WEBHOOK_URL) == (
        "http://192.168.1.2:8123/api/webhook/hook-id"
    )


@pytest.mark.parametrize(
    ("url", "public"),
    [
        ("https://ha.example.com/api/webhook/x", True),
        ("http://8.8.8.8:8123/api/webhook/x", True),
        # RFC 5737 documentation space is not routable either.
        ("http://203.0.113.9:8123/api/webhook/x", False),
        # get_url falls back to the internal address without saying so, and
        # these are exactly what that fallback produces.
        ("http://192.168.1.2:8123/api/webhook/x", False),
        ("http://10.0.0.4:8123/api/webhook/x", False),
        ("http://172.16.3.4:8123/api/webhook/x", False),
        ("http://127.0.0.1:8123/api/webhook/x", False),
        ("http://[::1]:8123/api/webhook/x", False),
        ("http://169.254.7.7:8123/api/webhook/x", False),
        ("http://localhost:8123/api/webhook/x", False),
        ("http://homeassistant.local:8123/api/webhook/x", False),
        ("http://ha.lan:8123/api/webhook/x", False),
        # A bare hostname only resolves on the LAN.
        ("http://homeassistant:8123/api/webhook/x", False),
        ("", False),
    ],
)
def test_looks_publicly_reachable(url: str, public: bool) -> None:
    """The Imou cloud POSTs from the internet, so LAN addresses never work."""
    assert config_flow._looks_publicly_reachable(url) is public


@pytest.mark.usefixtures("enable_custom_integrations", "imou_config_flow")
async def test_options_event_push_flags_a_lan_callback_url(hass) -> None:
    """A LAN callback address must be called out, not silently offered."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={**USER_INPUT, PARAM_WEBHOOK_ID: "hook-id"},
        options={},
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    with patch(
        "custom_components.imou_life.config_flow.webhook.async_generate_url",
        return_value="http://192.168.1.2:8123/api/webhook/hook-id",
    ):
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"next_step_id": "event_push"}
        )

    assert "local network" in result["description_placeholders"]["lan_hint"]


@pytest.mark.usefixtures("enable_custom_integrations", "imou_config_flow")
async def test_options_event_push_does_not_flag_a_public_callback_url(hass) -> None:
    """A properly exposed instance must not be nagged."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={**USER_INPUT, PARAM_WEBHOOK_ID: "hook-id"},
        options={PARAM_WEBHOOK_URL: "https://ha.example.com/api/webhook/hook-id"},
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "event_push"}
    )

    assert result["description_placeholders"]["lan_hint"] == ""


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_event_push_save_merges_the_open_snapshot(
    hass, imou_config_flow_with_devices
) -> None:
    """Save keeps unrelated account flags (alarm, iot) and applies the two HA flags."""
    client = imou_config_flow_with_devices.return_value
    client.async_get_message_callback = AsyncMock(
        return_value={
            "callbackFlag": "alarm,iot",
            "callbackUrl": "https://cloud.example/hook",
        }
    )
    client.async_set_message_callback = AsyncMock()

    entry = MockConfigEntry(
        domain=DOMAIN,
        data=USER_INPUT,
        options={PARAM_ENABLE_EVENT_PUSH: False},
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "event_push"}
    )
    assert result["type"] is FlowResultType.FORM
    assert client.async_get_message_callback.await_count == 1

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        _event_push_input(
            **{
                PARAM_ENABLE_EVENT_PUSH: True,
                PARAM_WEBHOOK_URL: "https://example.test/hook",
                PARAM_EVENT_PUSH_TYPES: ["capability_event", "device_status"],
            }
        ),
    )
    _assert_returned_to_menu(result)
    assert client.async_get_message_callback.await_count == 1
    client.async_set_message_callback.assert_awaited_once_with(
        status="on",
        callback_url="https://example.test/hook",
        callback_flag=["alarm", "capabilityEvent", "deviceStatus", "iot"],
        base_push="1",
    )
    assert entry.options[PARAM_EVENT_PUSH_TYPES] == [
        "capability_event",
        "device_status",
    ]


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_event_push_save_off_keeps_unrelated_flags(
    hass, imou_config_flow_with_devices
) -> None:
    """Disabling push strips only the two HA flags and stays on if other flags exist."""
    client = imou_config_flow_with_devices.return_value
    client.async_get_message_callback = AsyncMock(
        return_value={
            "callbackFlag": "alarm,deviceStatus",
            "callbackUrl": "https://cloud.example/hook",
        }
    )
    client.async_set_message_callback = AsyncMock()

    entry = MockConfigEntry(
        domain=DOMAIN,
        data=USER_INPUT,
        options={PARAM_ENABLE_EVENT_PUSH: True},
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "event_push"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        _event_push_input(**{PARAM_ENABLE_EVENT_PUSH: False}),
    )
    _assert_returned_to_menu(result)
    client.async_set_message_callback.assert_awaited_once_with(
        status="on",
        callback_url="https://cloud.example/hook",
        callback_flag=["alarm"],
        base_push="1",
    )


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_event_push_save_off_turns_off_when_no_flags_remain(
    hass, imou_config_flow_with_devices
) -> None:
    """Disabling push turns callback off when only HA flags existed."""
    client = imou_config_flow_with_devices.return_value
    client.async_get_message_callback = AsyncMock(
        return_value={
            "callbackFlag": "capabilityEvent,deviceStatus",
            "callbackUrl": "https://cloud.example/hook",
        }
    )
    client.async_set_message_callback = AsyncMock()

    entry = MockConfigEntry(
        domain=DOMAIN,
        data=USER_INPUT,
        options={PARAM_ENABLE_EVENT_PUSH: True},
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "event_push"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        _event_push_input(**{PARAM_ENABLE_EVENT_PUSH: False}),
    )
    _assert_returned_to_menu(result)
    client.async_set_message_callback.assert_awaited_once_with(
        status="off",
        base_push="1",
    )


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_event_push_save_on_adds_companion_alarm_and_off_removes_it(
    hass, imou_config_flow_with_devices
) -> None:
    """Enabling capability_event adds companion alarm and disabling removes it."""
    client = imou_config_flow_with_devices.return_value
    client.async_get_message_callback = AsyncMock(
        return_value={"callbackFlag": "", "callbackUrl": ""}
    )
    client.async_set_message_callback = AsyncMock()

    entry = MockConfigEntry(domain=DOMAIN, data=USER_INPUT, options={})
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "event_push"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        _event_push_input(
            **{
                PARAM_ENABLE_EVENT_PUSH: True,
                PARAM_WEBHOOK_URL: "https://example.test/hook",
                PARAM_EVENT_PUSH_TYPES: ["capability_event"],
            }
        ),
    )
    _assert_returned_to_menu(result)
    client.async_set_message_callback.assert_awaited_once_with(
        status="on",
        callback_url="https://example.test/hook",
        callback_flag=["alarm", "capabilityEvent"],
        base_push="1",
    )
    assert entry.options["compat_alarm_flag_added"] is True

    # Now disable event push: the HA-added alarm flag is cleaned up too.
    client.async_get_message_callback = AsyncMock(
        return_value={
            "callbackFlag": "alarm,capabilityEvent",
            "callbackUrl": "https://example.test/hook",
        }
    )
    client.async_set_message_callback.reset_mock()
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "event_push"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        _event_push_input(**{PARAM_ENABLE_EVENT_PUSH: False}),
    )
    _assert_returned_to_menu(result)
    client.async_set_message_callback.assert_awaited_once_with(
        status="off",
        base_push="1",
    )
    assert entry.options["compat_alarm_flag_added"] is False


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_event_push_save_fails_if_open_snapshot_failed(
    hass, imou_config_flow_with_devices
) -> None:
    """If getMessageCallback failed on form open, submit refuses to overwrite."""
    client = imou_config_flow_with_devices.return_value
    client.async_get_message_callback = AsyncMock(
        side_effect=RequestFailedException("network down")
    )
    client.async_set_message_callback = AsyncMock()

    entry = MockConfigEntry(domain=DOMAIN, data=USER_INPUT, options={})
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "event_push"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        _event_push_input(
            **{
                PARAM_ENABLE_EVENT_PUSH: True,
                PARAM_WEBHOOK_URL: "https://example.test/hook",
            }
        ),
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"]["base"] == "callback_failed"
    client.async_set_message_callback.assert_not_awaited()


@pytest.mark.usefixtures("enable_custom_integrations", "imou_config_flow")
async def test_options_event_push_prefers_the_stored_callback_url(hass) -> None:
    """A saved address the user edited must win over the generated one."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={**USER_INPUT, PARAM_WEBHOOK_ID: "hook-id"},
        options={PARAM_WEBHOOK_URL: "https://public.example/api/webhook/hook-id"},
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    with patch(
        "custom_components.imou_life.config_flow.webhook.async_generate_url",
        return_value="http://192.168.1.2:8123/api/webhook/hook-id",
    ):
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"next_step_id": "event_push"}
        )

    schema = result.get("data_schema") or result.get("schema")
    assert _schema_suggested(schema, PARAM_WEBHOOK_URL) == (
        "https://public.example/api/webhook/hook-id"
    )


@pytest.mark.usefixtures("enable_custom_integrations", "imou_config_flow_with_devices")
async def test_options_select_poll_submits_and_saves(hass) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=USER_INPUT,
        options={PARAM_UPDATE_INTERVAL: 60},
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await _open_poll_devices(hass, result["flow_id"])

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            PARAM_ENABLE_POLLING: True,
            PARAM_UPDATE_INTERVAL: 60,
            PARAM_SELECTED_DEVICES: ["device_1"],
        },
    )
    _assert_returned_to_menu(result)
    assert entry.options[PARAM_SELECTED_DEVICES] == ["device_1"]
    assert entry.options[PARAM_UPDATE_INTERVAL] == 60


@pytest.mark.usefixtures("enable_custom_integrations", "imou_config_flow_with_devices")
async def test_saving_polling_with_every_device_checked_keeps_future_devices(
    hass,
) -> None:
    """Checking every device on an unfiltered account must not freeze that list."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=USER_INPUT,
        options={PARAM_UPDATE_INTERVAL: 60},
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await _open_poll_devices(hass, result["flow_id"])
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            PARAM_ENABLE_POLLING: True,
            PARAM_UPDATE_INTERVAL: 90,
            PARAM_SELECTED_DEVICES: ["device_1", "device_2"],
        },
    )
    _assert_returned_to_menu(result)
    assert entry.options[PARAM_UPDATE_INTERVAL] == 90
    assert PARAM_SELECTED_DEVICES not in entry.options


@pytest.mark.usefixtures("enable_custom_integrations", "imou_config_flow_with_devices")
async def test_unchecking_a_device_saves_the_remaining_list(hass) -> None:
    """Leaving a device unchecked is a real filter and is stored."""
    entry = MockConfigEntry(domain=DOMAIN, data=USER_INPUT, options={})
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await _open_poll_devices(hass, result["flow_id"])
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            PARAM_ENABLE_POLLING: True,
            PARAM_UPDATE_INTERVAL: 60,
            PARAM_SELECTED_DEVICES: ["device_1"],
        },
    )
    _assert_returned_to_menu(result)
    assert entry.options[PARAM_SELECTED_DEVICES] == ["device_1"]


@pytest.mark.usefixtures("enable_custom_integrations", "imou_config_flow")
async def test_options_devices_empty_stays_on_polling_page(hass) -> None:
    """An empty account still opens polling settings, without a device list."""
    entry = MockConfigEntry(domain=DOMAIN, data=USER_INPUT, options={})
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"next_step_id": "general_settings"},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "general_settings"
    assert PARAM_SELECTED_DEVICES not in _schema_field_names(result["data_schema"])


@pytest.mark.usefixtures("enable_custom_integrations", "imou_config_flow")
async def test_options_finish_without_bind_saves_options(hass) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=USER_INPUT,
        options={
            PARAM_UPDATE_INTERVAL: 120,
            PARAM_ENABLE_EVENT_PUSH: False,
        },
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"next_step_id": "general_settings"},
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {PARAM_ENABLE_POLLING: True, PARAM_UPDATE_INTERVAL: 120},
    )
    _assert_returned_to_menu(result)
    assert entry.options[PARAM_UPDATE_INTERVAL] == 120
    assert entry.options[PARAM_ENABLE_EVENT_PUSH] is False
    assert PARAM_SELECTED_DEVICES not in entry.options


@pytest.mark.usefixtures("enable_custom_integrations", "imou_config_flow")
async def test_saving_with_no_devices_keeps_a_stale_selection(hass) -> None:
    """An empty account list does not wipe a selection the page could not show."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=USER_INPUT,
        options={PARAM_SELECTED_DEVICES: ["device_1"]},
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "general_settings"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {PARAM_ENABLE_POLLING: True, PARAM_UPDATE_INTERVAL: 120},
    )
    _assert_returned_to_menu(result)
    assert entry.options[PARAM_SELECTED_DEVICES] == ["device_1"]


@pytest.mark.usefixtures("enable_custom_integrations", "imou_config_flow")
async def test_saving_with_no_devices_keeps_selection_stored_in_data(hass) -> None:
    """Saving polling settings without a device list leaves the setup whitelist."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={**USER_INPUT, PARAM_SELECTED_DEVICES: ["device_1"]},
        options={},
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "general_settings"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {PARAM_ENABLE_POLLING: True, PARAM_UPDATE_INTERVAL: 120},
    )
    _assert_returned_to_menu(result)
    assert entry.data[PARAM_SELECTED_DEVICES] == ["device_1"]


@pytest.mark.usefixtures("enable_custom_integrations", "imou_config_flow")
async def test_unreachable_cloud_still_lets_the_other_options_be_saved(hass) -> None:
    """Unreachable cloud in Devices must still allow save without devices.

    Listing failure must not trap the user; existing general options stay intact
    when they choose save without fetching the device list.
    """
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=USER_INPUT,
        options={
            PARAM_UPDATE_INTERVAL: 120,
            PARAM_SELECTED_DEVICES: ["device_1"],
        },
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    with patch(
        "custom_components.imou_life.config_flow.async_build_device_map",
        AsyncMock(side_effect=RequestFailedException("cloud down")),
    ):
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"next_step_id": "general_settings"}
        )
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "general_settings"
        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            {PARAM_ENABLE_POLLING: True, PARAM_UPDATE_INTERVAL: 180},
        )

    _assert_returned_to_menu(result)
    assert entry.options[PARAM_UPDATE_INTERVAL] == 180
    # Nothing was learned about the account, so the selection is left as it was.
    assert entry.options[PARAM_SELECTED_DEVICES] == ["device_1"]


@pytest.mark.usefixtures("enable_custom_integrations", "imou_config_flow_with_devices")
async def test_retrying_after_an_unreachable_cloud_reaches_the_devices(hass) -> None:
    """The retry option has to actually go back and list the account."""
    entry = MockConfigEntry(domain=DOMAIN, data=USER_INPUT, options={})
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    with patch(
        "custom_components.imou_life.config_flow.async_build_device_map",
        AsyncMock(side_effect=RequestFailedException("cloud down")),
    ):
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"next_step_id": "general_settings"}
        )
    assert result["step_id"] == "general_settings"
    assert PARAM_SELECTED_DEVICES not in _schema_field_names(result["data_schema"])

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {PARAM_ENABLE_POLLING: True, PARAM_UPDATE_INTERVAL: 120},
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "general_settings"}
    )
    assert result["type"] is FlowResultType.FORM
    assert PARAM_SELECTED_DEVICES in _schema_field_names(result["data_schema"])


@pytest.mark.usefixtures("enable_custom_integrations", "imou_config_flow_with_devices")
async def test_options_bind_from_devices_form(hass) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=USER_INPUT,
        options={PARAM_SELECTED_DEVICES: ["device_1"]},
    )
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "bind_device"}
    )
    assert result["step_id"] == "bind_device"
    with (
        patch(
            "custom_components.imou_life.config_flow.ImouDeviceManager",
        ) as mock_mgr_cls,
        patch(
            "custom_components.imou_life.config_flow.async_build_device_map",
            AsyncMock(
                return_value={
                    "device_1": "Front Door (IPC) [Online]",
                    "SN001": "Camera SN001 [Online]",
                }
            ),
        ),
    ):
        mock_mgr_cls.return_value.async_bind_device = AsyncMock()
        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            user_input={"device_id": "SN001", "code": "123456"},
        )
    _assert_returned_to_menu(result)
    assert entry.options[PARAM_SELECTED_DEVICES] == ["device_1", "SN001"]


@pytest.mark.usefixtures("enable_custom_integrations", "imou_config_flow")
async def test_options_bind_device_success_merges_selection(hass) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data=USER_INPUT, options={})
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "bind_device"}
    )
    assert result["step_id"] == "bind_device"
    with (
        patch(
            "custom_components.imou_life.config_flow.ImouDeviceManager",
        ) as mock_mgr_cls,
        patch(
            "custom_components.imou_life.config_flow.async_build_device_map",
            AsyncMock(return_value={"SN001": "Camera SN001 [Online]"}),
        ),
    ):
        mock_mgr_cls.return_value.async_bind_device = AsyncMock()
        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            user_input={"device_id": "SN001", "code": "123456"},
        )
    _assert_returned_to_menu(result)
    # Binding from Devices records the new device for polling.
    assert entry.options[PARAM_SELECTED_DEVICES] == ["SN001"]


@pytest.mark.usefixtures("enable_custom_integrations", "imou_config_flow")
async def test_options_bind_device_failure_stays_on_form(hass) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data=USER_INPUT, options={})
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"next_step_id": "bind_device"},
    )
    with patch(
        "custom_components.imou_life.config_flow.ImouDeviceManager",
    ) as mock_mgr_cls:
        mock_mgr_cls.return_value.async_bind_device = AsyncMock(
            side_effect=RequestFailedException("OP1009:device already bound")
        )
        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            user_input={"device_id": "SN001", "code": "bad"},
        )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "bind_device"
    assert result["errors"]["base"] == "bind_failed"
