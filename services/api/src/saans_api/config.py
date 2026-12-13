"""API configuration. Reuses the shared settings so every service reads the same `.env`."""

from __future__ import annotations

from saans_core.settings import Settings, get_settings

__all__ = ["Settings", "get_settings"]
