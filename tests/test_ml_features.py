"""Feature leakage tests: a row issued at t may only depend on allowed information."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from saans_ml import HORIZONS
from saans_ml.data import city_hourly_target, filter_sensors
from saans_ml.features import PM_LAGS, build_horizon
from saans_ml.validate import cv_folds, holdout_split, regression_metrics

WEATHER = (
    "temperature_2m",
    "relative_humidity_2m",
    "dew_point_2m",
    "surface_pressure",
    "precipitation",
    "wind_speed_10m",
    "wind_direction_10m",
    "boundary_layer_height",
)


def make_frame(hours: int = 600, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2024-10-01", periods=hours, freq="h", tz="UTC", name="ts")
    frame = pd.DataFrame(
        {
            "pm25": rng.uniform(20, 300, hours),
            "n_sensors": rng.integers(1, 5, hours),
            "cams_pm25": rng.uniform(20, 200, hours),
            "cams_pm10": rng.uniform(40, 400, hours),
            **{c: rng.uniform(0, 100, hours) for c in WEATHER},
            "fire_count": np.repeat(rng.integers(0, 50, hours // 24 + 1), 24)[:hours].astype(float),
        },
        index=idx,
    )
    return frame


@pytest.mark.parametrize("h", HORIZONS)
def test_no_leakage_from_future_targets_or_beyond_target_hour(h: int) -> None:
    frame = make_frame()
    t = frame.index[300]
    target_hour = t + pd.Timedelta(hours=h - 1)
    before = build_horizon(frame, h, dropna_target=False).X.loc[t]

    tampered = frame.copy()
    # Ground truth from the issue hour onwards is unknown at issue time.
    tampered.loc[tampered.index >= t, ["pm25", "n_sensors"]] = 9999
    # CAMS / weather after the target hour must not matter; neither must CAMS between
    # t and the target hour (only the target-hour value is a feature).
    exog = ["cams_pm25", "cams_pm10", *WEATHER]
    tampered.loc[tampered.index > target_hour, exog] = -9999
    between = (tampered.index >= t) & (tampered.index < target_hour)
    tampered.loc[between, ["cams_pm25", "cams_pm10", "wind_direction_10m"]] = -9999
    # Fire counts of the issue day (still in progress) are unknown.
    tampered.loc[tampered.index.floor("D") >= t.floor("D"), "fire_count"] = 9999

    after = build_horizon(tampered, h, dropna_target=False).X.loc[t]
    pd.testing.assert_series_equal(before, after)


def test_target_is_h_hours_after_newest_observation() -> None:
    frame = make_frame()
    for h in (1, 24):
        hd = build_horizon(frame, h)
        t = hd.X.index[200]
        assert hd.y.loc[t] == frame["pm25"].loc[t + pd.Timedelta(hours=h - 1)]
        assert np.isclose(np.expm1(hd.X.loc[t, "pm_lag_1"]), frame["pm25"].shift(1).loc[t])
        assert hd.baselines.loc[t, "persistence"] == frame["pm25"].shift(1).loc[t]


def test_lags_match_spec_and_missing_target_is_not_filled() -> None:
    frame = make_frame()
    frame.loc[frame.index[400:410], "pm25"] = np.nan
    hd = build_horizon(frame, 1)
    assert {f"pm_lag_{k}" for k in PM_LAGS} <= set(hd.X.columns)
    assert hd.y.notna().all()
    assert len(hd.y) < len(frame)


def test_seasonal_persistence_uses_only_observed_hours() -> None:
    frame = make_frame()
    for h in (12, 24, 36, 48):
        hd = build_horizon(frame, h)
        t = hd.X.index[250]
        target = t + pd.Timedelta(hours=h - 1)
        days = -(-h // 24)
        expected = frame["pm25"].loc[target - pd.Timedelta(days=days)]
        assert hd.baselines.loc[t, "seasonal_persistence"] == expected
        assert target - pd.Timedelta(days=days) < t


def test_holdout_and_cv_do_not_overlap() -> None:
    frame = make_frame(hours=24 * 120)
    hd = build_horizon(frame, 24)
    split = holdout_split(hd.target_ts, days=30)
    assert hd.target_ts[split.train].max() < hd.target_ts[split.holdout].min()
    n = int(split.train.sum())
    for tr, va in cv_folds(n, 24):
        assert tr.max() + 24 < va.min()


def test_sensor_filter_drops_stuck_and_short_sensors() -> None:
    ts = pd.date_range("2024-01-01", periods=400, freq="h", tz="UTC")
    rng = np.random.default_rng(1)
    good = pd.DataFrame({"sensor_id": 1, "ts": ts, "pm2_5": rng.uniform(10, 200, 400)})
    stuck = pd.DataFrame({"sensor_id": 2, "ts": ts, "pm2_5": 77.0})
    short = pd.DataFrame({"sensor_id": 3, "ts": ts[:50], "pm2_5": rng.uniform(10, 200, 50)})
    ground = pd.concat([good, stuck, short]).assign(coverage_pct=100.0)
    clean, report = filter_sensors(ground)
    assert report.kept == [1]
    assert set(report.dropped) == {2, 3}
    target = city_hourly_target(clean)
    assert len(target) == 400


def test_metrics_unhealthy_recall() -> None:
    m = regression_metrics(np.array([10, 60, 200, 30]), np.array([12, 50, 210, 31]))
    assert m["unhealthy_recall"] == pytest.approx(0.5)
    assert m["mae"] == pytest.approx((2 + 10 + 10 + 1) / 4)
