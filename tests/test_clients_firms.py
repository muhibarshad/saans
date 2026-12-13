"""NASA FIRMS client. The CSV fixture is synthetic (no MAP_KEY to record with) but uses
the documented VIIRS column layout."""

from __future__ import annotations

from datetime import date

import httpx
import pytest
import respx

from saans_core.clients.firms import (
    FIRMS_AREA_URL,
    FirmsClient,
    FirmsError,
    bbox_around,
    haversine_km,
    parse_firms_csv,
)
from tests.conftest import FAST_RETRY, load_text

LAHORE = (31.5204, 74.3587)


def test_parse_csv() -> None:
    points = parse_firms_csv(load_text("firms_area.csv"))
    assert len(points) == 4
    assert points[0].acq_date == date(2024, 11, 1)


def test_header_only_means_no_fires() -> None:
    assert parse_firms_csv("latitude,longitude,acq_date\n") == []


def test_error_text_raises() -> None:
    with pytest.raises(FirmsError):
        parse_firms_csv("Invalid MAP_KEY.")


def test_geometry_helpers() -> None:
    assert haversine_km(31.5204, 74.3587, 31.5204, 74.3587) == pytest.approx(0)
    assert haversine_km(31.5204, 74.3587, 33.6844, 73.0479) == pytest.approx(270, abs=10)
    west, south, east, north = bbox_around(*LAHORE, 150)
    assert south < LAHORE[0] < north
    assert west < LAHORE[1] < east


@respx.mock
async def test_daily_counts_filters_by_radius_and_fills_zeros() -> None:
    route = respx.get(url__startswith=FIRMS_AREA_URL).respond(text=load_text("firms_area.csv"))
    async with httpx.AsyncClient() as http:
        client = FirmsClient(http, "test-key", FAST_RETRY)
        counts = await client.daily_counts(
            *LAHORE, date(2024, 11, 1), date(2024, 11, 3), radius_km=150
        )

    # Day 1: two fires within 150 km. Day 2: one near Faisalabad (~120 km), one near
    # Multan (~330 km, excluded). Day 3: none.
    assert counts == {date(2024, 11, 1): 2, date(2024, 11, 2): 1, date(2024, 11, 3): 0}
    url = str(route.calls.last.request.url)
    assert "/test-key/VIIRS_SNPP_NRT/" in url
    assert url.endswith("/3/2024-11-01")
