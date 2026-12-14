"""Typed config entry alias (keeps package __init__ free of coordinator imports)."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry

from .runtime_data import ImouRuntimeData

type ImouConfigEntry = ConfigEntry[ImouRuntimeData]
