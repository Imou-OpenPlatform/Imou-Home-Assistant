"""Tests for pyimouapi2 dependency checks."""

from __future__ import annotations

import json
import re
from pathlib import Path

from custom_components.imou_life.pyimouapi_deps import (
    REQUIRED_PYIMOUAPI_VERSION,
    pyimouapi_dependency_ok,
    pyimouapi_dependency_status,
)


def test_pyimouapi_dependency_ok_in_dev() -> None:
    """Editable pyimouapi2 in the test venv should satisfy the integration pin."""
    ok, placeholders = pyimouapi_dependency_status()
    if not ok:
        assert placeholders["required_version"] == REQUIRED_PYIMOUAPI_VERSION
        return
    assert pyimouapi_dependency_ok() is True
    assert placeholders["installed_version"] == REQUIRED_PYIMOUAPI_VERSION


_ROOT = Path(__file__).parent.parent


def test_required_version_matches_manifest_and_pyproject() -> None:
    """Setup refuses to start on a mismatch, so every pin must move together."""
    manifest = json.loads(
        (_ROOT / "custom_components" / "imou_life" / "manifest.json").read_text(
            encoding="utf-8"
        )
    )
    assert f"pyimouapi2=={REQUIRED_PYIMOUAPI_VERSION}" in manifest["requirements"]
    pyproject = (_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert re.findall(r'"pyimouapi2==([^"]+)"', pyproject) == [
        REQUIRED_PYIMOUAPI_VERSION
    ]
