"""Backup Home Assistant registries before identity-changing migrations.

Copy ``core.config_entries``, ``core.device_registry``, and
``core.entity_registry`` out of ``.storage``. If the copy fails, the caller
must abort the migration — rolling back without these files is not safe.
"""

from __future__ import annotations

import logging
import shutil
from datetime import UTC, datetime
from pathlib import Path

from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

REGISTRY_FILES = (
    "core.config_entries",
    "core.device_registry",
    "core.entity_registry",
)


def registry_backup_dir_name(when: datetime | None = None) -> str:
    """Return a directory name stamped with the backup time."""
    stamp = (when or datetime.now(UTC)).strftime("%Y%m%d-%H%M%S")
    return f"imou_life-pre-migrate-backup-{stamp}"


def async_backup_registries(hass: HomeAssistant) -> Path | None:
    """Copy the three registry files; return the backup path or None on failure.

    Safe to call from the event loop: the copy is small and synchronous. A
    failure must stop the migration that asked for the backup.
    """
    storage = Path(hass.config.path(".storage"))
    backup_root = Path(hass.config.path(registry_backup_dir_name()))
    try:
        backup_root.mkdir(parents=True, exist_ok=False)
        for name in REGISTRY_FILES:
            src = storage / name
            if not src.is_file():
                raise FileNotFoundError(str(src))
            shutil.copy2(src, backup_root / name)
    except OSError as err:
        _LOGGER.error(
            "Could not backup registries before Imou Life migration: %s", err
        )
        if backup_root.exists():
            shutil.rmtree(backup_root, ignore_errors=True)
        return None
    _LOGGER.warning(
        "Imou Life registry backup written to %s (restore only with HA stopped)",
        backup_root,
    )
    return backup_root
