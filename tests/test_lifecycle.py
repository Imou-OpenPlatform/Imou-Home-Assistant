"""Tests for Imou Life config entry lifecycle and resource cleanup."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from custom_components.imou_life import async_unload_entry
from custom_components.imou_life.const import (
    DOMAIN,
    PARAM_ENABLE_EVENT_PUSH,
    PARAM_WEBHOOK_ID,
)
from custom_components.imou_life.diagnostics import async_get_config_entry_diagnostics
from custom_components.imou_life.insight_frontend import (
    async_register_insight_trial_frontend,
)
from custom_components.imou_life.runtime_data import ImouRuntimeData, get_runtime_data
from custom_components.imou_life.webhook import (
    async_handle_imou_webhook,
    async_register_imou_webhook,
)
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from pyimouapi2.exceptions import ConnectFailedException, InvalidAppIdOrSecretException
from pytest_homeassistant_custom_component.common import MockConfigEntry

from . import USER_INPUT


class MockRequest:
    """Minimal aiohttp request mock."""

    def __init__(self, payload: Any) -> None:
        """Initialize the request mock."""
        self._payload = payload

    async def json(self) -> Any:
        """Return the configured JSON payload."""
        return self._payload


def _entry(hass: HomeAssistant, **kwargs: Any) -> MockConfigEntry:
    """Add a config entry with a webhook id to hass."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={**USER_INPUT, PARAM_WEBHOOK_ID: "wh-lifecycle"},
        version=2,
        **kwargs,
    )
    entry.add_to_hass(hass)
    return entry


async def test_trial_frontend_absence_does_not_fail_setup(
    hass: HomeAssistant,
) -> None:
    """Missing optional frontend support must not prevent setup."""
    assert "frontend" not in hass.config.components

    assert await async_register_insight_trial_frontend(hass) is False


async def test_trial_frontend_registers_once(hass: HomeAssistant) -> None:
    """Available frontend support is registered only once."""
    assert await async_setup_component(hass, "http", {})
    hass.config.components.add("frontend")

    with (
        patch.object(hass.http, "register_view") as register,
        patch(
            "custom_components.imou_life.insight_frontend.frontend.add_extra_js_url"
        ) as add_js,
    ):
        assert await async_register_insight_trial_frontend(hass) is True
        assert await async_register_insight_trial_frontend(hass) is True

    assert register.call_count == 1
    assert add_js.call_count == 3
    assert [call.args[1] for call in add_js.call_args_list] == [
        "/imou_life_static/trial-dialog.js?v=4",
        "/imou_life_static/insight-form.js?v=1",
        "/imou_life_static/insight-panel-cards.js?v=14",
    ]


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_failed_setup_closes_api_session(hass: HomeAssistant) -> None:
    """A setup that fails after creating the client must still close its session."""
    entry = _entry(hass)
    client = MagicMock()
    client.async_close = AsyncMock()
    manager = MagicMock()
    manager.async_get_devices = AsyncMock(side_effect=ConnectFailedException("boom"))

    with (
        patch(
            "pyimouapi2.openapi.ImouOpenApiClient", return_value=client
        ) as mock_client,
        patch("pyimouapi2.device.ImouDeviceManager"),
        patch("pyimouapi2.ha_device.ImouHaDeviceManager", return_value=manager),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id) is False
        await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert mock_client.call_count == 1
    client.async_close.assert_awaited_once()


@pytest.mark.usefixtures("enable_custom_integrations")
@pytest.mark.parametrize(
    ("exception", "expected_state"),
    [
        (
            InvalidAppIdOrSecretException("bad credentials"),
            ConfigEntryState.SETUP_ERROR,
        ),
        (ConnectFailedException("cloud failure"), ConfigEntryState.SETUP_RETRY),
    ],
)
async def test_setup_entry_auth_and_cloud_errors(
    hass: HomeAssistant,
    exception: Exception,
    expected_state: ConfigEntryState,
) -> None:
    """Invalid credentials fail setup; other cloud errors retry."""
    entry = _entry(hass)
    manager = MagicMock()
    manager.async_get_devices = AsyncMock(side_effect=exception)

    with (
        patch("pyimouapi2.openapi.ImouOpenApiClient"),
        patch("pyimouapi2.device.ImouDeviceManager"),
        patch("pyimouapi2.ha_device.ImouHaDeviceManager", return_value=manager),
    ):
        assert not await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    assert entry.state is expected_state


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_registration_survives_setup_retry(hass: HomeAssistant) -> None:
    """Registering the same webhook id twice must not raise."""
    assert async_register_imou_webhook(hass, "wh-retry") is not None
    # A previous failed setup leaves the handler behind; HA raises on duplicates.
    async_register_imou_webhook(hass, "wh-retry")


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_unload_reuses_runtime_client(hass: HomeAssistant) -> None:
    """Disabling the cloud callback reuses the client that already holds a token."""
    entry = _entry(hass, options={PARAM_ENABLE_EVENT_PUSH: True})
    client = MagicMock()
    entry.runtime_data = ImouRuntimeData(
        coordinator=AsyncMock(), client=client, push_enabled=True
    )

    with (
        patch(
            "homeassistant.config_entries.ConfigEntries.async_unload_platforms",
            AsyncMock(return_value=True),
        ),
        patch("pyimouapi2.openapi.ImouOpenApiClient") as mock_client,
        patch(
            "custom_components.imou_life.event_push.async_teardown_event_push",
            AsyncMock(),
        ) as mock_teardown,
    ):
        assert await async_unload_entry(hass, entry) is True

    mock_client.assert_not_called()
    assert mock_teardown.await_args.args[2] is client


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_runtime_data_helper_handles_unloaded_entry(hass: HomeAssistant) -> None:
    """runtime_data is absent, not None, while an entry is not set up."""
    entry = _entry(hass)

    assert not hasattr(entry, "runtime_data")
    assert get_runtime_data(entry) is None


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_diagnostics_on_unloaded_entry(hass: HomeAssistant) -> None:
    """Diagnostics must not raise for an entry that is not loaded."""
    entry = _entry(hass)

    result = await async_get_config_entry_diagnostics(hass, entry)

    assert result["last_update_success"] is None
    assert result["event_push"]["last_msg_type"] is None


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_webhook_ignores_unloaded_entry(hass: HomeAssistant) -> None:
    """A push for an entry without runtime data is acknowledged and dropped."""
    _entry(hass)

    response = await async_handle_imou_webhook(
        hass,
        "wh-lifecycle",
        MockRequest({"msgType": "alarmLocal", "deviceId": "dev-a"}),
    )
    await hass.async_block_till_done(wait_background_tasks=True)

    assert response.status == 200


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_unload_clears_record_covers_and_remove_clears_push_cache(
    hass: HomeAssistant,
) -> None:
    """Unload evicts cached covers; entry removal clears cached subscribed types."""
    from custom_components.imou_life import async_remove_entry
    from custom_components.imou_life.event_push import (
        cached_push_subscribed_types,
        remember_push_subscribed_types,
    )
    from custom_components.imou_life.record_cover import (
        DATA_RECORD_COVER_LISTINGS,
        DATA_RECORD_COVERS,
        _CoverListing,
        record_cover_thumbnail_url,
    )

    entry = _entry(hass)
    other = MockConfigEntry(
        domain=DOMAIN,
        entry_id="other-entry",
        data=dict(entry.data),
    )
    other.add_to_hass(hass)

    record_cover_thumbnail_url(
        hass,
        entry_id=entry.entry_id,
        device_id="SN1",
        channel_id="0",
        url="https://example.test/a.jpg",
    )
    record_cover_thumbnail_url(
        hass,
        entry_id=other.entry_id,
        device_id="SN2",
        channel_id="0",
        url="https://example.test/b.jpg",
    )
    hass.data.setdefault(DATA_RECORD_COVER_LISTINGS, {})[
        (entry.entry_id, "SN1", "0", "2026-11-01")
    ] = _CoverListing(expires_at=9999999.0, covers={})
    remember_push_subscribed_types(hass, entry, ["detection.person.detected"])

    with patch(
        "homeassistant.config_entries.ConfigEntries.async_unload_platforms",
        AsyncMock(return_value=True),
    ):
        assert await async_unload_entry(hass, entry) is True

    remaining_owners = {
        cover.entry_id for cover in hass.data[DATA_RECORD_COVERS].values()
    }
    assert remaining_owners == {other.entry_id}
    assert not any(
        key[0] == entry.entry_id for key in hass.data[DATA_RECORD_COVER_LISTINGS]
    )
    # Reload keeps subscribed types cached until permanent removal.
    assert cached_push_subscribed_types(hass, entry) == ["detection.person.detected"]

    await async_remove_entry(hass, entry)
    assert cached_push_subscribed_types(hass, entry) is None


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_unload_cancels_inflight_cover_listing_without_repopulating_cache(
    hass: HomeAssistant,
) -> None:
    """An in-flight cover listing finishing after unload cannot repopulate cache."""
    import asyncio

    from custom_components.imou_life import record_cover

    started = asyncio.Event()
    release = asyncio.Event()
    cover = record_cover._RecordCover(
        entry_id="entry-cover",
        device_id="SN1",
        channel_id="0",
        url="https://example.test/cover.jpg",
        begin_time="2026-11-01 10:00:00",
    )

    async def slow_list(*_args: object) -> dict[tuple[str, str], str]:
        started.set()
        await release.wait()
        return {("2026-11-01 10:00:00", "2026-11-01 10:01:00"): "https://cdn/c.jpg"}

    with patch.object(record_cover, "_async_list_day_covers", slow_list):
        pending = asyncio.create_task(record_cover._async_cover_listing(hass, cover))
        await started.wait()
        record_cover.async_remove_record_covers(hass, "entry-cover")
        release.set()
        result = await pending

    assert result is None
    assert not any(
        key[0] == "entry-cover"
        for key in hass.data.get(record_cover.DATA_RECORD_COVER_LISTINGS, {})
    )


def test_trial_dialog_js_skips_non_admin_subscription() -> None:
    """trial-dialog.js must only subscribe admins to the custom event."""
    from pathlib import Path

    script = (
        Path(__file__).resolve().parents[1]
        / "custom_components"
        / "imou_life"
        / "www"
        / "trial-dialog.js"
    ).read_text(encoding="utf-8")

    assert "hass.user?.is_admin" in script
    assert "hass?.connection && hass?.user" in script
    assert "setInterval(" in script
    assert "clearInterval(" in script
    assert 'document.querySelector("home-assistant")?.hass ?? hass' in script


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_failed_platform_unload_keeps_registered_services(
    hass: HomeAssistant,
) -> None:
    """If platform unload fails, global integration services must remain registered."""
    from custom_components.imou_life.const import SERVICE_DEVICE_SNAP_DETECT

    entry = _entry(hass)
    hass.services.async_register(DOMAIN, SERVICE_DEVICE_SNAP_DETECT, AsyncMock())

    with patch(
        "homeassistant.config_entries.ConfigEntries.async_unload_platforms",
        AsyncMock(return_value=False),
    ):
        assert await async_unload_entry(hass, entry) is False

    assert hass.services.has_service(DOMAIN, SERVICE_DEVICE_SNAP_DETECT)
