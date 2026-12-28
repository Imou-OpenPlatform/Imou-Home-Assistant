"""Webhook support for Imou Life event push messages."""

from __future__ import annotations

import logging
import re
import time
from datetime import UTC, datetime, tzinfo
from typing import Any
from urllib.parse import urlsplit, urlunsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from aiohttp import web
from homeassistant.components import persistent_notification, webhook
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_OFF
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import label_registry as lr
from homeassistant.helpers import translation
from homeassistant.helpers.dispatcher import async_dispatcher_send
from pyimouapi2.ha_device import ImouHaDevice
from pyimouapi2.push import (
    is_v2_capability_event_id,
    is_v2_property_report,
    normalize_push_payload,
    v2_capability_event_permitted,
    v2_property_report_values,
)

from .const import (
    DOMAIN,
    EVENT_IMOU_ALARM,
    EVENT_IMOU_EVENT,
    EVENT_PUSH_TYPE_CAPABILITY_EVENT,
    EVENT_PUSH_TYPE_DEVICE_STATUS,
    PARAM_ENABLE_EVENT_PUSH,
    PARAM_NOTIFY_ON_ALARM,
    PARAM_WEBHOOK_ID,
    SIGNAL_IMOU_ALARM_THUMBNAIL,
    imou_life_device_key,
    imou_life_device_keys_from_ids,
)
from .detection_present import detection_labels, picture_line, seen_line
from .helpers import (
    alarm_type_option_key,
    event_push_type_active,
    fill_template,
    get_excluded_device_ids,
    get_selected_device_ids,
    notify_entity_target,
    resolve_ha_device_entry,
    resolve_ha_device_key,
    resolve_ha_device_name,
    resolve_ui_language,
    selector_option_label,
)
from .local_record import async_maybe_record_from_alarm
from .pic_thumbnail import async_maybe_decrypt_thumbnail, public_media_url
from .runtime_data import ImouRuntimeData, get_runtime_data

_LOGGER = logging.getLogger(__name__)

_PUSH_SECRET_KEYS = frozenset({"token", "accessToken", "access_token"})
_PENDING_ALARM_LIMIT = 32
_PUSH_DEDUP_WINDOW_SECONDS = 5.0

# Narrow v1 allowlist for doorbell calls and smart-lock events that the Imou
# Open Platform still delivers under the legacy ``alarm`` callback flag.
_LEGACY_CALL_MSG_TYPES = frozenset(
    {
        "callevent",
        "callbellevent",
        "callquickevent",
        "callsupplyevent",
        "calleventcall",
    }
)
_LEGACY_UNLOCK_MSG_TYPES = frozenset(
    {
        "unlock",
        "unlock_alarm",
        "e_unlockalarm",
        "apopendoor",
    }
)
_LEGACY_LOCK_MSG_TYPES = frozenset(
    {
        "lock",
        "lock_alarm",
        "e_lockalarm",
    }
)
_LEGACY_COMPAT_ALARM_TYPES = (
    _LEGACY_CALL_MSG_TYPES | _LEGACY_UNLOCK_MSG_TYPES | _LEGACY_LOCK_MSG_TYPES
)

_ALARM_CATEGORY_BY_KEY: dict[str, str] = {
    "online": "online",
    "offline": "offline",
    "device.property.report": "property_report",
    "call.session.called": "call",
    "callevent": "call",
    "callbellevent": "call",
    "callquickevent": "call",
    "callsupplyevent": "call",
    "calleventcall": "call",
    "detection.person.detected": "person",
    "human": "person",
    "aiperarea": "person",
    "aiperareaalarm": "person",
    "multivideoaiperarea": "person",
    "multivideoaiperareaalarm": "person",
    "detection.vehicle.detected": "vehicle",
    "aiveharea": "vehicle",
    "aivehareaalarm": "vehicle",
    "multivideoaiveharea": "vehicle",
    "multivideoaivehareaalarm": "vehicle",
    "detection.pet.detected": "pet",
    "multivideoaipetarea": "pet",
    "multivideoaipetalarm": "pet",
    "detection.loitering.detected": "loitering",
    "hoveringalarm": "loitering",
    "detection.sound.detected": "sound",
    "abalarmsound": "sound",
    "detection.motion.detected": "motion",
    "videomotion": "motion",
    "mobiledetect": "motion",
    "motiondetect": "motion",
    "smartmixdetect": "motion",
    "crosslinedetection": "motion",
    "areadetect": "motion",
    "areadetectalarm": "motion",
    "multivideoareadetect": "motion",
    "multivideodetectalarm": "motion",
    "alarmpir": "pir",
    "pir_alarm": "pir",
    "detection.door.opened": "door_open",
    "detection.gate.opened": "door_open",
    "detection.door.closed": "door_closed",
    "detection.gate.closed": "door_closed",
    "detection.gate.leftopen": "door_left_open",
    "control.lock.unlockevent": "unlock",
    "control.lock.unlockrecord": "unlock",
    "unlock": "unlock",
    "unlock_alarm": "unlock",
    "apopendoor": "unlock",
    "lock": "lock",
    "lock_alarm": "lock",
    "control.lock.blocked": "lock_jammed",
    "control.lock.hijack": "lock_hijack",
    "hijackalarm": "lock_hijack",
    "control.lock.forcedlock": "lock_forced",
    "opendoorabnormal": "lock_forced",
    "control.lock.passwordfailed": "lock_auth_failed",
    "control.lock.fingerprintfailed": "lock_auth_failed",
    "control.lock.cardfailed": "lock_auth_failed",
    "control.lock.invalidperiod": "lock_auth_failed",
    "control.lock.hightemperature": "lock_high_temperature",
    "control.lock.keyentered": "lock_key",
    "control.lock.keyinserted": "lock_key",
    "firealarm": "fire",
    "gasalarm": "gas",
    "smokealarm": "smoke",
    "smoke_alarm": "smoke",
    "hxsmokealarm": "smoke",
    "wateralarm": "water",
    "watersensor_alarm": "water",
    "sos_alarm": "sos",
    "urgencyalarm": "sos",
    "btnonceaction": "sos",
    "temper_alarm": "tamper",
    "sensorabnormal": "tamper",
}

_URGENT_ALARM_CATEGORIES = frozenset(
    {
        "call",
        "lock_hijack",
        "lock_forced",
        "lock_jammed",
        "lock_high_temperature",
        "fire",
        "gas",
        "smoke",
        "water",
        "sos",
        "tamper",
    }
)

# Benign closing / record-only events must not start 60s alarm clips.
_NON_RECORDING_ALARM_CATEGORIES = frozenset({"door_closed", "lock", "lock_key"})


def alarm_event_category(msg_type: str | None) -> str:
    """Map v1/v2 msg_type onto a lowercase, version-independent category."""
    if not isinstance(msg_type, str) or not msg_type.strip():
        return "unknown"
    key = msg_type.strip().lower()
    if key in _ALARM_CATEGORY_BY_KEY:
        return _ALARM_CATEGORY_BY_KEY[key]
    if key.startswith("e_") and key[2:] in _ALARM_CATEGORY_BY_KEY:
        return _ALARM_CATEGORY_BY_KEY[key[2:]]
    return "alarm"


def _is_legacy_call_msg_type(msg_type: str | None) -> bool:
    """Return True for allowlisted legacy incoming-call push names."""
    if not isinstance(msg_type, str):
        return False
    key = msg_type.strip().lower()
    if key.startswith("e_"):
        key = key[2:]
    return key in _LEGACY_CALL_MSG_TYPES


def _is_legacy_compat_alarm(msg_type: str | None) -> bool:
    """Return True for allowlisted legacy call/lock alarm types."""
    if not isinstance(msg_type, str):
        return False
    key = msg_type.strip().lower()
    if key in _LEGACY_COMPAT_ALARM_TYPES:
        return True
    return _is_legacy_call_msg_type(msg_type)


def _dedup_kind(msg_type: str | None) -> str | None:
    """Group equivalent v1/v2 call and lock events for short-window dedup."""
    if not isinstance(msg_type, str):
        return None
    key = msg_type.strip().lower()
    if key == "call.session.called" or _is_legacy_call_msg_type(key):
        return "call"
    if (
        key in ("control.lock.unlockevent", "control.lock.unlockrecord")
        or key in _LEGACY_UNLOCK_MSG_TYPES
    ):
        return "unlock"
    if key in _LEGACY_LOCK_MSG_TYPES:
        return "lock"
    return None


def _is_duplicate_compat_push(
    runtime: ImouRuntimeData,
    event_data: dict[str, Any],
    msg_type: str | None,
) -> bool:
    """Drop duplicate call/lock pushes arriving within the dedup window."""
    kind = _dedup_kind(msg_type)
    if kind is None:
        return False
    device_id = str(event_data.get("device_id") or "")
    if not device_id:
        return False
    channel = event_data.get("channel_id")
    channel_key = "" if kind != "call" or channel is None else str(channel)
    now = time.monotonic()
    cutoff = now - _PUSH_DEDUP_WINDOW_SECONDS
    recent = runtime.recent_push_dedup
    for stale_key in [k for k, ts in recent.items() if ts < cutoff]:
        del recent[stale_key]
    dedup_key = (device_id, channel_key, kind)
    previous = recent.get(dedup_key)
    if previous is not None and previous >= cutoff:
        return True
    recent[dedup_key] = now
    return False


def _redact_url(value: str) -> str:
    """Drop the query string. Alarm picture URLs carry their authorization there."""
    parsed = urlsplit(value)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return value
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", ""))


def _redact_push_secrets(value: Any) -> Any:
    """Copy a push payload, replacing tokens and picture-url queries."""
    if isinstance(value, dict):
        return {
            key: (
                "***" if key in _PUSH_SECRET_KEYS and val else _redact_push_secrets(val)
            )
            for key, val in value.items()
        }
    if isinstance(value, list):
        return [_redact_push_secrets(item) for item in value]
    if isinstance(value, str) and value.startswith(("http://", "https://")):
        return _redact_url(value)
    return value


def _redacted_push_for_log(event_data: dict[str, Any]) -> dict[str, Any]:
    """Copy push fields for debug logs, including the raw body, minus secrets."""
    return _redact_push_secrets(event_data)


def _public_bus_event_data(event_data: dict[str, Any]) -> dict[str, Any]:
    """Build a sanitized HA bus payload without auth tokens or signed URL queries."""
    bus_data = dict(event_data)
    bus_data.pop("token", None)
    if "raw" in bus_data:
        bus_data["raw"] = _redact_push_secrets(bus_data["raw"])
    bus_data["event_category"] = alarm_event_category(event_data.get("msg_type"))
    return bus_data


def _notify_on_alarm_enabled(hass: HomeAssistant, event_data: dict[str, Any]) -> bool:
    """Return True unless this device's notify-on-alarm switch is off.

    Missing entity, unresolvable device key, or a non-off state (unknown /
    unavailable during coordinator failure) defaults to on so existing
    installs keep sending until the user turns a switch off.
    """
    registry = er.async_get(hass)
    device_key = resolve_ha_device_key(
        hass,
        event_data.get("device_id"),
        event_data.get("channel_id"),
        event_data.get("product_id"),
    )
    if device_key is None:
        return True
    entity_id = registry.async_get_entity_id(
        "switch", DOMAIN, f"{device_key}${PARAM_NOTIFY_ON_ALARM}"
    )
    if not entity_id:
        return True
    state = hass.states.get(entity_id)
    if state is None:
        return True
    return state.state != STATE_OFF


def _tag_list(raw: Any) -> list[str]:
    if isinstance(raw, str):
        parts = raw.replace("\uff0c", ",").split(",")
        return [part.strip() for part in parts if part.strip()]
    if isinstance(raw, list):
        return [str(tag).strip() for tag in raw if str(tag).strip()]
    return []


def _alarm_type_label(
    hass: HomeAssistant, language: str, msg_type: str | None
) -> str | None:
    """Map msg_type / IoT identifier to a localized label."""
    if not msg_type:
        return None
    label = selector_option_label(
        hass, language, "alarm_type", alarm_type_option_key(msg_type), ""
    )
    if label:
        return label
    if msg_type.startswith("e_"):
        label = selector_option_label(
            hass, language, "alarm_type", alarm_type_option_key(msg_type[2:]), ""
        )
        if label:
            return label
    return None


def _zoneinfo(tz_name: str | None) -> tzinfo:
    """Return a tzinfo for HA's configured zone, defaulting to UTC."""
    if not tz_name:
        return UTC
    try:
        return ZoneInfo(tz_name)
    except (ZoneInfoNotFoundError, ValueError):
        return UTC


def _format_wall_datetime(dt: datetime, tz: tzinfo) -> str:
    """Format a datetime as YYYY-MM-DD HH:MM:SS in tz.

    Naive values are treated as already in tz. Aware values are converted.
    """
    dt = dt.replace(tzinfo=tz) if dt.tzinfo is None else dt.astimezone(tz)
    return dt.strftime("%Y-%m-%d %H:%M:%S")


_COMPACT_TZ_SUFFIX_RE = re.compile(
    r"^(?P<time>\d{6}(?:\.\d+)?)(?P<tz>Z|[+-]\d{2}:?\d{2})$",
    re.IGNORECASE,
)


def _parse_compact_offset(offset: str) -> str:
    """Normalize a compact numeric offset for datetime.fromisoformat."""
    if offset.upper() == "Z":
        return "+00:00"
    if ":" in offset:
        return offset
    if len(offset) == 5:
        return f"{offset[:3]}:{offset[3:]}"
    if len(offset) == 3:
        return f"{offset}:00"
    return offset


def _format_notification_time(raw_time: Any, tz: tzinfo) -> str:
    """Normalize push timestamps for notification bodies."""
    if raw_time is None or raw_time == "":
        return ""
    if isinstance(raw_time, (int, float)):
        value = float(raw_time)
        if value > 1_000_000_000_000:
            value /= 1000.0
        if value > 1_000_000_000:
            try:
                return datetime.fromtimestamp(value, tz).strftime("%Y-%m-%d %H:%M:%S")
            except (OSError, OverflowError, ValueError):
                return str(raw_time)
        return str(raw_time)

    text = str(raw_time).strip()
    if not text:
        return ""
    if text.isdigit():
        return _format_notification_time(int(text), tz)

    if (
        len(text) == 8
        and text[2] == ":"
        and text[5] == ":"
        and text.replace(":", "").isdigit()
    ):
        return text

    # Compact IoT localTime: 20260817T143005 or 20260817T143005.000Z
    if "T" in text and "-" not in text.split("T", 1)[0]:
        date_part, time_part = text.split("T", 1)
        tz_suffix = ""
        time_core = time_part
        match = _COMPACT_TZ_SUFFIX_RE.match(time_part)
        if match:
            time_core = match.group("time")
            tz_suffix = match.group("tz")
        else:
            time_core = time_part.split(".", 1)[0]
        if (
            len(date_part) == 8
            and len(time_core) >= 6
            and date_part.isdigit()
            and time_core[:6].isdigit()
        ):
            if tz_suffix:
                iso_date = f"{date_part[0:4]}-{date_part[4:6]}-{date_part[6:8]}"
                iso_time = f"{time_core[0:2]}:{time_core[2:4]}:{time_core[4:6]}"
                candidate = f"{iso_date}T{iso_time}{_parse_compact_offset(tz_suffix)}"
                try:
                    parsed = datetime.fromisoformat(candidate)
                except ValueError:
                    return text
                return _format_wall_datetime(parsed, tz)
            try:
                naive = datetime(
                    int(date_part[0:4]),
                    int(date_part[4:6]),
                    int(date_part[6:8]),
                    int(time_core[0:2]),
                    int(time_core[2:4]),
                    int(time_core[4:6]),
                )
            except ValueError:
                return text
            return _format_wall_datetime(naive, tz)

    if "T" in text:
        candidate = text.replace("Z", "+00:00")
        try:
            parsed = datetime.fromisoformat(candidate)
        except ValueError:
            after = text.split("T", 1)[1]
            digits = "".join(ch for ch in after if ch.isdigit())
            if len(digits) >= 6:
                return f"{digits[0:2]}:{digits[2:4]}:{digits[4:6]}"
            return text
        return _format_wall_datetime(parsed, tz)

    return text


async def _async_build_notification_message(
    hass: HomeAssistant, event_data: dict[str, Any]
) -> tuple[str, str]:
    """Build a notification title and message from an event payload."""
    language = resolve_ui_language(hass.config.language)
    await translation.async_get_translations(
        hass, language, "selector", integrations={DOMAIN}
    )

    def notif(key: str, fallback: str, **values: str) -> str:
        template = selector_option_label(
            hass, language, "webhook_notification", key, fallback
        )
        return fill_template(template, fallback, **values)

    msg_type = event_data.get("msg_type")
    unknown_device = notif("unknown_device", "Unknown device")
    unknown_alarm = notif("unknown_alarm", "Alarm")
    device_name = (
        event_data.get("device_name") or event_data.get("device_id") or unknown_device
    )
    alarm_type = _alarm_type_label(hass, language, msg_type) or unknown_alarm
    time_str = _format_notification_time(
        event_data.get("time"), _zoneinfo(hass.config.time_zone)
    )

    title = notif("title", "Imou Life · {alarm_type}", alarm_type=alarm_type)
    message = notif("device", "Device: {device_name}", device_name=device_name)
    ha_device = resolve_ha_device_entry(
        hass,
        event_data.get("device_id"),
        event_data.get("channel_id"),
        event_data.get("product_id"),
    )
    if ha_device is not None and ha_device.area_id:
        area = ar.async_get(hass).async_get_area(ha_device.area_id)
        if area is not None and area.name:
            message += "\n" + notif(
                "area", "Location: {area_name}", area_name=area.name
            )
    if ha_device is not None and ha_device.labels:
        label_reg = lr.async_get(hass)
        label_names = sorted(
            name
            for label_id in ha_device.labels
            if (label := label_reg.async_get_label(label_id)) is not None
            and (name := label.name)
        )
        if label_names:
            message += "\n" + notif(
                "labels",
                "Labels: {labels}",
                labels=" / ".join(label_names),
            )
    if time_str:
        message += "\n" + notif("time", "Time: {time_str}", time_str=time_str)

    desc = event_data.get("desc")
    if desc and isinstance(desc, dict):
        desc_type = desc.get("type")
        if desc_type:
            message += "\n" + notif(
                "details", "Details: {desc_type}", desc_type=desc_type
            )
    labels = detection_labels(hass, language)
    seen = seen_line(labels, _tag_list(event_data.get("ai_tags")))
    if seen:
        message += "\n" + seen
    picture = event_data.get("ai_copywriting")
    if isinstance(picture, str) and (line := picture_line(labels, picture)):
        message += "\n" + line
    return title, message


async def _async_create_web_notification(
    hass: HomeAssistant,
    event_data: dict[str, Any],
    thumbnail_url: str,
    rendered: tuple[str, str] | None = None,
) -> None:
    """Show the decrypted still in the Home Assistant web notification drawer.

    Only called when the user picked a drawer target, so this stays opt-in
    like every other notification channel. One notification id per device
    keeps the drawer at the latest alarm per camera instead of growing without
    bound. The relative ``/local/`` path is right here: the browser is already
    on Home Assistant's own origin, and it does not need an external URL.
    """
    title, message = (
        rendered
        if rendered is not None
        else await _async_build_notification_message(hass, event_data)
    )
    device_key = (
        resolve_ha_device_key(
            hass,
            event_data.get("device_id"),
            event_data.get("channel_id"),
            event_data.get("product_id"),
        )
        or event_data.get("device_id")
        or "unknown"
    )
    persistent_notification.async_create(
        hass,
        f"![]({thumbnail_url})\n\n{message}",
        title=title,
        notification_id=f"{DOMAIN}_alarm_{device_key}",
    )


def _is_companion_notify(domain: str, service: str) -> bool:
    """Return True for Companion App notify.mobile_app_* services."""
    return domain == "notify" and service.startswith("mobile_app_")


def _is_web_drawer_notify(domain: str, service: str) -> bool:
    """Return True for services that post into the web notification drawer."""
    if domain == "notify" and service == "persistent_notification":
        return True
    return domain == "persistent_notification" and service == "create"


def _split_notify_target(target: str) -> tuple[str, str] | None:
    """Split a configured target into (domain, service); bare names are notify."""
    target = target.strip()
    if not target:
        return None
    if "." in target:
        domain, service = target.split(".", 1)
        return domain, service
    return "notify", target


def _has_web_drawer_target(notify_services: list[str]) -> bool:
    """Return True when a configured target writes to the web drawer."""
    for target in notify_services:
        parts = _split_notify_target(target)
        if parts is not None and _is_web_drawer_notify(*parts):
            return True
    return False


async def _async_send_notifications(
    hass: HomeAssistant,
    event_data: dict[str, Any],
    notify_services: list[str],
    thumbnail_url: str | None = None,
    skip_web_drawer: bool = False,
    rendered: tuple[str, str] | None = None,
) -> None:
    """Send alarm notifications to every configured target.

    A target is a ``domain.service`` pair; a bare name means ``notify.<name>``.
    Companion targets also get a link to the device page and the alarm picture,
    because only they understand those keys. Every other service receives the
    title and message alone.

    ``skip_web_drawer`` drops targets that would post a second, image-less copy
    into the drawer the caller has already filled with the decrypted still.
    """
    title, message = (
        rendered
        if rendered is not None
        else await _async_build_notification_message(hass, event_data)
    )
    ha_device = resolve_ha_device_entry(
        hass,
        event_data.get("device_id"),
        event_data.get("channel_id"),
        event_data.get("product_id"),
    )
    for svc in notify_services:
        parts = _split_notify_target(svc)
        if parts is None:
            continue
        svc_domain, svc_name = parts
        if skip_web_drawer and _is_web_drawer_notify(svc_domain, svc_name):
            _LOGGER.debug(
                "Skipping %s.%s: the alarm image already covers the web drawer",
                svc_domain,
                svc_name,
            )
            continue
        if entity_id := notify_entity_target(hass, svc):
            try:
                await hass.services.async_call(
                    "notify",
                    "send_message",
                    {"entity_id": entity_id, "message": message, "title": title},
                    blocking=False,
                )
                _LOGGER.debug("Sent alarm notification via %s", entity_id)
            except Exception:
                _LOGGER.exception("Failed to send alarm notification via %s", entity_id)
            continue
        service_data: dict[str, Any] = {"message": message, "title": title}
        if _is_companion_notify(svc_domain, svc_name):
            notify_data: dict[str, Any] = {}
            device_key = resolve_ha_device_key(
                hass,
                event_data.get("device_id"),
                event_data.get("channel_id"),
                event_data.get("product_id"),
            ) or event_data.get("device_id")
            if device_key:
                notify_data["group"] = f"{DOMAIN}_{device_key}"
            category = alarm_event_category(event_data.get("msg_type"))
            if category in _URGENT_ALARM_CATEGORIES:
                notify_data["channel"] = f"{DOMAIN}_urgent"
                notify_data["importance"] = "high"
                notify_data["push"] = {"interruption-level": "time-sensitive"}
            else:
                notify_data["channel"] = f"{DOMAIN}_alarm"
            if ha_device is not None:
                path = f"/config/devices/device/{ha_device.id}"
                notify_data["url"] = path
                notify_data["clickAction"] = path
            if thumbnail_url:
                notify_data["image"] = thumbnail_url
                # iOS reads "attachment" and ignores "image"; Android does the
                # opposite. content-type is a file extension, not a MIME type.
                notify_data["attachment"] = {
                    "url": thumbnail_url,
                    "content-type": "jpg",
                }
                _LOGGER.debug(
                    "Attaching alarm picture %s to %s.%s",
                    thumbnail_url,
                    svc_domain,
                    svc_name,
                )
            if notify_data:
                service_data["data"] = notify_data
        try:
            await hass.services.async_call(
                svc_domain,
                svc_name,
                service_data,
                blocking=False,
            )
            _LOGGER.debug("Sent alarm notification via %s.%s", svc_domain, svc_name)
        except Exception:
            _LOGGER.exception(
                "Failed to send alarm notification via %s.%s", svc_domain, svc_name
            )


def _get_entry_and_runtime(
    hass: HomeAssistant, webhook_id: str
) -> tuple[ConfigEntry, ImouRuntimeData] | None:
    """Return the loaded config entry and runtime data owning webhook_id."""
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.data.get(PARAM_WEBHOOK_ID) != webhook_id:
            continue
        if (runtime := get_runtime_data(entry)) is not None:
            return entry, runtime
    _LOGGER.debug(
        "No loaded Imou config entry for webhook_id %s…",
        webhook_id[:4],
    )
    return None


def _devices_by_key(runtime: ImouRuntimeData) -> dict[str, ImouHaDevice] | None:
    """Return coordinator devices keyed like Imou Life entities."""
    coordinator = runtime.coordinator
    devices_by_key = getattr(coordinator, "devices_by_key", None)
    if isinstance(devices_by_key, dict):
        return devices_by_key
    devices = getattr(coordinator, "devices", None)
    if not isinstance(devices, list):
        return None
    return {imou_life_device_key(d): d for d in devices}


def _resolve_imou_ha_device_for_push(
    runtime: ImouRuntimeData, event_data: dict[str, Any]
) -> ImouHaDevice | None:
    """Match a normalized push to the coordinator's ImouHaDevice, if any."""
    devices_by_key = _devices_by_key(runtime)
    if not devices_by_key:
        return None
    for key in imou_life_device_keys_from_ids(
        event_data.get("device_id"),
        event_data.get("channel_id"),
        event_data.get("product_id"),
    ):
        device = devices_by_key.get(key)
        if device is not None:
            return device
    for device in devices_by_key.values():
        if device.device_id == event_data.get("device_id"):
            return device
    return None


def _accepted_push(entry: ConfigEntry, msg_type: str | None) -> bool:
    """Accept v2 capability events, allowlisted legacy call/lock alarms, and status."""
    if (
        is_v2_property_report(msg_type)
        or is_v2_capability_event_id(msg_type)
        or _is_legacy_compat_alarm(msg_type)
    ):
        return event_push_type_active(entry, EVENT_PUSH_TYPE_CAPABILITY_EVENT)
    if msg_type in ("online", "offline"):
        return event_push_type_active(entry, EVENT_PUSH_TYPE_DEVICE_STATUS)
    return False


def _is_security_alarm(msg_type: str | None) -> bool:
    """Return True for alarm-class pushes that fire EVENT_IMOU_ALARM."""
    if _is_legacy_compat_alarm(msg_type):
        return True
    if not is_v2_capability_event_id(msg_type):
        return False
    return msg_type not in ("online", "offline", "device.property.report")


def _v2_capability_event_allowed(ha_device: ImouHaDevice | None, event_id: str) -> bool:
    """Gate V2 pushes on capabilities, falling back to page ids when absent."""
    if ha_device is None:
        return True
    if ha_device.capability_set is not None:
        events = ha_device.capability_set.events
        if events:
            return v2_capability_event_permitted(events, event_id)
    if ha_device.capability_ids is not None:
        return event_id in ha_device.capability_ids
    return True


def _apply_property_push_values(
    runtime: ImouRuntimeData,
    event_data: dict[str, Any],
    values: dict[str, Any],
    label: str,
    *,
    require_capability: bool = False,
) -> None:
    """Write property values from iotProperty or property report onto a device."""
    if not values:
        _LOGGER.debug(
            "%s with no properties for %s", label, event_data.get("device_id")
        )
        return
    device = _resolve_imou_ha_device_for_push(runtime, event_data)
    if device is None or (
        require_capability
        and device.capability_ids is None
        and device.capability_set is None
    ):
        return
    coordinator = runtime.coordinator
    if coordinator.device_manager.apply_property_values(device, values):
        coordinator.async_update_listeners()


def _apply_v2_property_report_push(
    runtime: ImouRuntimeData, event_data: dict[str, Any]
) -> None:
    """Write V2 propertyId keys from device.property.report onto the matching device."""
    raw = event_data.get("raw")
    values = v2_property_report_values(raw if isinstance(raw, dict) else {})
    _apply_property_push_values(
        runtime,
        event_data,
        values,
        "device.property.report",
        require_capability=True,
    )


def _async_publish_alarm(
    hass: HomeAssistant, runtime: ImouRuntimeData, event_data: dict[str, Any]
) -> None:
    """Fire the alarm, or keep it until entities have subscribed."""
    if runtime.push_ready:
        hass.bus.async_fire(EVENT_IMOU_ALARM, event_data)
        return
    if len(runtime.pending_alarms) >= _PENDING_ALARM_LIMIT:
        runtime.pending_alarms.pop(0)
    runtime.pending_alarms.append(dict(event_data))


def async_flush_pending_alarms(hass: HomeAssistant, runtime: ImouRuntimeData) -> None:
    """Deliver alarms that arrived while platforms were still starting."""
    pending = runtime.pending_alarms
    runtime.pending_alarms = []
    for event_data in pending:
        hass.bus.async_fire(EVENT_IMOU_ALARM, event_data)


async def _async_dispatch_imou_push_bound(
    hass: HomeAssistant,
    entry: ConfigEntry,
    runtime: ImouRuntimeData,
    event_data: dict[str, Any],
) -> None:
    """Run one push dispatch under the per-entry concurrency cap."""
    async with runtime.push_dispatch_sema:
        await _async_dispatch_imou_push(hass, entry, runtime, event_data)


async def _async_dispatch_imou_push(
    hass: HomeAssistant,
    entry: ConfigEntry,
    runtime: ImouRuntimeData,
    event_data: dict[str, Any],
) -> None:
    """Classify, update entities, fire events, and notify after webhook ACK."""
    try:
        msg_type = event_data.get("msg_type")
        runtime.record_push_msg(msg_type)
        is_alarm = _is_security_alarm(msg_type)
        if is_v2_property_report(msg_type):
            _apply_v2_property_report_push(runtime, event_data)
        elif msg_type in ("online", "offline"):
            device = _resolve_imou_ha_device_for_push(runtime, event_data)
            if device is not None:
                runtime.coordinator.device_manager.apply_online_status(
                    device, msg_type == "online"
                )
                runtime.coordinator.async_update_listeners()
        bus_event_data = _public_bus_event_data(event_data)
        hass.bus.async_fire(EVENT_IMOU_EVENT, bus_event_data)
        if is_alarm:
            # Fire entities and automations immediately instead of blocking on
            # alarm-picture download/decryption over the network.
            _async_publish_alarm(hass, runtime, bus_event_data)
            category = bus_event_data["event_category"]
            if category not in _NON_RECORDING_ALARM_CATEGORIES:
                await async_maybe_record_from_alarm(hass, entry, event_data)
            thumbnail_local = await async_maybe_decrypt_thumbnail(
                hass, entry, runtime, event_data
            )
            if thumbnail_local:
                event_data["thumbnail_path"] = thumbnail_local
                async_dispatcher_send(
                    hass,
                    SIGNAL_IMOU_ALARM_THUMBNAIL,
                    {
                        "device_id": event_data.get("device_id"),
                        "channel_id": event_data.get("channel_id"),
                        "product_id": event_data.get("product_id"),
                        "thumbnail_path": thumbnail_local,
                    },
                )
            _LOGGER.debug(
                "Alarm thumbnail for %s: %s",
                event_data.get("device_id"),
                thumbnail_local or "none",
            )
            if _notify_on_alarm_enabled(hass, event_data):
                web_notified = False
                want_web = bool(
                    thumbnail_local and _has_web_drawer_target(runtime.notify_services)
                )
                rendered = (
                    await _async_build_notification_message(hass, event_data)
                    if (want_web or runtime.notify_services)
                    else None
                )
                if want_web and thumbnail_local:
                    await _async_create_web_notification(
                        hass, event_data, thumbnail_local, rendered=rendered
                    )
                    web_notified = True
                if runtime.notify_services:
                    public_thumb = (
                        public_media_url(hass, thumbnail_local)
                        if thumbnail_local
                        else None
                    )
                    await _async_send_notifications(
                        hass,
                        event_data,
                        runtime.notify_services,
                        public_thumb,
                        skip_web_drawer=web_notified,
                        rendered=rendered,
                    )
    except Exception:
        _LOGGER.exception("Failed while processing accepted Imou webhook push")


async def async_handle_imou_webhook(
    hass: HomeAssistant,
    webhook_id: str,
    request: web.Request,
) -> web.Response:
    """Handle alarm/event push messages from Imou Open Platform."""
    try:
        payload = await request.json()
    except Exception as err:
        _LOGGER.warning("Invalid Imou webhook payload: %s", err)
        return web.Response(status=200, text="ok")

    if not isinstance(payload, dict):
        _LOGGER.warning("Unexpected Imou webhook payload type: %s", type(payload))
        return web.Response(status=200, text="ok")

    _LOGGER.debug("Received Imou webhook body: %s", _redact_push_secrets(payload))

    event_data = normalize_push_payload(payload)
    device_id = event_data.get("device_id")
    msg_type_raw = event_data.get("msg_type")
    if is_v2_property_report(msg_type_raw) and not isinstance(
        payload.get("properties"), dict
    ):
        _LOGGER.debug(
            "Ignoring property report with invalid properties for %s", device_id
        )
        return web.Response(status=200, text="ok")
    _LOGGER.debug("Parsed Imou push: %s", _redacted_push_for_log(event_data))

    # Check: is push enabled? If user disabled it, silently ignore.
    # Prefer entry.options over runtime: options are saved before reload, and
    # the cloud may already POST while setup is still finishing.
    entry_and_runtime = _get_entry_and_runtime(hass, webhook_id)
    if entry_and_runtime is None:
        return web.Response(status=200, text="ok")
    entry, runtime = entry_and_runtime
    if not entry.options.get(PARAM_ENABLE_EVENT_PUSH):
        _LOGGER.debug("Push is disabled, ignoring event")
        runtime.record_unhandled_push("push_disabled", msg_type_raw)
        return web.Response(status=200, text="ok")

    if not _accepted_push(entry, msg_type_raw):
        _LOGGER.debug(
            "Ignoring push %r (not an accepted v2 capability event or device status)",
            msg_type_raw,
        )
        runtime.record_unhandled_push("type_not_accepted", msg_type_raw)
        return web.Response(status=200, text="ok")

    # Filter: None = all devices; [] = none; otherwise allow-list.
    # Prefer entry.options over runtime so a just-saved selection applies
    # before the full reload finishes (same race as enable_event_push).
    if device_id and device_id in get_excluded_device_ids(entry):
        _LOGGER.debug("Ignoring push from excluded device %s", device_id)
        runtime.record_unhandled_push("excluded_device", msg_type_raw)
        return web.Response(status=200, text="ok")

    selected_devices = get_selected_device_ids(entry)
    if selected_devices is not None and (
        not device_id or device_id not in selected_devices
    ):
        _LOGGER.debug(
            "Ignoring push from unselected device %s (selected: %s)",
            device_id,
            selected_devices,
        )
        runtime.record_unhandled_push("unselected_device", msg_type_raw)
        return web.Response(status=200, text="ok")

    msg_type = event_data.get("msg_type")
    if msg_type in ("online", "offline"):
        # Online / offline update device state and do not need a lens row.
        entry.async_create_background_task(
            hass,
            _async_dispatch_imou_push_bound(hass, entry, runtime, event_data),
            name=f"{DOMAIN}_webhook_dispatch_{entry.entry_id}",
        )
        return web.Response(status=200, text="ok")

    ha_device_name = resolve_ha_device_name(
        hass,
        event_data.get("device_id"),
        channel_id=event_data.get("channel_id"),
        product_id=event_data.get("product_id"),
    )
    if not ha_device_name:
        ha_device = _resolve_imou_ha_device_for_push(runtime, event_data)
        ha_device_name = getattr(ha_device, "device_name", None)
    if not ha_device_name:
        _LOGGER.debug(
            "Ignoring push with no Home Assistant device for %s (msg_type=%s)",
            device_id,
            event_data.get("msg_type"),
        )
        runtime.record_unhandled_push("no_ha_device", msg_type)
        return web.Response(status=200, text="ok")

    event_data["device_name"] = ha_device_name

    if is_v2_capability_event_id(msg_type):
        ha_device = _resolve_imou_ha_device_for_push(runtime, event_data)
        if not _v2_capability_event_allowed(ha_device, str(msg_type)):
            _LOGGER.debug(
                "Ignoring V2 event not in device capability list for %s: %s",
                device_id,
                msg_type,
            )
            runtime.record_unhandled_push("capability_not_allowed", msg_type)
            return web.Response(status=200, text="ok")

    if _is_duplicate_compat_push(runtime, event_data, msg_type):
        _LOGGER.debug(
            "Ignoring duplicate push for %s: %s",
            device_id,
            msg_type,
        )
        runtime.record_unhandled_push("duplicate", msg_type)
        return web.Response(status=200, text="ok")

    # ACK first so Imou does not stop pushing while we resolve/notify. The task is
    # tied to the entry so it cannot outlive the runtime data it holds.
    entry.async_create_background_task(
        hass,
        _async_dispatch_imou_push_bound(hass, entry, runtime, event_data),
        name=f"{DOMAIN}_webhook_dispatch_{entry.entry_id}",
    )
    return web.Response(status=200, text="ok")


def async_register_imou_webhook(hass: HomeAssistant, webhook_id: str) -> str:
    """Register HA webhook and return the external URL."""
    # A setup attempt that failed after registering leaves the handler behind,
    # and re-registering the same id raises. Drop any stale handler first.
    webhook.async_unregister(hass, webhook_id)
    webhook.async_register(
        hass,
        DOMAIN,
        "Imou Life Event Push",
        webhook_id,
        async_handle_imou_webhook,
    )
    try:
        return webhook.async_generate_url(hass, webhook_id)
    except Exception:
        _LOGGER.warning(
            "Could not generate external webhook URL. "
            "Please set webhook_url manually in integration options."
        )
        return ""


def async_unregister_imou_webhook(hass: HomeAssistant, webhook_id: str) -> None:
    """Unregister HA webhook."""
    webhook.async_unregister(hass, webhook_id)
