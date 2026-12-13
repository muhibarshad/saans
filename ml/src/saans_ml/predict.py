"""Inference: hourly PM2.5 forecasts for the next 48 hours, written to `forecasts`.

`predict(city, issue_time)` forecasts every hour from issue_time to issue_time + 47 h.
OpenAQ hours often arrive 1–2 hours late, so the model anchors on the newest observed
hour; each target hour then uses the trained horizon model closest to its real lead time.
"""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
from sqlalchemy import Engine
from sqlalchemy.dialects.postgresql import insert

from saans_core.db.models import Forecast
from saans_core.db.session import session_scope
from saans_core.time_utils import floor_hour, utc_now
from saans_ml.aqi import pm25_category, pm25_to_aqi
from saans_ml.data import build_city_frame, load_city_id, trim_incomplete_tail
from saans_ml.features import build_horizon
from saans_ml.registry import Bundle, load_champions

logger = logging.getLogger(__name__)

FORECAST_HOURS = 48
MAX_ANCHOR_AGE_H = 24  # refuse to forecast if the newest observation is older than this
HISTORY_H = 24 * 9  # enough for 168 h lags + 72 h rolling windows


@dataclass(frozen=True)
class ForecastPoint:
    ts: datetime
    horizon: int  # hours ahead of issue_time (1 = the hour starting at issue_time)
    pm25: float
    p10: float
    p90: float
    aqi: int
    category: str


def _nearest_bundle(bundles: dict[int, Bundle], lead: int) -> Bundle:
    return bundles[min(bundles, key=lambda h: (abs(h - lead), -h))]


def _anchor(frame: pd.DataFrame, issue_time: pd.Timestamp) -> pd.Timestamp:
    observed = frame.loc[: issue_time - pd.Timedelta(hours=1), "pm25"].dropna()
    if observed.empty:
        raise LookupError("no ground observations before issue time")
    last = observed.index[-1]
    if issue_time - last > pd.Timedelta(hours=MAX_ANCHOR_AGE_H):
        raise LookupError(f"newest observation {last} is too old to forecast from")
    return pd.Timestamp(last + pd.Timedelta(hours=1))


def forecast_points(
    frame: pd.DataFrame, bundles: dict[int, Bundle], issue_time: pd.Timestamp
) -> list[ForecastPoint]:
    frame = trim_incomplete_tail(frame)
    effective = _anchor(frame, issue_time)
    points: list[ForecastPoint] = []
    for k in range(1, FORECAST_HOURS + 1):
        target = issue_time + pd.Timedelta(hours=k - 1)
        lead = int((target - effective) / pd.Timedelta(hours=1)) + 1
        bundle = _nearest_bundle(bundles, lead)
        X = build_horizon(frame, lead, dropna_target=False).X
        row = X.loc[[effective], bundle.features]
        mid = float(bundle.model.predict(row)[0])
        lo, hi = float(bundle.q10.predict(row)[0]), float(bundle.q90.predict(row)[0])
        p10, pm25, p90 = sorted(max(0.0, v) for v in (lo, mid, hi))
        points.append(
            ForecastPoint(
                ts=target.to_pydatetime(),
                horizon=k,
                pm25=round(pm25, 1),
                p10=round(p10, 1),
                p90=round(p90, 1),
                aqi=pm25_to_aqi(pm25),
                category=pm25_category(pm25).label,
            )
        )
    return points


def predict(engine: Engine, city: str, issue_time: datetime | None = None) -> list[ForecastPoint]:
    """Forecast the next 48 h for `city` using the registered champion models."""
    issue = pd.Timestamp(floor_hour(issue_time or utc_now()))
    bundles = load_champions(engine, city)
    frame = build_city_frame(engine, city, end=issue + timedelta(hours=FORECAST_HOURS + 24))
    frame = frame.loc[issue - pd.Timedelta(hours=HISTORY_H) :]
    if frame.empty:
        raise LookupError(f"no data for {city} around {issue}")
    return forecast_points(frame, bundles, issue)


def write_forecasts(
    engine: Engine, city: str, issue_time: datetime, points: list[ForecastPoint], version: str
) -> int:
    city_id = load_city_id(engine, city)
    rows = [
        {
            "city_id": city_id,
            "issue_time": issue_time,
            "target_ts": p.ts,
            "model_version": version,
            **{k: v for k, v in asdict(p).items() if k != "ts"},
        }
        for p in points
    ]
    if not rows:
        return 0
    stmt = insert(Forecast).values(rows)
    update_cols = ("target_ts", "pm25", "p10", "p90", "aqi", "category", "model_version")
    stmt = stmt.on_conflict_do_update(
        index_elements=["city_id", "issue_time", "horizon"],
        set_={c: stmt.excluded[c] for c in update_cols},
    )
    with session_scope(engine) as session:
        session.execute(stmt)
    return len(rows)


def run_predict(engine: Engine, city: str, issue_time: datetime | None = None) -> int:
    issue = floor_hour(issue_time or utc_now())
    points = predict(engine, city, issue)
    version = next(iter(load_champions(engine, city).values())).version
    n = write_forecasts(engine, city, issue, points, version)
    peak = max(points, key=lambda p: p.pm25)
    logger.info(
        "%s: wrote %d forecast hours (peak %.0f µg/m³, AQI %d at %s)",
        city,
        n,
        peak.pm25,
        peak.aqi,
        peak.ts.isoformat(),
    )
    return n


__all__ = ["ForecastPoint", "forecast_points", "np", "predict", "run_predict", "write_forecasts"]
