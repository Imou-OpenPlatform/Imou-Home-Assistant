"""Tests for registry backup before identity migrations."""

from __future__ import annotations

import pytest
from custom_components.imou_life.migrate_backup import (
    REGISTRY_FILES,
    async_backup_registries,
    registry_backup_dir_name,
)


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_backup_registries_copies_three_files(
    hass, tmp_path, monkeypatch
) -> None:
    """A successful backup contains the three registry files."""
    storage = tmp_path / ".storage"
    storage.mkdir()
    for name in REGISTRY_FILES:
        (storage / name).write_text(f"content-{name}", encoding="utf-8")

    monkeypatch.setattr(
        hass.config, "path", lambda *parts: str(tmp_path.joinpath(*parts))
    )

    backup = async_backup_registries(hass)

    assert backup is not None
    assert backup.name.startswith("imou_life-pre-migrate-backup-")
    for name in REGISTRY_FILES:
        assert (backup / name).read_text(encoding="utf-8") == f"content-{name}"


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_backup_registries_aborts_when_file_missing(
    hass, tmp_path, monkeypatch
) -> None:
    """Missing registry file must return None and leave no partial directory."""
    storage = tmp_path / ".storage"
    storage.mkdir()
    (storage / "core.config_entries").write_text("{}", encoding="utf-8")
    # device_registry and entity_registry intentionally missing

    monkeypatch.setattr(
        hass.config, "path", lambda *parts: str(tmp_path.joinpath(*parts))
    )

    backup = async_backup_registries(hass)

    assert backup is None
    leftovers = list(tmp_path.glob("imou_life-pre-migrate-backup-*"))
    assert leftovers == []


def test_registry_backup_dir_name_format() -> None:
    """Directory name is stable and searchable in logs."""
    assert registry_backup_dir_name().startswith("imou_life-pre-migrate-backup-")
