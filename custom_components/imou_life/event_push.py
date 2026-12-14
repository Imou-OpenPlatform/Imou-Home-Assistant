"""Event push / webhook setup for Imou Life."""

from __future__ import annotations

import logging
from functools import partial
from urllib.parse import urlparse, urlunparse

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from pyimouapi.openapi import ImouOpenApiClient

from .const import (
    PARAM_ENABLE_EVENT_PUSH,
    PARAM_WEBHOOK_ID,
    PARAM_WEBHOOK_URL,
)
from .helpers import (
    get_selected_device_ids,
    notify_services_from_entry_options,
)
from .repairs import (
    async_create_event_push_no_url_issue,
    async_delete_event_push_issues,
)
from .runtime_data import ImouRuntimeData
from .webhook import (
    async_register_imou_webhook,
    async_unregister_imou_webhook,
)

_LOGGER = logging.getLogger(__name__)


def _redact_callback_url(url: str) -> str:
    """Hide the webhook id that authenticates the callback URL."""
    parsed = urlparse(url)
    path = parsed.path.rstrip("/")
    if not path:
        return url
    prefix, separator, last = path.rpartition("/")
    if not separator or not last:
        return url
    hidden = f"{last[:4]}…" if len(last) > 4 else "…"
    new_path = f"{prefix}/{hidden}"
    if parsed.path.endswith("/"):
        new_path += "/"
    return urlunparse(parsed._replace(path=new_path, query="", fragment=""))


def _effective_callback_url(entry: ConfigEntry, generated_url: str) -> str:
    """Return the callback URL stored in options or generated for this host."""
    return str(entry.options.get(PARAM_WEBHOOK_URL) or "").strip() or generated_url


async def async_setup_event_push(
    hass: HomeAssistant,
    entry: ConfigEntry,
    imou_client: ImouOpenApiClient,
    runtime: ImouRuntimeData,
) -> tuple[str, str]:
    """Register webhook and optionally enable Imou message callback."""
    del imou_client
    runtime.notify_services = []
    runtime.push_enabled = bool(entry.options.get(PARAM_ENABLE_EVENT_PUSH))
    runtime.selected_devices = get_selected_device_ids(entry)

    webhook_id = entry.data.get(PARAM_WEBHOOK_ID, "")
    if not webhook_id:
        _LOGGER.error(
            "Config entry %s missing webhook_id; event push cannot be registered",
            entry.entry_id,
        )
        return webhook_id, ""

    generated_url = async_register_imou_webhook(hass, webhook_id)
    entry.async_on_unload(partial(async_unregister_imou_webhook, hass, webhook_id))

    runtime.notify_services = notify_services_from_entry_options(hass, entry.options)

    push_enabled = bool(entry.options.get(PARAM_ENABLE_EVENT_PUSH))
    callback_url = _effective_callback_url(entry, generated_url)
    if push_enabled and not callback_url:
        async_create_event_push_no_url_issue(hass, entry)
    else:
        async_delete_event_push_issues(hass, entry)

    return webhook_id, generated_url


async def async_teardown_event_push(
    hass: HomeAssistant,
    entry: ConfigEntry,
    imou_client: ImouOpenApiClient | None = None,
) -> None:
    """Unregister webhook without touching cloud subscription."""
    del imou_client
    async_delete_event_push_issues(hass, entry)
    webhook_id = entry.data.get(PARAM_WEBHOOK_ID, "")
    if webhook_id:
        async_unregister_imou_webhook(hass, webhook_id)
