"""US EPA PM2.5 AQI (2024 breakpoints)."""

from __future__ import annotations

import pytest

from saans_ml.aqi import Category, is_unhealthy_or_worse, pm25_category, pm25_to_aqi


@pytest.mark.parametrize(
    ("pm25", "aqi"),
    [
        (0.0, 0),
        (9.0, 50),
        (9.1, 51),
        (35.4, 100),
        (35.5, 101),
        (55.4, 150),
        (55.5, 151),
        (125.4, 200),
        (125.5, 201),
        (225.4, 300),
        (225.5, 301),
        (325.4, 500),
        (600.0, 500),
        (12.0, 56),  # 51 + 49/26.3 * 2.9 = 56.4 -> 56
        (9.09, 50),  # truncated to 9.0 before lookup
        (-3.0, 0),
    ],
)
def test_pm25_to_aqi_breakpoints(pm25: float, aqi: int) -> None:
    assert pm25_to_aqi(pm25) == aqi


@pytest.mark.parametrize(
    ("pm25", "category"),
    [
        (5, Category.GOOD),
        (20, Category.MODERATE),
        (40, Category.USG),
        (80, Category.UNHEALTHY),
        (180, Category.VERY_UNHEALTHY),
        (400, Category.HAZARDOUS),
    ],
)
def test_categories(pm25: float, category: Category) -> None:
    assert pm25_category(pm25) is category


def test_unhealthy_threshold() -> None:
    assert not is_unhealthy_or_worse(55.4)
    assert is_unhealthy_or_worse(55.5)
    assert Category.UNHEALTHY.label == "Unhealthy"


def test_nan_is_rejected() -> None:
    with pytest.raises(ValueError):
        pm25_to_aqi(float("nan"))


def test_incomplete_newest_hour_is_trimmed() -> None:
    import pandas as pd

    from saans_ml.data import complete_hours_mask, trim_incomplete_tail

    idx = pd.date_range("2026-12-13", periods=6, freq="h", tz="UTC")
    frame = pd.DataFrame(
        {"pm25": [200.0, 210, 190, 180, 175, 320], "n_sensors": [25, 26, 24, 23, 22, 1]},
        index=idx,
    )
    assert list(complete_hours_mask(frame["n_sensors"])) == [True] * 5 + [False]
    trimmed = trim_incomplete_tail(frame)
    assert pd.isna(trimmed["pm25"].iloc[-1])
    assert trimmed["pm25"].iloc[-2] == 175.0  # complete hours untouched
    # a city with only one or two sensors in total is never trimmed
    small = frame.assign(n_sensors=[1, 1, 1, 1, 1, 1])
    assert trim_incomplete_tail(small)["pm25"].notna().all()
