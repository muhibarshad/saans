"""Feature engineering for direct multi-horizon forecasting (no leakage).

Convention: a forecast is *issued at hour t*. The newest ground observation available is
the hour starting at t-1 (it finished at t). For horizon h the target is the hour starting
at `t + h - 1`, i.e. h hours after the newest observation.

Only these are used for a row issued at t:
- ground PM2.5 up to and including hour t-1 (lags, rolling stats),
- CAMS / weather values *valid at the target hour* (in production these come from the
  forecast issued before t; historically they are the archived values, see MODEL_CARD),
- CAMS at t-1 and the CAMS-minus-ground error at t-1 (bias signal),
- calendar features of the target hour, fire counts of the previous UTC days.
PM-like features are log1p-transformed; std features are on the log scale.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

PM_LAGS = (1, 2, 3, 6, 12, 24, 48, 168)
ROLL_WINDOWS = (6, 24, 72)
WEATHER_AT_TARGET = (
    "temperature_2m",
    "relative_humidity_2m",
    "dew_point_2m",
    "surface_pressure",
    "precipitation",
    "wind_speed_10m",
    "boundary_layer_height",
)
DISPLAY_TZ = "Asia/Karachi"
# Fixed-date Pakistani public holidays (month, day). Islamic holidays move with the lunar
# calendar and are not included.
FIXED_HOLIDAYS = frozenset({(2, 5), (3, 23), (5, 1), (8, 14), (11, 9), (12, 25)})


@dataclass(frozen=True)
class HorizonData:
    """Features `X`, target `y` and baseline predictions for one horizon, indexed by issue t."""

    horizon: int
    X: pd.DataFrame
    y: pd.Series
    target_ts: pd.Series
    baselines: pd.DataFrame


def _log(s: pd.Series) -> pd.Series:
    return np.log1p(s.clip(lower=0))


def _lead(s: pd.Series, h: int) -> pd.Series:
    """Value at the target hour t + h - 1, aligned to issue row t."""
    return s.shift(-(h - 1))


def target_features(frame: pd.DataFrame) -> dict[str, pd.Series]:
    """Lags and rolling stats of the ground target; all use hours <= t-1."""
    y = frame["pm25"]
    feats = {f"pm_lag_{k}": _log(y.shift(k)) for k in PM_LAGS}
    past = _log(y.shift(1))
    for w in ROLL_WINDOWS:
        roll = past.rolling(w, min_periods=max(1, w // 3))
        feats[f"pm_roll_mean_{w}"] = roll.mean()
        feats[f"pm_roll_std_{w}"] = roll.std()
        feats[f"pm_roll_max_{w}"] = roll.max()
    feats["n_sensors_lag_1"] = frame["n_sensors"].shift(1).astype(float)
    return feats


def cams_features(frame: pd.DataFrame, h: int) -> dict[str, pd.Series]:
    cams_prev = _log(frame["cams_pm25"].shift(1))
    return {
        "cams_pm25_target": _log(_lead(frame["cams_pm25"], h)),
        "cams_pm10_target": _log(_lead(frame["cams_pm10"], h)),
        "cams_pm25_t": cams_prev,
        "cams_bias_t": cams_prev - _log(frame["pm25"].shift(1)),
    }


def weather_features(frame: pd.DataFrame, h: int) -> dict[str, pd.Series]:
    feats = {f"{c}_target": _lead(frame[c], h) for c in WEATHER_AT_TARGET if c in frame}
    direction = np.deg2rad(_lead(frame["wind_direction_10m"], h))
    feats["wind_dir_sin_target"] = np.sin(direction)
    feats["wind_dir_cos_target"] = np.cos(direction)
    feats["wind_speed_roll_24"] = frame["wind_speed_10m"].shift(1).rolling(24, min_periods=8).mean()
    return feats


def time_features(index: pd.DatetimeIndex, h: int) -> dict[str, pd.Series]:
    target = (index + pd.Timedelta(hours=h - 1)).tz_convert(DISPLAY_TZ)
    hour = target.hour.to_numpy()
    doy = target.day_of_year.to_numpy()
    month, day = target.month.to_numpy(), target.day.to_numpy()
    smog = (
        ((month == 10) & (day >= 15)) | (month >= 11) | (month == 1) | ((month == 2) & (day <= 15))
    )
    holiday = np.array([(m, d) in FIXED_HOLIDAYS for m, d in zip(month, day, strict=True)])
    values = {
        "hour_sin": np.sin(2 * math.pi * hour / 24),
        "hour_cos": np.cos(2 * math.pi * hour / 24),
        "doy_sin": np.sin(2 * math.pi * doy / 365.25),
        "doy_cos": np.cos(2 * math.pi * doy / 365.25),
        "day_of_week": target.day_of_week.to_numpy(),
        "is_weekend": (target.day_of_week.to_numpy() >= 5).astype(int),
        "smog_season": smog.astype(int),
        "is_holiday": holiday.astype(int),
    }
    return {k: pd.Series(v, index=index, dtype=float) for k, v in values.items()}


def fire_features(frame: pd.DataFrame) -> dict[str, pd.Series]:
    """Fires on the previous 1 and 3 complete UTC days (the current day is still open)."""
    if "fire_count" not in frame or frame["fire_count"].isna().all():
        return {}
    daily = frame["fire_count"].groupby(frame.index.floor("D")).first()
    prev1 = daily.shift(1)
    prev3 = daily.shift(1).rolling(3, min_periods=1).sum()
    day = frame.index.floor("D")
    return {
        "fires_24h": pd.Series(prev1.reindex(day).to_numpy(), index=frame.index),
        "fires_72h": pd.Series(prev3.reindex(day).to_numpy(), index=frame.index),
    }


def baseline_predictions(frame: pd.DataFrame, h: int) -> pd.DataFrame:
    """Persistence, seasonal persistence (same hour on the newest observed day), raw CAMS."""
    y = frame["pm25"]
    days_back = math.ceil(h / 24)
    seasonal_shift = 24 * days_back - (h - 1)
    return pd.DataFrame(
        {
            "persistence": y.shift(1),
            "seasonal_persistence": y.shift(seasonal_shift),
            "raw_cams": _lead(frame["cams_pm25"], h),
        },
        index=frame.index,
    )


def build_horizon(frame: pd.DataFrame, h: int, *, dropna_target: bool = True) -> HorizonData:
    """Feature matrix for horizon h. Rows without a target are dropped unless asked not to."""
    if h < 1:
        raise ValueError("horizon must be >= 1")
    index = pd.DatetimeIndex(frame.index)
    cols: dict[str, pd.Series] = {}
    cols |= target_features(frame)
    cols |= cams_features(frame, h)
    cols |= weather_features(frame, h)
    cols |= time_features(index, h)
    cols |= fire_features(frame)
    X = pd.DataFrame(cols, index=index)
    y = _lead(frame["pm25"], h).rename("y")
    target_ts = pd.Series(index + pd.Timedelta(hours=h - 1), index=index, name="target_ts")
    baselines = baseline_predictions(frame, h)
    if dropna_target:
        keep = y.notna() & X["pm_lag_1"].notna()
        X, y, target_ts, baselines = X[keep], y[keep], target_ts[keep], baselines[keep]
    return HorizonData(h, X, y, target_ts, baselines)


def feature_names(frame: pd.DataFrame, h: int = 1) -> list[str]:
    return list(build_horizon(frame.iloc[:400], h, dropna_target=False).X.columns)
