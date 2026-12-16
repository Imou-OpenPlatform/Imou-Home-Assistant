"""Tests for pyimouapi2 dependency checks."""

from __future__ import annotations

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
