"""Constants."""

from homeassistant.const import Platform
from pyimouapi2.ha_device import ImouHaDevice

# Internal constants
DOMAIN = "imou_life"
UPDATE_TIMEOUT = 300
PUSH_DISPATCH_LIMIT = 8

# Listing the account costs a paged request plus one detail round trip per iot
# device, and every object it builds is dropped for devices we already know. It
# only exists to notice devices being added or removed, so it runs on its own
# slow clock instead of on every status poll.
DISCOVERY_INTERVAL = 600


def imou_life_device_key(device: ImouHaDevice) -> str:
    """Stable device registry / unique_id prefix (legacy semantics)."""
    key = imou_life_device_key_from_ids(
        device.device_id, device.channel_id, device.product_id
    )
    if key is None:
        return f"{device.device_id}_{device.channel_id or device.product_id}"
    return key


def imou_life_device_key_from_ids(
    device_id: str | None,
    channel_id: object | None,
    product_id: str | None,
) -> str | None:
    """Build the preferred device registry key from API ids.

    Cameras register as ``{device_id}_{channel_id}`` (channel 0 is kept).
    Channel-less IoT accessories use ``{device_id}_{product_id}``. Push
    lookup uses ``imou_life_device_keys_from_ids``, which tries the product
    key first so a spurious monitor.channel does not steal the accessory.
    """
    if not device_id:
        return None
    if channel_id is not None:
        return f"{device_id}_{channel_id}"
    if product_id is not None and product_id != "":
        return f"{device_id}_{product_id}"
    return f"{device_id}_0"


def imou_life_device_keys_from_ids(
    device_id: str | None,
    channel_id: object | None,
    product_id: str | None,
) -> list[str]:
    """Return candidate registry keys for an Imou push.

    Order:
    1. Product-based key (IoT accessory). ``iotEvent`` often includes
       ``monitor.channel=0``, which would otherwise match the parent camera.
    2. Channel-based key (IPC / multi-lens channel from the push)
    3. Primary channel ``0`` when the push omitted channel_id — multi-lens
       devices are registered per channel (``did_0``, ``did_1``, …), not as
       ``did_pid``, so a missing channel still resolves to the main lens.
    """
    if not device_id:
        return []
    keys: list[str] = []
    if product_id is not None and product_id != "":
        keys.append(f"{device_id}_{product_id}")
    if channel_id is not None:
        key = f"{device_id}_{channel_id}"
        if key not in keys:
            keys.append(key)
    if channel_id is None:
        zero = f"{device_id}_0"
        if zero not in keys:
            keys.append(zero)
    return keys


# Configuration definitions
CONF_API_URL_INTL = "openapi.easy4ip.com"
CONF_API_URL_SG = "openapi-sg.easy4ip.com"
CONF_API_URL_OR = "openapi-or.easy4ip.com"
CONF_API_URL_FK = "openapi-fk.easy4ip.com"
CONF_API_URL_HZ = "openapi.lechange.cn"

API_URL_REGIONS: dict[str, str] = {
    "intl": CONF_API_URL_INTL,
    "sg": CONF_API_URL_SG,
    "eu": CONF_API_URL_FK,
    "na": CONF_API_URL_OR,
    "cn": CONF_API_URL_HZ,
}

# Login UI offers International and China only; legacy region keys remain in
# API_URL_REGIONS.
API_URL_LOGIN_REGIONS: dict[str, str] = {
    "intl": CONF_API_URL_INTL,
    "cn": CONF_API_URL_HZ,
}

_API_URL_REGION_BY_HOSTNAME = {
    hostname: region for region, hostname in API_URL_REGIONS.items()
}

DEFAULT_API_URL_REGION = "intl"


def api_url_from_region(region: str) -> str:
    """Map a config-flow region key to the stored API hostname."""
    return API_URL_REGIONS.get(region, CONF_API_URL_INTL)


def api_url_region_from_value(value: str) -> str:
    """Return a region key for the login selector from stored or submitted value."""
    if value in API_URL_REGIONS:
        return value
    return _API_URL_REGION_BY_HOSTNAME.get(value, DEFAULT_API_URL_REGION)


CONF_HD = "HD"
CONF_SD = "SD"

CONF_HTTPS = "https"


# parameters:
PARAM_API_URL = "api_url"
PARAM_APP_ID = "app_id"
PARAM_APP_SECRET = "app_secret"
PARAM_WEBHOOK_ID = "webhook_id"
PARAM_WEBHOOK_URL = "webhook_url"
PARAM_SELECTED_DEVICES = "selected_devices"
PARAM_EXCLUDED_DEVICES = "excluded_devices"
PARAM_ENABLE_EVENT_PUSH = "enable_event_push"
PARAM_EVENT_PUSH_TYPES = "event_push_types"
PARAM_COMPAT_ALARM_ADDED = "compat_alarm_flag_added"
OPT_CAPABILITY_EVENT_SYNCED = "capability_event_cloud_synced"
OPT_COMPAT_ALARM_SYNCED = "compat_alarm_cloud_synced"
PARAM_NOTIFY_SERVICES = "notify_services"
PARAM_SNAP_DETECT = "snap_detect"
SERVICE_DEVICE_SNAP_DETECT = "device_snap_detect"
SERVICE_SEARCH_AI_ALARMS = "search_ai_alarms"
SERVICE_REFRESH_AI_INSIGHT_BRIEFING = "refresh_ai_insight_briefing"
PARAM_INSIGHT_WORKBENCH_DEVICE = "insight_workbench_device"
PARAM_INSIGHT_SEARCH_RESULT = "insight_search_result"
PARAM_INSIGHT_BRIEFING = "insight_briefing"
PARAM_AI_INSIGHT_TRIAL = "ai_insight_trial"
PARAM_TRIAL_CONTACT_URL = "trial_contact_url"
DEFAULT_INSIGHT_LOOKBACK_DAYS = 7
DEFAULT_INSIGHT_BRIEFING_DAYS = 1
EVENT_AI_INSIGHT_TRIAL = f"{DOMAIN}_ai_insight_trial"
PARAM_NOTIFY_ON_ALARM = "notify_on_alarm"
PARAM_ATTACH_DECRYPTED_THUMBNAIL = "attach_decrypted_thumbnail"
PARAM_DEFAULT_DEVICE_PASSWORD = "default_device_password"
PARAM_DEVICE_PASSWORDS = "device_passwords"
PARAM_LOCAL_EVENT_RECORD = "local_event_record"
PARAM_LOCAL_RECORD_DURATION = "local_record_duration"
DEFAULT_LOCAL_RECORD_DURATION = 60
# Always sync pushes to the Imou app as well as HA (setMessageCallback basePush).
BASE_PUSH_ALWAYS = "1"
PARAM_MOTION_DETECT = "motion_detect"
PARAM_MOTION = "motion"
MOTION_OFF_DELAY = 15
PARAM_CALL = "call"
PARAM_DETECTION = "detection"
PARAM_ALARM_PICTURE = "alarm_picture"
PARAM_SIREN = "siren"
PARAM_LOCK = "lock"
SIREN_OFF_DELAY = 15
WHITE_LIGHT_OFF_DELAY = 30
PARAM_STATUS = "status"
PARAM_AI_INSIGHT_STATUS = "ai_insight_status"
PARAM_AI_INSIGHT_CLOUD_STORAGE_STATUS = "ai_insight_cloud_storage_status"
PARAM_CLOUD_STORAGE_STATUS = "cloud_storage_status"
AI_INSIGHT_STATUS_OPTIONS = ("active", "paused", "inactive", "unavailable")
AI_INSIGHT_CLOUD_STORAGE_STATUS_OPTIONS = (
    "active",
    "paused",
    "inactive",
    "unavailable",
)
CLOUD_STORAGE_STATUS_OPTIONS = AI_INSIGHT_STATUS_OPTIONS
PARAM_STORAGE_USED = "storage_used"
PARAM_HEADER_DETECT = "header_detect"
PARAM_ALARM_PIR = "alarm_pir"
PARAM_PET_DETECT = "pet_detect"
PARAM_FRAME_REVERSE = "frame_reverse"
PARAM_WIDE_DYNAMIC = "wide_dynamic"
PARAM_SMART_TRACK = "smart_track"
PARAM_PLAY_SOUND = "play_sound"
PARAM_LINKAGE_SIREN = "linkage_siren"
PARAM_LINKAGE_WHITE_LIGHT = "linkage_white_light"
PARAM_AB_ALARM_SOUND = "ab_alarm_sound"
PARAM_CLOSE_CAMERA = "close_camera"
PARAM_WHITE_LIGHT = "white_light"
PARAM_BULB = "bulb"
PARAM_AUDIO_ENCODE_CONTROL = "audio_encode_control"
PARAM_LIGHT = "light"
PARAM_PLUG_SWITCH = "switch"
PARAM_NIGHT_VISION_MODE = "night_vision_mode"
PARAM_MODE = "mode"
PARAM_DEVICE_VOLUME = "device_volume"
PARAM_COLLECTION_POINT = "collection_point"
PARAM_CURRENT_OPTION = "current_option"
PARAM_OPTIONS = "options"
PARAM_RESTART_DEVICE = "restart_device"
PARAM_ENABLE_POLLING = "enable_polling"
PARAM_UPDATE_INTERVAL = "update_interval"
DEFAULT_UPDATE_INTERVAL = 300
PARAM_DORMANT_WRITE_RETRY_WAIT = "dormant_write_retry_wait_seconds"
DEFAULT_DORMANT_WRITE_RETRY_WAIT = 5
DORMANT_WRITE_RETRY_WAIT_MIN = 5
DORMANT_WRITE_RETRY_WAIT_MAX = 60
PARAM_DOWNLOAD_SNAP_WAIT_TIME = "download_snap_wait_time"
PARAM_LIVE_RESOLUTION = "live_resolution"
PARAM_PTZ = "ptz"
PARAM_COUNT_DOWN_SWITCH = "count_down_switch"
COUNT_DOWN_MAX_MINUTES = 1440
PARAM_OVERCHARGE_SWITCH = "overcharge_switch"
OVERCHARGE_MIN_WATTS = 5
OVERCHARGE_MAX_WATTS_DEFAULT = 2500

# event push — selector keys (hassfest: [a-z0-9-_]+) map to Imou API callbackFlag values
EVENT_PUSH_TYPE_CAPABILITY_EVENT = "capability_event"
EVENT_PUSH_TYPE_ALARM = "alarm"
EVENT_PUSH_TYPE_DEVICE_STATUS = "device_status"
EVENT_PUSH_TYPE_IOT = "iot"
# Legacy keys — stripped on save; never shown in Configure UI
EVENT_PUSH_TYPE_NUMBERSTAT = "numberstat"
EVENT_PUSH_TYPE_FACE_ANALYSIS = "face_analysis"

EVENT_PUSH_TYPE_OPTIONS_ALWAYS = (
    EVENT_PUSH_TYPE_CAPABILITY_EVENT,
    EVENT_PUSH_TYPE_DEVICE_STATUS,
)

# Selector in options UI offers only the two types managed by this integration.
EVENT_PUSH_TYPE_OPTIONS = EVENT_PUSH_TYPE_OPTIONS_ALWAYS

LEGACY_EVENT_PUSH_TYPES_DROP = frozenset(
    {
        EVENT_PUSH_TYPE_NUMBERSTAT,
        EVENT_PUSH_TYPE_FACE_ANALYSIS,
        EVENT_PUSH_TYPE_ALARM,
        EVENT_PUSH_TYPE_IOT,
    }
)

CALLBACK_FLAG_CAPABILITY_EVENT = "capabilityEvent"
CALLBACK_FLAG_ALARM = "alarm"
CALLBACK_FLAG_DEVICE_STATUS = "deviceStatus"
CALLBACK_FLAG_IOT = "iot"
CALLBACK_FLAG_NUMBERSTAT = "numberstat"
CALLBACK_FLAG_FACE_ANALYSIS = "faceAnalysis"

HA_CALLBACK_FLAGS = frozenset(
    {CALLBACK_FLAG_CAPABILITY_EVENT, CALLBACK_FLAG_DEVICE_STATUS}
)

EVENT_PUSH_TYPE_TO_CALLBACK_FLAG: dict[str, str] = {
    EVENT_PUSH_TYPE_CAPABILITY_EVENT: CALLBACK_FLAG_CAPABILITY_EVENT,
    EVENT_PUSH_TYPE_ALARM: CALLBACK_FLAG_ALARM,
    EVENT_PUSH_TYPE_DEVICE_STATUS: CALLBACK_FLAG_DEVICE_STATUS,
    EVENT_PUSH_TYPE_IOT: CALLBACK_FLAG_IOT,
    EVENT_PUSH_TYPE_NUMBERSTAT: CALLBACK_FLAG_NUMBERSTAT,
    EVENT_PUSH_TYPE_FACE_ANALYSIS: CALLBACK_FLAG_FACE_ANALYSIS,
}

CALLBACK_FLAG_TO_EVENT_PUSH_TYPE: dict[str, str] = {
    v: k for k, v in EVENT_PUSH_TYPE_TO_CALLBACK_FLAG.items()
}

# Configure UI: multi-select starts with nothing checked; user chooses explicitly.
DEFAULT_EVENT_PUSH_TYPES: list[str] = []

EVENT_PUSH_TYPES_ALL = (
    EVENT_PUSH_TYPE_CAPABILITY_EVENT,
    EVENT_PUSH_TYPE_DEVICE_STATUS,
)


def event_push_types_to_callback_flags(types: list[str]) -> list[str]:
    """Map config option values to Imou API callbackFlag strings."""
    flags: list[str] = []
    for value in types:
        if value in (CALLBACK_FLAG_NUMBERSTAT, CALLBACK_FLAG_FACE_ANALYSIS):
            continue
        if value in EVENT_PUSH_TYPE_TO_CALLBACK_FLAG:
            flags.append(EVENT_PUSH_TYPE_TO_CALLBACK_FLAG[value])
        else:
            flags.append(value)
    return flags


def event_push_selector_options(
    account_callback_flags: set[str] | None = None,
) -> list[str]:
    """Build Configure selector keys: only the two Home Assistant flags."""
    del account_callback_flags
    return list(EVENT_PUSH_TYPE_OPTIONS_ALWAYS)


def checked_ha_push_types(*, push_enabled: bool, account_flags: set[str]) -> list[str]:
    """Boxes to show. A disabled push offers both. An enabled push shows the cloud."""
    if not push_enabled:
        return [EVENT_PUSH_TYPE_CAPABILITY_EVENT, EVENT_PUSH_TYPE_DEVICE_STATUS]
    checked: list[str] = []
    if CALLBACK_FLAG_CAPABILITY_EVENT in account_flags:
        checked.append(EVENT_PUSH_TYPE_CAPABILITY_EVENT)
    if CALLBACK_FLAG_DEVICE_STATUS in account_flags:
        checked.append(EVENT_PUSH_TYPE_DEVICE_STATUS)
    return checked


def merge_callback_flags(existing: set[str], selected_types: list[str]) -> set[str]:
    """Replace only the two Home Assistant flags inside an account flag set."""
    selected = (
        set(event_push_types_to_callback_flags(selected_types)) & HA_CALLBACK_FLAGS
    )
    return (set(existing) - HA_CALLBACK_FLAGS) | selected


def apply_ha_callback_flags(
    existing: set[str],
    selected_types: list[str],
    *,
    compat_alarm_added: bool = False,
) -> tuple[set[str], bool]:
    """Merge HA flags and manage the companion alarm flag for call/lock pushes.

    Returns ``(merged_flags, next_compat_alarm_added)``. While the platform
    still delivers doorbell calls (``callEvent``) and lock events (``unlock``)
    only under the legacy ``alarm`` flag, enabling ``capabilityEvent`` ensures
    ``alarm`` is also subscribed on the cloud. Only a flag added by HA is
    removed again when the user disables capability events or event push.
    """
    merged = merge_callback_flags(existing, selected_types)
    if CALLBACK_FLAG_CAPABILITY_EVENT in merged:
        if CALLBACK_FLAG_ALARM not in merged:
            merged.add(CALLBACK_FLAG_ALARM)
            return merged, True
        return merged, compat_alarm_added
    if compat_alarm_added:
        merged.discard(CALLBACK_FLAG_ALARM)
    return merged, False


def sanitize_event_push_types(types: list[str]) -> list[str]:
    """Drop legacy UI keys and unknown strings that map only to removed flags."""
    allowed = set(EVENT_PUSH_TYPE_OPTIONS_ALWAYS)
    return [value for value in types if value in allowed]


def migrate_legacy_event_push_types(types: list[str]) -> list[str]:
    """Map a 1.x alarm subscription to device capability events when needed."""
    had_legacy_alarm = any(
        value in (EVENT_PUSH_TYPE_ALARM, CALLBACK_FLAG_ALARM) for value in types
    )
    migrated = sanitize_event_push_types(types)
    if had_legacy_alarm and EVENT_PUSH_TYPE_CAPABILITY_EVENT not in migrated:
        migrated = [EVENT_PUSH_TYPE_CAPABILITY_EVENT, *migrated]
    return migrated


def callback_flags_to_event_push_types(flags: list[str]) -> list[str]:
    """Map stored values to hassfest-safe selector option keys."""
    types: list[str] = []
    for value in flags:
        mapped = CALLBACK_FLAG_TO_EVENT_PUSH_TYPE.get(value, value)
        if mapped in EVENT_PUSH_TYPE_OPTIONS_ALWAYS:
            types.append(mapped)
    return types


EVENT_IMOU_EVENT = f"{DOMAIN}_event"
EVENT_IMOU_ALARM = f"{DOMAIN}_alarm"
SIGNAL_IMOU_ALARM_THUMBNAIL = f"{DOMAIN}_alarm_thumbnail"

# service
SERVICE_CONTROL_MOVE_PTZ = "control_move_ptz"
SERVICE_CONTROL_LOCATION_PTZ = "control_location_ptz"
ATTR_PTZ_HORIZONTAL = "horizontal"
ATTR_PTZ_VERTICAL = "vertical"
ATTR_PTZ_ZOOM = "zoom"


PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.ALARM_CONTROL_PANEL,
    Platform.BUTTON,
    Platform.CAMERA,
    Platform.EVENT,
    Platform.IMAGE,
    Platform.LIGHT,
    Platform.LOCK,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SIREN,
    Platform.SWITCH,
    Platform.NUMBER,
]
