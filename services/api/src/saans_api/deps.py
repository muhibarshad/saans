"""FastAPI dependencies (overridable in tests)."""

from __future__ import annotations

from sqlalchemy import Engine

from saans_core.db.session import get_engine
from saans_core.settings import Settings, get_settings


def db_engine() -> Engine:
    return get_engine()


def app_settings() -> Settings:
    return get_settings()
