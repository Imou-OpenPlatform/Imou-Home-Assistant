"""Runtime data stored on Imou config entries."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from homeassistant.config_entries import ConfigEntry

from .const import PUSH_DISPATCH_LIMIT
from .countdown import CountdownTracker

if TYPE_CHECKING:
    from pyimouapi2.openapi import ImouOpenApiClient
    from pyimouapi2.pic_decode import LCOpenPicDecoder

    from .coordinator import ImouDataUpdateCoordinator

_MAX_PUSH_MSG_TYPE_KEYS = 50
_MAX_UNHANDLED_REASON_KEYS = 20


@dataclass
class ImouRuntimeData:
    """Data attached to a config entry at runtime."""

    coordinator: ImouDataUpdateCoordinator
    client: ImouOpenApiClient | None = None
    push_enabled: bool = False
    # None = all devices; [] = none; non-empty = allow-list
    selected_devices: list[str] | None = None
    notify_services: list[str] = field(default_factory=list)
    push_msg_type_counts: dict[str, int] = field(default_factory=dict)
    push_last_msg_type: str | None = None
    push_last_received_at: datetime | None = None
    # Last callback types successfully written to the Imou cloud (selector keys).
    push_subscribed_types: list[str] = field(default_factory=list)
    # Pushes that reached HA but were dropped locally, keyed by reason.
    push_unhandled_counts: dict[str, int] = field(default_factory=dict)
    push_unhandled_last_reason: str | None = None
    push_unhandled_last_msg_type: str | None = None
    local_record_started_at: dict[str, float] = field(default_factory=dict)
    # Short-window dedup for call/lock pushes keyed by (device_id, channel, kind).
    recent_push_dedup: dict[tuple[str, str, str], float] = field(default_factory=dict)
    pic_decoder: LCOpenPicDecoder | None = None
    pic_decoder_failed: bool = False
    # Options that force unload/setup when they change. Soft keys (passwords,
    # decrypt switch, notify targets, camera defaults, local record path) are
    # read from entry.options on use or refreshed in place.
    reload_signature: tuple[object, ...] = ()
    # Options flow saves each page immediately. Defer the reload until the
    # dialog closes so the next page does not use a client that is unloading.
    defer_reload: bool = False
    reload_pending: bool = False
    # Alarm bus events that arrived before entities subscribed.
    push_ready: bool = True
    pending_alarms: list[dict] = field(default_factory=list)
    push_dispatch_sema: asyncio.Semaphore = field(
        default_factory=lambda: asyncio.Semaphore(PUSH_DISPATCH_LIMIT)
    )
    thumb_decrypt_locks: dict[str, asyncio.Lock] = field(default_factory=dict)
    # Device picture passwords read once at load. Not diagnostics.
    picture_passwords: dict[str, str] = field(default_factory=dict)
    picture_password_ready: set[str] = field(default_factory=set)
    countdown: CountdownTracker = field(default_factory=CountdownTracker)
    workbench_device_key: str | None = None
    workbench_search_sensor: Any = None
    workbench_briefing_sensor: Any = None
    search_revision: int = 0
    search_session: Any = None

    def record_push_msg(self, msg_type: str | None) -> None:
        """Record an accepted push for diagnostics (in-memory only)."""
        display = msg_type if msg_type is not None else "_unknown"
        count_key = display
        if (
            count_key not in self.push_msg_type_counts
            and len(self.push_msg_type_counts) >= _MAX_PUSH_MSG_TYPE_KEYS
        ):
            count_key = "_other"
        self.push_msg_type_counts[count_key] = (
            self.push_msg_type_counts.get(count_key, 0) + 1
        )
        self.push_last_msg_type = display
        self.push_last_received_at = datetime.now(UTC)

    def record_unhandled_push(self, reason: str, msg_type: str | None = None) -> None:
        """Record a push that arrived but was not applied locally."""
        count_key = reason or "_unknown"
        if (
            count_key not in self.push_unhandled_counts
            and len(self.push_unhandled_counts) >= _MAX_UNHANDLED_REASON_KEYS
        ):
            count_key = "_other"
        self.push_unhandled_counts[count_key] = (
            self.push_unhandled_counts.get(count_key, 0) + 1
        )
        self.push_unhandled_last_reason = reason or "_unknown"
        self.push_unhandled_last_msg_type = (
            msg_type if msg_type is not None else "_unknown"
        )

    def set_push_subscribed_types(self, types: list[str]) -> None:
        """Remember the callback types last written to the cloud."""
        self.push_subscribed_types = list(types)


def get_runtime_data(entry: ConfigEntry) -> ImouRuntimeData | None:
    """Return runtime data, or None when the entry never finished setting up.

    Home Assistant deletes ``runtime_data`` only when an entry unloads
    cleanly, so the attribute is still there while unloading, which is when
    the client is needed to switch event push off. A setup that raised
    ``ConfigEntryNotReady`` also leaves it behind, holding a closed client;
    callers reached only from a loaded entry, which is all of them today, do
    not see that.
    """
    return getattr(entry, "runtime_data", None)
