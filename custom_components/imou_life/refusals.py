"""Remember permanent write refusals for the life of a config entry.

When the cloud answers with an unsupported-device code, repeating the same
control only burns Open API quota. Session-scoped memory skips those calls
until Home Assistant reloads the entry.
"""

from __future__ import annotations

import logging
from typing import Any

_LOGGER = logging.getLogger(__name__)

# Device-side permanent refusals (same family pyimouapi2 already skips on reads).
PERMANENT_WRITE_API_CODES = frozenset({"DV1026", "DV1049"})


class WriteRefusalMemory:
    """Per-device, per-entity write refusals for one coordinator."""

    def __init__(self) -> None:
        """Initialize empty refusal map."""
        self._refused: dict[tuple[str, str], str] = {}

    def remember(self, device_key: str, entity_type: str, api_code: str) -> None:
        """Record a permanent refusal."""
        key = (device_key, entity_type)
        if key in self._refused:
            return
        self._refused[key] = api_code
        _LOGGER.debug(
            "Remembering write refusal device=%s entity=%s code=%s",
            device_key,
            entity_type,
            api_code,
        )

    def is_refused(self, device_key: str, entity_type: str) -> bool:
        """Return True when this control was permanently refused."""
        return (device_key, entity_type) in self._refused

    def reason(self, device_key: str, entity_type: str) -> str | None:
        """Return the stored API code, if any."""
        return self._refused.get((device_key, entity_type))

    def as_diagnostics(self) -> list[dict[str, Any]]:
        """Return a redaction-safe summary for diagnostics dumps."""
        return [
            {
                "device_key": device_key,
                "entity_type": entity_type,
                "api_code": api_code,
            }
            for (device_key, entity_type), api_code in sorted(self._refused.items())
        ]


def is_permanent_write_refusal(api_code: str | None) -> bool:
    """Return True when the API code means do not retry this control."""
    return api_code in PERMANENT_WRITE_API_CODES
