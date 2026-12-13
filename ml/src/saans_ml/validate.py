"""Validation design: final 60-day holdout + expanding-window CV with a gap of h hours.

- Holdout: rows whose *target* hour is in the last 60 days. Training rows must have a
  target hour before the holdout starts, so no target is shared and nothing leaks.
- CV on the training part: sklearn TimeSeriesSplit (expanding window) with gap = h rows,
  so the last training target never overlaps the first validation issue time.
- Metrics: MAE, RMSE, R², sMAPE, AQI-category accuracy and recall/precision for
  'Unhealthy or worse' (PM2.5 >= 55.5 µg/m³, EPA 2024). Also reported for smog season
  (target in Nov–Jan).
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import TimeSeriesSplit

from saans_ml.aqi import BREAKPOINTS, UNHEALTHY_PM25

HOLDOUT_DAYS = 60
N_SPLITS = 4
SMOG_MONTHS = (11, 12, 1)


@dataclass(frozen=True)
class Split:
    train: np.ndarray  # boolean masks over the HorizonData rows
    holdout: np.ndarray
    holdout_start: pd.Timestamp


def holdout_split(target_ts: pd.Series, days: int = HOLDOUT_DAYS) -> Split:
    ts = pd.DatetimeIndex(target_ts)
    start = ts.max() - pd.Timedelta(days=days)
    holdout = np.asarray(ts > start)
    train = np.asarray(ts <= start)
    return Split(train=train, holdout=holdout, holdout_start=start)


def cv_folds(
    n_rows: int, horizon: int, n_splits: int = N_SPLITS
) -> Iterator[tuple[np.ndarray, np.ndarray]]:
    """Expanding-window folds over time-ordered rows, with a gap equal to the horizon."""
    yield from TimeSeriesSplit(n_splits=n_splits, gap=horizon).split(np.arange(n_rows))


def smog_mask(target_ts: pd.Series) -> np.ndarray:
    months = pd.DatetimeIndex(target_ts).tz_convert("Asia/Karachi").month
    return np.isin(months, SMOG_MONTHS)


def _categories(pm: np.ndarray) -> np.ndarray:
    c = np.floor(np.clip(pm, 0, None) * 10) / 10
    edges = [bp.c_high for bp in BREAKPOINTS[:-1]]
    return np.asarray(np.searchsorted(edges, c, side="left"))


def smape(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    denom = np.abs(y_true) + np.abs(y_pred)
    ratio = np.where(denom == 0, 0.0, 2 * np.abs(y_pred - y_true) / np.where(denom == 0, 1, denom))
    return float(100 * ratio.mean())


def regression_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    yt = np.asarray(y_true, dtype=float)
    yp = np.clip(np.asarray(y_pred, dtype=float), 0, None)
    ok = ~np.isnan(yt) & ~np.isnan(yp)
    yt, yp = yt[ok], yp[ok]
    if len(yt) == 0:
        return {"n": 0.0}
    actual_bad = yt >= UNHEALTHY_PM25
    pred_bad = yp >= UNHEALTHY_PM25
    recall = (
        float((pred_bad & actual_bad).sum() / actual_bad.sum())
        if actual_bad.any()
        else float("nan")
    )
    precision = (
        float((pred_bad & actual_bad).sum() / pred_bad.sum()) if pred_bad.any() else float("nan")
    )
    return {
        "n": float(len(yt)),
        "mae": float(mean_absolute_error(yt, yp)),
        "rmse": float(np.sqrt(mean_squared_error(yt, yp))),
        "r2": float(r2_score(yt, yp)) if len(yt) > 1 else float("nan"),
        "smape": smape(yt, yp),
        "aqi_cat_acc": float((_categories(yt) == _categories(yp)).mean()),
        "unhealthy_recall": recall,
        "unhealthy_precision": precision,
    }


def interval_coverage(y_true: np.ndarray, lo: np.ndarray, hi: np.ndarray) -> float:
    yt = np.asarray(y_true, dtype=float)
    ok = ~np.isnan(yt)
    return float(((yt[ok] >= lo[ok]) & (yt[ok] <= hi[ok])).mean())
