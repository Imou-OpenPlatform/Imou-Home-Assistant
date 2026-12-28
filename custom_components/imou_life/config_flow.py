"""Config flow for Imou Life."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Mapping
from ipaddress import ip_address
from typing import Any
from urllib.parse import urlparse

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.components import webhook
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import translation
from homeassistant.helpers.selector import (
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from pyimouapi2.device import ImouDeviceManager
from pyimouapi2.exceptions import (
    ConnectFailedException,
    ImouException,
    InvalidAppIdOrSecretException,
    RequestFailedException,
)
from pyimouapi2.openapi import ImouOpenApiClient
from pyimouapi2.push import parse_callback_flag

from .const import (
    API_URL_LOGIN_REGIONS,
    BASE_PUSH_ALWAYS,
    CONF_HD,
    CONF_SD,
    DEFAULT_API_URL_REGION,
    DEFAULT_DORMANT_WRITE_RETRY_WAIT,
    DEFAULT_EVENT_PUSH_TYPES,
    DEFAULT_LOCAL_RECORD_DURATION,
    DEFAULT_UPDATE_INTERVAL,
    DOMAIN,
    DORMANT_WRITE_RETRY_WAIT_MAX,
    DORMANT_WRITE_RETRY_WAIT_MIN,
    HA_CALLBACK_FLAGS,
    OPT_CAPABILITY_EVENT_SYNCED,
    OPT_COMPAT_ALARM_SYNCED,
    PARAM_API_URL,
    PARAM_APP_ID,
    PARAM_APP_SECRET,
    PARAM_COMPAT_ALARM_ADDED,
    PARAM_DORMANT_WRITE_RETRY_WAIT,
    PARAM_DOWNLOAD_SNAP_WAIT_TIME,
    PARAM_ENABLE_EVENT_PUSH,
    PARAM_ENABLE_POLLING,
    PARAM_EVENT_PUSH_TYPES,
    PARAM_EXCLUDED_DEVICES,
    PARAM_LIVE_RESOLUTION,
    PARAM_LOCAL_RECORD_DURATION,
    PARAM_NOTIFY_SERVICES,
    PARAM_SELECTED_DEVICES,
    PARAM_UPDATE_INTERVAL,
    PARAM_WEBHOOK_ID,
    PARAM_WEBHOOK_URL,
    api_url_from_region,
    api_url_region_from_value,
    apply_ha_callback_flags,
    callback_flags_to_event_push_types,
    checked_ha_push_types,
    event_push_selector_options,
    migrate_legacy_event_push_types,
)
from .event_push import remember_push_subscribed_types
from .helpers import (
    async_build_device_map,
    default_notify_service_targets,
    fill_template,
    notify_service_selector_options,
    parse_notify_services,
    resolve_ui_language,
    selector_option_label,
)
from .runtime_data import get_runtime_data

_LOGGER = logging.getLogger(__name__)

_FIELD_REMOVE_PASSWORDS = "remove_device_passwords"
_FIELD_CLEAR_DEFAULT_PASSWORD = "clear_default_device_password"

_ENTRY_NAME = "Imou Life Official"

_GENERAL_OPTION_KEYS = (
    PARAM_ENABLE_POLLING,
    PARAM_UPDATE_INTERVAL,
    PARAM_DORMANT_WRITE_RETRY_WAIT,
    PARAM_DOWNLOAD_SNAP_WAIT_TIME,
    PARAM_LIVE_RESOLUTION,
)

_EVENT_PUSH_OPTION_KEYS = (
    PARAM_ENABLE_EVENT_PUSH,
    PARAM_WEBHOOK_URL,
    PARAM_EVENT_PUSH_TYPES,
    PARAM_NOTIFY_SERVICES,
    PARAM_LOCAL_RECORD_DURATION,
)

SECTION_EVENT_PUSH_NOTIFICATIONS = "notifications"
SECTION_CAMERA_DEFAULTS = "camera_defaults"


def _entry_title(app_id: str, account_name: str | None = None) -> str:
    """Build a readable config entry title."""
    cleaned = (account_name or "").strip()
    if cleaned:
        return cleaned
    suffix = app_id if len(app_id) <= 12 else f"{app_id[:8]}…"
    return f"{_ENTRY_NAME} ({suffix})"


def _config_flow_error_key(exception: ImouException) -> str:
    """Map pyimouapi2 exceptions to config flow error translation keys."""
    if isinstance(exception, InvalidAppIdOrSecretException):
        return "invalid_auth"
    if isinstance(exception, ConnectFailedException):
        return "cannot_connect"
    if isinstance(exception, RequestFailedException):
        return "request_failed"
    return "unknown"


def _api_error_placeholder(exception: BaseException) -> str:
    """Return the Imou API / exception message for UI placeholders."""
    if isinstance(exception, ImouException) and exception.message:
        return exception.message
    text = str(exception).strip()
    return text or exception.__class__.__name__


_BIND_DEVICE_SCHEMA = vol.Schema(
    {
        vol.Required("device_id"): str,
        vol.Optional("code", default=""): str,
    }
)

REAUTH_SCHEMA = vol.Schema(
    {
        vol.Required(PARAM_APP_SECRET): TextSelector(
            TextSelectorConfig(
                type=TextSelectorType.PASSWORD,
                autocomplete="current-password",
            )
        ),
    }
)


async def _async_run_bind(
    hass: HomeAssistant,
    api_client: ImouOpenApiClient,
    device_id: str,
    code: str,
) -> dict[str, str]:
    """Bind a device and return the refreshed device map."""
    manager = ImouDeviceManager(api_client)
    await manager.async_bind_device(device_id, code)
    return await async_build_device_map(hass, api_client)


_PRIVATE_HOST_SUFFIXES = (".local", ".lan", ".home", ".internal", ".arpa")


def _looks_publicly_reachable(url: str) -> bool:
    """Return True when a URL could be reached from outside the LAN.

    The Imou cloud POSTs alarms to this address from the internet, so a LAN
    address can never work. ``webhook.async_generate_url`` defaults to
    ``prefer_external=True``, which falls back to the internal address without
    saying so, so the generated suggestion has to be checked before it is
    offered as usable.
    """
    host = urlparse(url).hostname
    if not host:
        return False
    host = host.rstrip(".").lower()
    try:
        return ip_address(host).is_global
    except ValueError:
        pass
    if host == "localhost" or host.endswith(_PRIVATE_HOST_SUFFIXES):
        return False
    # A bare hostname resolves on the LAN only; public names carry a domain.
    return "." in host


class ImouConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Imou Life."""

    VERSION = 2

    def __init__(self) -> None:
        """Initialize config flow."""
        self._devices_map: dict[str, str] = {}
        self._login_data: dict[str, Any] = {}

    async def _async_validate_credentials(
        self, app_id: str, app_secret: str, api_hostname: str
    ) -> dict[str, str]:
        """Validate App credentials and close the temporary client."""
        errors: dict[str, str] = {}
        api_client = ImouOpenApiClient(app_id, app_secret, api_hostname)
        try:
            await api_client.async_get_token()
        except InvalidAppIdOrSecretException:
            errors["base"] = "invalid_auth"
        except ConnectFailedException:
            errors["base"] = "cannot_connect"
        except RequestFailedException:
            errors["base"] = "request_failed"
        except ImouException as exception:
            _LOGGER.debug("Imou error during config flow: %s", exception)
            errors["base"] = "unknown"
        finally:
            await api_client.async_close()
        return errors

    @staticmethod
    def _user_schema(
        default_region: str = DEFAULT_API_URL_REGION,
        default_name: str = "",
    ) -> vol.Schema:
        """Schema for optional account name, App ID, secret, and server region."""
        name_field = (
            vol.Optional("name", default=default_name)
            if default_name
            else vol.Optional("name")
        )
        return vol.Schema(
            {
                name_field: str,
                vol.Required(PARAM_APP_ID): str,
                vol.Required(PARAM_APP_SECRET): str,
                vol.Required(PARAM_API_URL, default=default_region): SelectSelector(
                    SelectSelectorConfig(
                        options=list(API_URL_LOGIN_REGIONS),
                        translation_key="api_url",
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                ),
            }
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial login step."""
        if user_input is None:
            return self.async_show_form(
                step_id="user",
                data_schema=self._user_schema(),
            )

        await self.async_set_unique_id(user_input[PARAM_APP_ID])
        self._abort_if_unique_id_configured()

        api_region = api_url_region_from_value(user_input[PARAM_API_URL])
        api_hostname = api_url_from_region(api_region)
        api_client = ImouOpenApiClient(
            user_input[PARAM_APP_ID],
            user_input[PARAM_APP_SECRET],
            api_hostname,
        )
        try:
            try:
                await api_client.async_get_token()
            except ImouException as exception:
                return self.async_show_form(
                    step_id="user",
                    data_schema=self._user_schema(
                        api_region, str(user_input.get("name") or "").strip()
                    ),
                    errors={"base": _config_flow_error_key(exception)},
                    description_placeholders={
                        "error": _api_error_placeholder(exception)
                    },
                )

            self._account_name = str(user_input.get("name") or "").strip()
            self._login_data = {
                PARAM_APP_ID: user_input[PARAM_APP_ID],
                PARAM_APP_SECRET: user_input[PARAM_APP_SECRET],
                PARAM_API_URL: api_hostname,
                PARAM_WEBHOOK_ID: uuid.uuid4().hex,
            }

            try:
                self._devices_map = await async_build_device_map(self.hass, api_client)
            except ConnectFailedException as exception:
                _LOGGER.warning("Failed to fetch device list: %s", exception.message)
                return self.async_abort(
                    reason="cannot_connect",
                    description_placeholders={
                        "error": _api_error_placeholder(exception)
                    },
                )
            except RequestFailedException as exception:
                _LOGGER.warning("Failed to fetch device list: %s", exception.message)
                return self.async_abort(
                    reason="request_failed",
                    description_placeholders={
                        "error": _api_error_placeholder(exception)
                    },
                )
            except ImouException as exception:
                _LOGGER.warning("Failed to fetch device list: %s", exception.message)
                return self.async_abort(
                    reason="request_failed",
                    description_placeholders={
                        "error": _api_error_placeholder(exception)
                    },
                )
            except Exception as exception:
                _LOGGER.exception("Failed to fetch device list")
                return self.async_abort(
                    reason="request_failed",
                    description_placeholders={
                        "error": _api_error_placeholder(exception)
                    },
                )

            if not self._devices_map:
                return await self.async_step_no_devices_menu()

            return await self.async_step_select_devices()
        finally:
            await api_client.async_close()

    async def async_step_no_devices_menu(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Offer bind or finish when the account has no devices."""
        return self.async_show_menu(
            step_id="no_devices_menu",
            menu_options=["bind_device", "finish_without_devices"],
        )

    async def async_step_finish_without_devices(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Create the entry for an account that holds no devices yet.

        Store an empty selection so later devices bound in the Imou app are
        not polled until the user picks them under Configure → Devices.
        That matches setup when the account already had cameras.
        """
        return self.async_create_entry(
            title=_entry_title(
                self._login_data[PARAM_APP_ID], getattr(self, "_account_name", None)
            ),
            data={**self._login_data, PARAM_SELECTED_DEVICES: []},
        )

    async def async_step_bind_device(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Bind a device by serial number and optional code."""
        if user_input is None:
            return self.async_show_form(
                step_id="bind_device",
                data_schema=_BIND_DEVICE_SCHEMA,
            )

        api_client = ImouOpenApiClient(
            self._login_data[PARAM_APP_ID],
            self._login_data[PARAM_APP_SECRET],
            self._login_data[PARAM_API_URL],
        )
        try:
            try:
                self._devices_map = await _async_run_bind(
                    self.hass,
                    api_client,
                    user_input["device_id"],
                    user_input.get("code", ""),
                )
            except ImouException as exception:
                return self.async_show_form(
                    step_id="bind_device",
                    data_schema=_BIND_DEVICE_SCHEMA,
                    errors={"base": "bind_failed"},
                    description_placeholders={
                        "error": _api_error_placeholder(exception)
                    },
                )
        finally:
            await api_client.async_close()

        # The bind is only done once the device actually shows up in the
        # account. An account that already holds other devices would otherwise
        # report a bind that did not take as successful.
        if user_input["device_id"] not in self._devices_map:
            return self.async_show_form(
                step_id="bind_device",
                data_schema=_BIND_DEVICE_SCHEMA,
                errors={"base": "bind_device_not_listed"},
            )

        return await self.async_step_select_devices()

    async def async_step_select_devices(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Let user select which devices to add."""
        if user_input is not None:
            selected = user_input.get(PARAM_SELECTED_DEVICES, [])
            return self.async_create_entry(
                title=_entry_title(
                    self._login_data[PARAM_APP_ID], getattr(self, "_account_name", None)
                ),
                data={**self._login_data, PARAM_SELECTED_DEVICES: selected},
            )

        return self.async_show_form(
            step_id="select_devices",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        PARAM_SELECTED_DEVICES,
                        default=list(self._devices_map.keys()),
                    ): cv.multi_select(self._devices_map),
                }
            ),
            description_placeholders={
                "device_count": str(len(self._devices_map)),
            },
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Handle reauthentication."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm reauthentication with a new App Secret."""
        reauth_entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None and not (
            errors := await self._async_validate_credentials(
                reauth_entry.data[PARAM_APP_ID],
                user_input[PARAM_APP_SECRET],
                reauth_entry.data[PARAM_API_URL],
            )
        ):
            return self.async_update_reload_and_abort(
                reauth_entry,
                data_updates={PARAM_APP_SECRET: user_input[PARAM_APP_SECRET]},
            )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=REAUTH_SCHEMA,
            description_placeholders={"app_id": reauth_entry.data[PARAM_APP_ID]},
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> OptionsFlow:
        """Return the options flow."""
        return ImouOptionsFlow()


class ImouOptionsFlow(OptionsFlow):
    """Imou Life options."""

    def __init__(self) -> None:
        """Initialize options flow."""
        self._devices_map: dict[str, str] = {}
        self._devices_error: str = ""
        self._callback_error: str = ""
        self._next_compat_alarm_added: bool = False

    @staticmethod
    def _suggested_option_subset(
        options: Mapping[str, Any], keys: tuple[str, ...]
    ) -> dict[str, Any]:
        """Return suggested values for a subset of option keys."""
        return {key: options[key] for key in keys if key in options}

    def _merge_options(self, **updates: Any) -> dict[str, Any]:
        """Replace options wholesale while keeping untouched keys."""
        return {**dict(self.config_entry.options), **updates}

    def _general_settings_schema(self) -> vol.Schema:
        """Build the general options form."""
        schema = vol.Schema(
            {
                vol.Optional(PARAM_ENABLE_POLLING, default=True): bool,
                vol.Required(
                    PARAM_UPDATE_INTERVAL, default=DEFAULT_UPDATE_INTERVAL
                ): vol.All(vol.Coerce(int), vol.Range(min=30, max=900)),
                vol.Optional(SECTION_CAMERA_DEFAULTS): section(
                    vol.Schema(
                        {
                            vol.Required(
                                PARAM_DOWNLOAD_SNAP_WAIT_TIME, default=3
                            ): vol.All(vol.Coerce(int), vol.Range(min=1, max=9)),
                            vol.Required(
                                PARAM_DORMANT_WRITE_RETRY_WAIT,
                                default=DEFAULT_DORMANT_WRITE_RETRY_WAIT,
                            ): vol.All(
                                vol.Coerce(int),
                                vol.Range(
                                    min=DORMANT_WRITE_RETRY_WAIT_MIN,
                                    max=DORMANT_WRITE_RETRY_WAIT_MAX,
                                ),
                            ),
                            vol.Required(
                                PARAM_LIVE_RESOLUTION, default=CONF_HD
                            ): vol.In([CONF_HD, CONF_SD]),
                        }
                    ),
                    {"collapsed": False},
                ),
            }
        )
        if not self._devices_map:
            return schema
        current = [
            device_id
            for device_id in self._options_current_selected()
            if device_id in self._devices_map
        ]
        return schema.extend(
            {
                vol.Required(PARAM_SELECTED_DEVICES, default=current): cv.multi_select(
                    self._devices_map
                ),
            }
        )

    def _nested_general_suggestions(self, options: Mapping[str, Any]) -> dict[str, Any]:
        """Map stored general options into the section-based form."""
        flat = self._suggested_option_subset(options, _GENERAL_OPTION_KEYS)
        return {
            PARAM_ENABLE_POLLING: bool(flat.get(PARAM_ENABLE_POLLING, True)),
            PARAM_UPDATE_INTERVAL: flat.get(
                PARAM_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL
            ),
            SECTION_CAMERA_DEFAULTS: {
                PARAM_DOWNLOAD_SNAP_WAIT_TIME: flat.get(
                    PARAM_DOWNLOAD_SNAP_WAIT_TIME, 3
                ),
                PARAM_DORMANT_WRITE_RETRY_WAIT: flat.get(
                    PARAM_DORMANT_WRITE_RETRY_WAIT, DEFAULT_DORMANT_WRITE_RETRY_WAIT
                ),
                PARAM_LIVE_RESOLUTION: flat.get(PARAM_LIVE_RESOLUTION, CONF_HD),
            },
        }

    @staticmethod
    def _flatten_general_input(
        user_input: dict[str, Any], stored_options: Mapping[str, Any]
    ) -> dict[str, Any]:
        """Flatten section-based general input back to stored option keys."""
        flat: dict[str, Any] = {
            PARAM_ENABLE_POLLING: bool(user_input.get(PARAM_ENABLE_POLLING, True)),
            PARAM_UPDATE_INTERVAL: user_input.get(
                PARAM_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL
            ),
        }
        section = user_input.get(SECTION_CAMERA_DEFAULTS)
        if isinstance(section, Mapping):
            flat.update(section)
        for key, default in (
            (PARAM_DOWNLOAD_SNAP_WAIT_TIME, 3),
            (PARAM_LIVE_RESOLUTION, CONF_HD),
            (PARAM_DORMANT_WRITE_RETRY_WAIT, DEFAULT_DORMANT_WRITE_RETRY_WAIT),
        ):
            if key not in flat:
                flat[key] = stored_options.get(key, default)
        return flat

    def _generated_webhook_url(self) -> str:
        """Return the webhook URL Home Assistant can generate, or empty."""
        webhook_id = self.config_entry.data.get(PARAM_WEBHOOK_ID, "")
        if not webhook_id:
            return ""
        try:
            return webhook.async_generate_url(self.hass, webhook_id)
        except Exception:
            return ""

    def _effective_callback_url(self, options: Mapping[str, Any]) -> str:
        """Return the callback URL the form shows: stored, else generated."""
        return (
            str(options.get(PARAM_WEBHOOK_URL) or "").strip()
            or self._generated_webhook_url()
        )

    def _callback_reach_hint(self, callback_url: str) -> str:
        """Warn that a LAN callback address can never receive cloud alarms."""
        if not callback_url or _looks_publicly_reachable(callback_url):
            return ""
        text = selector_option_label(
            self.hass,
            self._ui_language(),
            "prerequisite",
            "callback_not_public",
            "This address looks reachable only on your local network, so the "
            "Imou cloud cannot POST alarms to it. Set an internet-reachable "
            "address under Settings → System → Network → Home Assistant URL, "
            "or type the address your reverse proxy exposes.",
        )
        return f"**{text}**\n\n"

    def _event_push_webhook_placeholders(
        self, options: Mapping[str, Any]
    ) -> dict[str, str]:
        """Return webhook reference values for the step description."""
        language = self._ui_language()
        webhook_id = self.config_entry.data.get(PARAM_WEBHOOK_ID, "")
        suggested_webhook_url = self._generated_webhook_url()
        not_generated = selector_option_label(
            self.hass, language, "webhook_placeholder", "not_generated", "Not generated"
        )
        return {
            # Keep webhook_id for cached frontend strings that still reference it.
            "webhook_id": webhook_id or not_generated,
            "suggested_url": suggested_webhook_url or not_generated,
            "lan_hint": self._callback_reach_hint(
                self._effective_callback_url(options)
            ),
        }

    def _form_notify_targets(self, options: Mapping[str, Any]) -> list[str]:
        """Web and signed-in apps the first time; a saved list stays as saved."""
        if PARAM_NOTIFY_SERVICES not in options:
            return default_notify_service_targets(self.hass)
        return parse_notify_services(options.get(PARAM_NOTIFY_SERVICES))

    def _checked_event_push_types(
        self, options: Mapping[str, Any], account_flags: set[str] | None
    ) -> list[str]:
        """Check the two HA boxes based on enable state and the account flags."""
        enable_push = bool(options.get(PARAM_ENABLE_EVENT_PUSH, False))
        return checked_ha_push_types(
            push_enabled=enable_push, account_flags=account_flags or set()
        )

    def _nested_event_push_suggestions(
        self,
        options: Mapping[str, Any],
        account_flags: set[str] | None = None,
    ) -> dict[str, Any]:
        """Map flat stored options to a section-based suggested values dict."""
        flat = self._suggested_option_subset(options, _EVENT_PUSH_OPTION_KEYS)
        enable_push = bool(flat.get(PARAM_ENABLE_EVENT_PUSH, False))
        event_push_types = self._checked_event_push_types(flat, account_flags)

        # Prefill the generated address so turning push on does not first fail
        # on an empty field the user has to copy out of the description.
        webhook_url = self._effective_callback_url(flat)

        nested: dict[str, Any] = {
            PARAM_ENABLE_EVENT_PUSH: enable_push,
            PARAM_EVENT_PUSH_TYPES: event_push_types,
            PARAM_LOCAL_RECORD_DURATION: options.get(
                PARAM_LOCAL_RECORD_DURATION, DEFAULT_LOCAL_RECORD_DURATION
            ),
            SECTION_EVENT_PUSH_NOTIFICATIONS: {
                PARAM_NOTIFY_SERVICES: self._form_notify_targets(options),
            },
        }
        if webhook_url:
            nested[PARAM_WEBHOOK_URL] = webhook_url
        return nested

    @staticmethod
    def _flatten_event_push_input(
        user_input: dict[str, Any], stored_options: Mapping[str, Any]
    ) -> dict[str, Any]:
        """Flatten section-based event push input back to stored option keys."""
        flat: dict[str, Any] = {
            PARAM_ENABLE_EVENT_PUSH: user_input[PARAM_ENABLE_EVENT_PUSH],
            PARAM_WEBHOOK_URL: str(
                user_input.get(PARAM_WEBHOOK_URL, stored_options.get(PARAM_WEBHOOK_URL))
                or ""
            ).strip(),
            PARAM_EVENT_PUSH_TYPES: migrate_legacy_event_push_types(
                [
                    str(value)
                    for value in (
                        user_input.get(
                            PARAM_EVENT_PUSH_TYPES,
                            stored_options.get(
                                PARAM_EVENT_PUSH_TYPES, DEFAULT_EVENT_PUSH_TYPES
                            ),
                        )
                        or []
                    )
                ]
            ),
            PARAM_LOCAL_RECORD_DURATION: user_input.get(
                PARAM_LOCAL_RECORD_DURATION,
                stored_options.get(
                    PARAM_LOCAL_RECORD_DURATION, DEFAULT_LOCAL_RECORD_DURATION
                ),
            ),
        }
        if SECTION_EVENT_PUSH_NOTIFICATIONS in user_input:
            notifications = dict(user_input[SECTION_EVENT_PUSH_NOTIFICATIONS])
            notifications[PARAM_NOTIFY_SERVICES] = parse_notify_services(
                notifications.get(PARAM_NOTIFY_SERVICES)
            )
            flat.update(notifications)
        else:
            flat[PARAM_NOTIFY_SERVICES] = parse_notify_services(
                stored_options.get(PARAM_NOTIFY_SERVICES)
            )
        return flat

    def _event_push_schema(
        self, account_callback_flags: set[str] | None = None
    ) -> vol.Schema:
        """Build the event push options form."""
        stored_notify = self._form_notify_targets(self.config_entry.options)
        notify_options = notify_service_selector_options(self.hass, stored_notify)
        return vol.Schema(
            {
                vol.Required(PARAM_ENABLE_EVENT_PUSH, default=False): bool,
                vol.Optional(PARAM_WEBHOOK_URL, default=""): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.URL)
                ),
                vol.Required(
                    PARAM_EVENT_PUSH_TYPES,
                    default=DEFAULT_EVENT_PUSH_TYPES,
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=event_push_selector_options(account_callback_flags),
                        multiple=True,
                        translation_key="event_push_type",
                    )
                ),
                vol.Required(
                    PARAM_LOCAL_RECORD_DURATION,
                    default=DEFAULT_LOCAL_RECORD_DURATION,
                ): vol.All(vol.Coerce(int), vol.Range(min=15, max=180)),
                vol.Required(SECTION_EVENT_PUSH_NOTIFICATIONS): section(
                    vol.Schema(
                        {
                            vol.Optional(
                                PARAM_NOTIFY_SERVICES, default=stored_notify
                            ): SelectSelector(
                                SelectSelectorConfig(
                                    options=notify_options,
                                    multiple=True,
                                    mode=SelectSelectorMode.DROPDOWN,
                                )
                            ),
                        }
                    ),
                    {"collapsed": False},
                ),
            }
        )

    def _begin_deferred_reload(self) -> None:
        """Hold setup-time option changes until the dialog closes."""
        runtime = get_runtime_data(self.config_entry)
        if runtime is not None:
            runtime.defer_reload = True

    def _finish_deferred_reload(self) -> None:
        """Reload once, after the dialog closes, if setup-time options changed."""
        from . import options_reload_signature

        runtime = get_runtime_data(self.config_entry)
        if runtime is None:
            return
        pending = runtime.reload_pending
        runtime.defer_reload = False
        runtime.reload_pending = False
        if not pending:
            return
        runtime.reload_signature = options_reload_signature(self.config_entry.options)
        self.hass.async_create_task(
            self.hass.config_entries.async_reload(self.config_entry.entry_id)
        )

    @callback
    def async_abort(self, *, reason: str, **kwargs: Any) -> ConfigFlowResult:
        """Apply a deferred reload when the dialog is closed."""
        self._finish_deferred_reload()
        return super().async_abort(reason=reason, **kwargs)

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose which options section to edit."""
        self._begin_deferred_reload()
        await self._async_load_selector_translations()
        return self.async_show_menu(
            step_id="init",
            menu_options=[
                "general_settings",
                "event_push",
                "bind_device",
                "finish",
            ],
            description_placeholders=self._menu_summary_placeholders(),
        )

    async def async_step_finish(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Close the options dialog. Every page has already saved itself."""
        self._finish_deferred_reload()
        return self.async_create_entry(data=self._merge_options())

    def _save_options(self, **updates: Any) -> None:
        """Persist option changes without closing the dialog.

        Each page saves on submit and hands control back to the menu, so a
        visit that touches two sections no longer means opening Configure
        twice. Closing is its own menu entry.
        """
        self.hass.config_entries.async_update_entry(
            self.config_entry, options=self._merge_options(**updates)
        )

    def _ui_language(self) -> str:
        return resolve_ui_language(getattr(self.hass.config, "language", None))

    async def _async_load_selector_translations(self) -> None:
        """Load selector strings before reading cached labels."""
        await translation.async_get_translations(
            self.hass, self._ui_language(), "selector", integrations={DOMAIN}
        )

    def _status_label(self, key: str, fallback: str) -> str:
        """Return a translated status word for the menu summary."""
        return selector_option_label(
            self.hass, self._ui_language(), "status", key, fallback
        )

    def _menu_summary_placeholders(self) -> dict[str, str]:
        """Summarise what is on, so the menu reads without opening each page."""
        options = self.config_entry.options
        on = self._status_label("on", "on")
        off = self._status_label("off", "off")
        polling_on = bool(options.get(PARAM_ENABLE_POLLING, True))
        if polling_on:
            selected = self._stored_selected_devices()
            if selected is None:
                polling = self._status_label("polling_all", "on, all devices")
            elif not selected:
                polling = self._status_label("polling_none", "on, no devices selected")
            else:
                template = self._status_label("polling_count", "on, {count} devices")
                polling = fill_template(
                    template,
                    "on, {count} devices",
                    count=str(len(selected)),
                )
        else:
            polling = off
        return {
            "push_state": on if options.get(PARAM_ENABLE_EVENT_PUSH) else off,
            "polling_state": polling,
        }

    async def async_step_general_settings(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage options — polling, camera, and PTZ settings."""
        if user_input is not None:
            flat = self._flatten_general_input(user_input, self.config_entry.options)
            if PARAM_SELECTED_DEVICES in user_input:
                selected = list(user_input.get(PARAM_SELECTED_DEVICES) or [])
                stored = self._stored_selected_devices()
                # No saved list means every current and future device. Saving
                # the polling page with everything still checked must not freeze
                # that into the devices known today.
                if stored is not None or set(selected) != set(self._devices_map):
                    self._clear_selected_from_entry_data()
                    flat[PARAM_SELECTED_DEVICES] = selected
                    flat[PARAM_EXCLUDED_DEVICES] = []
            self._save_options(**flat)
            return await self.async_step_init()

        if not self._devices_map:
            await self._async_load_devices_map()

        return self.async_show_form(
            step_id="general_settings",
            data_schema=self.add_suggested_values_to_schema(
                self._general_settings_schema(),
                self._nested_general_suggestions(self.config_entry.options),
            ),
        )

    async def _async_load_callback_snapshot(self) -> None:
        """Query Open Platform for callback settings once per options session."""
        if hasattr(self, "_callback_read_ok"):
            return
        runtime = get_runtime_data(self.config_entry)
        client = runtime.client if runtime is not None else None
        owned = False
        if client is None:
            client = ImouOpenApiClient(
                self.config_entry.data[PARAM_APP_ID],
                self.config_entry.data[PARAM_APP_SECRET],
                self.config_entry.data[PARAM_API_URL],
            )
            owned = True
        try:
            data = await client.async_get_message_callback()
            callback_flag = data.get("callbackFlag")
            if callback_flag is None and isinstance(data.get("callbackFlags"), str):
                callback_flag = data.get("callbackFlags")
            self._callback_flags = set(parse_callback_flag(callback_flag))
            self._callback_url_on_cloud = str(data.get("callbackUrl") or "")
            self._callback_read_ok = True
            ha_flags = self._callback_flags & HA_CALLBACK_FLAGS
            remember_push_subscribed_types(
                self.hass,
                self.config_entry,
                callback_flags_to_event_push_types(sorted(ha_flags)),
                get_runtime_data(self.config_entry),
            )
            _LOGGER.debug(
                "getMessageCallback snapshot flags=%s",
                sorted(self._callback_flags),
            )
        except InvalidAppIdOrSecretException:
            self.config_entry.async_start_reauth(self.hass)
            self._callback_flags = set()
            self._callback_url_on_cloud = ""
            self._callback_read_ok = False
        except Exception:
            _LOGGER.warning(
                "getMessageCallback failed; event push options cannot be saved",
                exc_info=True,
            )
            self._callback_flags = set()
            self._callback_url_on_cloud = ""
            self._callback_read_ok = False
        finally:
            if owned:
                await client.async_close()

    async def async_step_event_push(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage options — event push and notification targets."""
        await self._async_load_callback_snapshot()
        stored = dict(self.config_entry.options)
        errors: dict[str, Any] = {}
        error_detail = ""
        suggested_source: Mapping[str, Any] = stored
        if user_input is not None:
            flat = self._flatten_event_push_input(user_input, stored)
            if not self._callback_read_ok:
                errors["base"] = "callback_failed"
            else:
                enable_push = bool(flat[PARAM_ENABLE_EVENT_PUSH])
                callback_url = str(flat.get(PARAM_WEBHOOK_URL) or "").strip()
                parsed_callback = urlparse(callback_url) if callback_url else None
                if enable_push and not callback_url:
                    errors[PARAM_WEBHOOK_URL] = "callback_url_missing"
                elif enable_push and (
                    parsed_callback is None
                    or parsed_callback.scheme not in ("http", "https")
                    or not parsed_callback.netloc
                ):
                    errors[PARAM_WEBHOOK_URL] = "invalid_callback_url"
                else:
                    error_key = await self._async_sync_message_callback(
                        enable_push=enable_push,
                        callback_url=callback_url,
                        selected_types=list(flat.get(PARAM_EVENT_PUSH_TYPES) or []),
                    )
                    if error_key:
                        errors["base"] = error_key
                        error_detail = self._callback_error
            if not errors:
                self._save_options(
                    **flat,
                    **{
                        PARAM_COMPAT_ALARM_ADDED: self._next_compat_alarm_added,
                        OPT_CAPABILITY_EVENT_SYNCED: True,
                        OPT_COMPAT_ALARM_SYNCED: True,
                    },
                )
                return await self.async_step_init()
            suggested_source = {**stored, **flat}

        await self._async_load_selector_translations()
        placeholders = self._event_push_webhook_placeholders(suggested_source)
        if error_detail:
            placeholders["error"] = error_detail
        return self.async_show_form(
            step_id="event_push",
            data_schema=self.add_suggested_values_to_schema(
                self._event_push_schema(self._callback_flags),
                self._nested_event_push_suggestions(
                    suggested_source, self._callback_flags
                ),
            ),
            errors=errors,
            description_placeholders=placeholders,
        )

    async def _async_sync_message_callback(
        self,
        *,
        enable_push: bool,
        callback_url: str,
        selected_types: list[str],
    ) -> str | None:
        """Merge HA flags (plus companion alarm flag) into the snapshot and write."""
        selected_types_to_merge = selected_types if enable_push else []
        merged, next_compat_alarm_added = apply_ha_callback_flags(
            self._callback_flags,
            selected_types_to_merge,
            compat_alarm_added=bool(
                self.config_entry.options.get(PARAM_COMPAT_ALARM_ADDED)
            ),
        )
        self._next_compat_alarm_added = next_compat_alarm_added
        runtime = get_runtime_data(self.config_entry)
        client = runtime.client if runtime is not None else None
        owned = False
        if client is None:
            client = ImouOpenApiClient(
                self.config_entry.data[PARAM_APP_ID],
                self.config_entry.data[PARAM_APP_SECRET],
                self.config_entry.data[PARAM_API_URL],
            )
            owned = True
        try:
            try:
                if enable_push:
                    await client.async_set_message_callback(
                        status="on",
                        callback_url=callback_url,
                        callback_flag=sorted(merged) or None,
                        base_push=BASE_PUSH_ALWAYS,
                    )
                elif merged:
                    effective_url = self._callback_url_on_cloud or callback_url
                    await client.async_set_message_callback(
                        status="on",
                        callback_url=effective_url or None,
                        callback_flag=sorted(merged),
                        base_push=BASE_PUSH_ALWAYS,
                    )
                else:
                    await client.async_set_message_callback(
                        status="off", base_push=BASE_PUSH_ALWAYS
                    )
            except InvalidAppIdOrSecretException:
                self.config_entry.async_start_reauth(self.hass)
                return "invalid_auth"
            except ImouException as exception:
                self._callback_error = _api_error_placeholder(exception)
                return "callback_failed"
            except Exception as exception:
                _LOGGER.exception("Failed to register Imou message callback")
                self._callback_error = _api_error_placeholder(exception)
                return "callback_failed"
        finally:
            if owned:
                await client.async_close()
        ha_flags = merged & HA_CALLBACK_FLAGS
        remember_push_subscribed_types(
            self.hass,
            self.config_entry,
            (
                callback_flags_to_event_push_types(sorted(ha_flags))
                if enable_push or ha_flags
                else []
            ),
            runtime,
        )
        return None

    def _stored_selected_devices(self) -> list[str] | None:
        """Return the stored whitelist, or None when there is no filter."""
        if PARAM_SELECTED_DEVICES in self.config_entry.options:
            return list(self.config_entry.options[PARAM_SELECTED_DEVICES])
        if PARAM_SELECTED_DEVICES in self.config_entry.data:
            return list(self.config_entry.data[PARAM_SELECTED_DEVICES])
        return None

    def _options_current_selected(self) -> list[str]:
        """Return the current selected_devices list for options binding/selection."""
        stored = self._stored_selected_devices()
        if stored is not None:
            return stored
        if self._devices_map:
            return list(self._devices_map.keys())
        return []

    def _clear_selected_from_entry_data(self) -> None:
        """Drop a setup-time whitelist so options cannot fall back to it."""
        if PARAM_SELECTED_DEVICES not in self.config_entry.data:
            return
        self.hass.config_entries.async_update_entry(
            self.config_entry,
            data={
                key: value
                for key, value in self.config_entry.data.items()
                if key != PARAM_SELECTED_DEVICES
            },
        )

    def _save_selected_devices(self, selected: list[str]) -> None:
        """Write the poll list, dropping any setup-time fallback."""
        self._clear_selected_from_entry_data()
        self._save_options(
            **{PARAM_SELECTED_DEVICES: selected, PARAM_EXCLUDED_DEVICES: []}
        )

    def _devices_schema(self) -> vol.Schema:
        """Build the poll-list form."""
        current = [
            device_id
            for device_id in self._options_current_selected()
            if device_id in self._devices_map
        ]
        return vol.Schema(
            {
                vol.Required(
                    PARAM_SELECTED_DEVICES,
                    default=current,
                ): cv.multi_select(self._devices_map),
            }
        )

    def _show_devices_form(
        self,
        errors: dict[str, str] | None = None,
        error_detail: str = "",
    ) -> ConfigFlowResult:
        """Show the poll-list form with a Submit button that saves."""
        placeholders = {"device_count": str(len(self._devices_map))}
        if error_detail:
            placeholders["error"] = error_detail
        return self.async_show_form(
            step_id="select_poll_devices",
            data_schema=self._devices_schema(),
            description_placeholders=placeholders,
            errors=errors or {},
        )

    async def _async_bind_device_id(self, device_id: str, code: str) -> str | None:
        """Bind a serial and refresh the account map. Return an error key or None."""
        api_client = ImouOpenApiClient(
            self.config_entry.data[PARAM_APP_ID],
            self.config_entry.data[PARAM_APP_SECRET],
            self.config_entry.data[PARAM_API_URL],
        )
        try:
            try:
                self._devices_map = await _async_run_bind(
                    self.hass, api_client, device_id, code
                )
            except ImouException as exception:
                self._devices_error = _api_error_placeholder(exception)
                return "bind_failed"
        finally:
            await api_client.async_close()
        if device_id not in self._devices_map:
            return "bind_device_not_listed"
        return None

    def _merge_bound_device(self, device_id: str, selected: list[str]) -> list[str]:
        """Keep still-listed ids and append the newly bound serial."""
        pending = [item for item in selected if item in self._devices_map]
        if device_id not in pending:
            pending.append(device_id)
        return pending

    async def _async_load_devices_map(self) -> str:
        """Fetch the account device list. Return an error detail, or empty."""
        api_client = ImouOpenApiClient(
            self.config_entry.data[PARAM_APP_ID],
            self.config_entry.data[PARAM_APP_SECRET],
            self.config_entry.data[PARAM_API_URL],
        )
        try:
            try:
                self._devices_map = await async_build_device_map(self.hass, api_client)
            finally:
                await api_client.async_close()
        except ImouException as exception:
            _LOGGER.warning(
                "Failed to fetch device list for options: %s", exception.message
            )
            return _api_error_placeholder(exception)
        except Exception as exception:
            _LOGGER.exception("Failed to fetch device list for options")
            return _api_error_placeholder(exception)
        return ""

    async def async_step_select_poll_devices(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pick which account devices to poll. Submit saves and returns."""
        if user_input is not None and PARAM_SELECTED_DEVICES in user_input:
            selected = list(user_input.get(PARAM_SELECTED_DEVICES, []))
            self._save_selected_devices(selected)
            return await self.async_step_init()
        if not self._devices_map:
            self._devices_error = await self._async_load_devices_map()
            if self._devices_error:
                return await self.async_step_devices_unavailable()
            if not self._devices_map:
                return await self.async_step_no_devices_menu()
        return self._show_devices_form()

    async def async_step_devices_unavailable(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Offer retry or closing without changing devices when listing fails."""
        return self.async_show_menu(
            step_id="devices_unavailable",
            menu_options=["select_poll_devices", "save_without_devices"],
            description_placeholders={"error": self._devices_error},
        )

    async def async_step_save_without_devices(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Close without changing the device selection."""
        self._finish_deferred_reload()
        return self.async_create_entry(data=self._merge_options())

    async def async_step_no_devices_menu(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Offer bind or save options when the account has no devices."""
        return self.async_show_menu(
            step_id="no_devices_menu",
            menu_options=["bind_device", "finish_without_bind"],
        )

    async def async_step_finish_without_bind(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Record poll-nothing when the account list is empty, then save.

        The account was listed successfully and holds nothing, so any previous
        selected_devices list is stale (e.g. devices deleted in the Imou app).
        Write an empty list: poll nothing until the user picks devices under
        Devices. Setup may have stored the list in entry.data; clear
        that too or get_selected_device_ids would fall back to it. Cloud
        failures that cannot list the account use save_without_devices and
        keep the selection.
        """
        self._save_selected_devices([])
        self._finish_deferred_reload()
        return self.async_create_entry(data=self._merge_options())

    async def async_step_bind_device(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Bind a device from Devices and save the merged selection."""
        if user_input is None:
            return self.async_show_form(
                step_id="bind_device",
                data_schema=_BIND_DEVICE_SCHEMA,
            )

        device_id = user_input["device_id"]
        error_key = await self._async_bind_device_id(
            device_id, user_input.get("code", "")
        )
        if error_key is not None:
            return self.async_show_form(
                step_id="bind_device",
                data_schema=_BIND_DEVICE_SCHEMA,
                errors={"base": error_key},
                description_placeholders={"error": self._devices_error},
            )

        selected = self._merge_bound_device(device_id, self._options_current_selected())
        self._save_selected_devices(selected)
        return await self.async_step_init()
