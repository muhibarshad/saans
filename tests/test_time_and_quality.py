"""Pure helpers: date/month chunking, UTC parsing, gap detection, settings."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from pydantic import SecretStr

from saans_core.settings import Settings
from saans_core.time_utils import date_chunks, month_chunks, parse_utc, to_display
from saans_pipelines.quality import find_gaps


def test_date_chunks_cover_range_without_overlap() -> None:
    chunks = list(date_chunks(date(2024, 1, 1), date(2024, 1, 10), 4))
    assert chunks == [
        (date(2024, 1, 1), date(2024, 1, 4)),
        (date(2024, 1, 5), date(2024, 1, 8)),
        (date(2024, 1, 9), date(2024, 1, 10)),
    ]


def test_month_chunks_clip_to_range() -> None:
    start = datetime(2024, 11, 15, 6, tzinfo=UTC)
    end = datetime(2025, 1, 2, tzinfo=UTC)
    chunks = list(month_chunks(start, end))
    assert chunks[0] == (start, datetime(2024, 12, 1, tzinfo=UTC))
    assert chunks[-1] == (datetime(2025, 1, 1, tzinfo=UTC), end)
    assert len(chunks) == 3


def test_parse_utc_handles_naive_and_z() -> None:
    assert parse_utc("2024-11-01T05:00") == datetime(2024, 11, 1, 5, tzinfo=UTC)
    assert parse_utc("2024-11-01T05:00:00Z") == datetime(2024, 11, 1, 5, tzinfo=UTC)


def test_display_is_pakistan_time() -> None:
    assert to_display(datetime(2024, 11, 1, 0, tzinfo=UTC)) == "2024-11-01 05:00 PKT"


def test_find_gaps() -> None:
    t0 = datetime(2024, 1, 1, tzinfo=UTC)
    stamps = [t0 + timedelta(hours=h) for h in (0, 1, 2, 5, 6, 10)]
    gaps = find_gaps(stamps)
    assert [(g.start.hour, g.hours) for g in gaps] == [(3, 2), (7, 3)]


def test_settings_normalise_url_and_blank_keys() -> None:
    s = Settings(
        _env_file=None,
        database_url="postgresql://u:p@host/db?sslmode=require",
        openaq_api_key=SecretStr(""),
    )
    assert s.database_url == "postgresql+psycopg://u:p@host/db?sslmode=require"
    assert s.openaq_api_key is None
