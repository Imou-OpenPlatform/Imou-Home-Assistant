"""Load small frontend helpers for AI Insight dialogs and form layout."""

from __future__ import annotations

import logging
import mimetypes
from pathlib import Path

from aiohttp import web
from homeassistant.components import frontend
from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

_TRIAL_DIALOG_FLAG = "trial_dialog_registered"
_STATIC_URL = f"/{DOMAIN}_static"
_WWW = Path(__file__).parent / "www"
_SCRIPTS = (
    ("trial-dialog.js", "imou_life:trial_dialog", 3),
    ("insight-form.js", "imou_life:insight_form", 1),
    ("insight-panel-cards.js", "imou_life:insight_panel_cards", 13),
)


def _module_url(filename: str, version: int) -> str:
    return f"{_STATIC_URL}/{filename}?v={version}"


class ImouInsightStaticView(HomeAssistantView):
    """Serve one AI Insight static file with no-store."""

    requires_auth = False
    url = _STATIC_URL + r"/{filename:[\w.\-]+}"
    name = "imou_life:insight_static"

    async def get(self, request: web.Request, filename: str) -> web.Response:
        """Return a file from www/, rejecting path traversal."""
        path = (_WWW / filename).resolve()
        if not path.is_relative_to(_WWW.resolve()) or not path.is_file():
            raise web.HTTPNotFound
        body = await request.app["hass"].async_add_executor_job(path.read_bytes)
        content_type, _encoding = mimetypes.guess_type(filename)
        return web.Response(
            body=body,
            content_type=content_type or "application/octet-stream",
            headers={"Cache-Control": "no-store"},
        )


async def async_register_insight_trial_frontend(hass: HomeAssistant) -> bool:
    """Register optional AI Insight frontend modules when frontend is loaded."""
    domain_data = hass.data.setdefault(DOMAIN, {})
    if domain_data.get(_TRIAL_DIALOG_FLAG):
        return True
    if (
        "frontend" not in hass.config.components
        or "http" not in hass.config.components
        or hass.http is None
    ):
        _LOGGER.debug("AI Insight frontend helpers are unavailable")
        return False

    try:
        hass.http.register_view(ImouInsightStaticView())
        for filename, _view_name, version in _SCRIPTS:
            frontend.add_extra_js_url(hass, _module_url(filename, version))
    except (KeyError, RuntimeError):
        _LOGGER.warning("Unable to register the optional AI Insight frontend")
        return False

    domain_data[_TRIAL_DIALOG_FLAG] = True
    return True
