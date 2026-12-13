"""Read-side data access for the API (sync SQLAlchemy; FastAPI runs it in a threadpool)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import Engine, func, select, text

from saans_core.db.models import (
    CamsHourly,
    City,
    Forecast,
    GroundPm25Hourly,
    ModelVersion,
)
from saans_core.db.session import session_scope
from saans_core.time_utils import floor_hour, utc_now
from saans_ml.aqi import pm25_category, pm25_to_aqi
from saans_ml.data import city_hourly_target, complete_hours_mask


class NotFoundError(LookupError):
    """Unknown city or no data yet."""


@dataclass(frozen=True)
class CityRow:
    id: int
    slug: str
    name: str
    lat: float
    lon: float
    timezone: str


def get_city(engine: Engine, slug: str) -> CityRow:
    with session_scope(engine) as s:
        c = s.scalar(select(City).where(City.slug == slug.lower()))
        if c is None:
            raise NotFoundError(f"unknown city '{slug}'")
        return CityRow(c.id, c.slug, c.name, c.lat, c.lon, c.timezone)


def list_cities(engine: Engine) -> list[tuple[CityRow, bool]]:
    with session_scope(engine) as s:
        with_fc = set(s.scalars(select(Forecast.city_id).distinct()))
        rows = s.scalars(select(City).order_by(City.id)).all()
        return [
            (CityRow(c.id, c.slug, c.name, c.lat, c.lon, c.timezone), c.id in with_fc) for c in rows
        ]


def db_ok(engine: Engine) -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def latest_timestamps(engine: Engine) -> dict[str, Any]:
    with session_scope(engine) as s:
        champion = s.scalar(
            select(ModelVersion.version)
            .where(ModelVersion.is_champion.is_(True))
            .order_by(ModelVersion.created_at.desc())
            .limit(1)
        )
        return {
            "ground": s.scalar(select(func.max(GroundPm25Hourly.ts))),
            "cams": s.scalar(select(func.max(CamsHourly.ts)).where(CamsHourly.ts <= utc_now())),
            "forecast": s.scalar(select(func.max(Forecast.issue_time))),
            "champion": champion,
        }


def recent_observed(engine: Engine, city_id: int, since: datetime) -> pd.DataFrame:
    """City-hour PM2.5 (mean of sensors, per-hour outliers removed) since `since`."""
    with engine.connect() as conn:
        raw = pd.read_sql(
            text(
                "SELECT sensor_id, ts, pm2_5 FROM ground_pm25_hourly "
                "WHERE city_id = :c AND ts >= :since AND pm2_5 BETWEEN 0 AND 1000"
            ),
            conn,
            params={"c": city_id, "since": since},
        )
    if raw.empty:
        return pd.DataFrame(columns=["pm25", "n_sensors"])
    return city_hourly_target(raw)


def current(engine: Engine, city: CityRow) -> dict[str, Any]:
    obs = recent_observed(engine, city.id, utc_now() - timedelta(hours=48))
    if obs.empty:
        raise NotFoundError(f"no recent observations for {city.slug}")
    complete = obs[complete_hours_mask(obs["n_sensors"])]
    ts = (complete if not complete.empty else obs).index.max()
    pm = float(obs.loc[ts, "pm25"])
    n = int(obs.loc[ts, "n_sensors"])
    return {
        "city": city.slug,
        "pm25": round(pm, 1),
        "aqi": pm25_to_aqi(pm),
        "category": pm25_category(pm).label,
        "observed_at": ts.to_pydatetime(),
        "source": f"OpenAQ ground sensors (mean of {n})",
        "n_sensors": n,
    }


def latest_forecast(engine: Engine, city: CityRow, hours: int) -> dict[str, Any]:
    """Hours from the latest issue, starting at the current hour."""
    now = floor_hour(utc_now())
    with session_scope(engine) as s:
        issue = s.scalar(select(func.max(Forecast.issue_time)).where(Forecast.city_id == city.id))
        if issue is None:
            raise NotFoundError(f"no forecast for {city.slug} yet")
        rows = s.scalars(
            select(Forecast)
            .where(
                Forecast.city_id == city.id,
                Forecast.issue_time == issue,
                Forecast.target_ts >= min(now, issue),
            )
            .order_by(Forecast.target_ts)
            .limit(hours)
        ).all()
        return {
            "city": city.slug,
            "issue_time": issue,
            "model_version": rows[0].model_version if rows else "",
            "hours": [
                {
                    "ts": r.target_ts,
                    "horizon": r.horizon,
                    "pm25": r.pm25,
                    "p10": r.p10,
                    "p90": r.p90,
                    "aqi": r.aqi,
                    "category": r.category,
                }
                for r in rows
            ],
        }


def history(engine: Engine, city: CityRow, days: int) -> dict[str, Any]:
    """Observed hourly PM2.5 vs. what we forecast 24 h earlier (horizon 24)."""
    since = floor_hour(utc_now()) - timedelta(days=days)
    obs = recent_observed(engine, city.id, since)
    with session_scope(engine) as s:
        fc = s.execute(
            select(Forecast.target_ts, Forecast.pm25, Forecast.p10, Forecast.p90).where(
                Forecast.city_id == city.id,
                Forecast.horizon == 24,
                Forecast.target_ts >= since,
                Forecast.target_ts <= utc_now(),
            )
        ).all()
    fc_df = pd.DataFrame(fc, columns=["ts", "f", "p10", "p90"])
    if not fc_df.empty:
        fc_df["ts"] = pd.to_datetime(fc_df["ts"], utc=True)
        fc_df = fc_df.groupby("ts").last()
    index = obs.index.union(fc_df.index) if not fc_df.empty else obs.index
    merged = pd.DataFrame(index=index).join(obs[["pm25"]]).join(fc_df) if len(index) else None
    points: list[dict[str, Any]] = []
    errors: list[float] = []
    if merged is not None:
        for ts, row in merged.sort_index().iterrows():
            o = _num(row.get("pm25"))
            f = _num(row.get("f"))
            if o is not None and f is not None:
                errors.append(abs(o - f))
            points.append(
                {
                    "ts": pd.Timestamp(str(ts)).to_pydatetime(),
                    "observed": o,
                    "forecast_24h": f,
                    "p10_24h": _num(row.get("p10")),
                    "p90_24h": _num(row.get("p90")),
                }
            )
    return {
        "city": city.slug,
        "days": days,
        "mae_24h": round(float(np.mean(errors)), 1) if errors else None,
        "points": points,
    }


def _num(v: object) -> float | None:
    if v is None:
        return None
    f = float(v)  # type: ignore[arg-type]
    return None if np.isnan(f) else round(f, 1)


def model_metrics(engine: Engine, city: CityRow) -> dict[str, Any]:
    with session_scope(engine) as s:
        rows = s.scalars(
            select(ModelVersion)
            .where(ModelVersion.city_id == city.id, ModelVersion.is_champion.is_(True))
            .order_by(ModelVersion.horizon)
        ).all()
        if not rows:
            raise NotFoundError(f"no champion model for {city.slug}")
        horizons = []
        for r in rows:
            m = r.metrics or {}
            hold = m.get("holdout", {})
            base = m.get("baselines_holdout", {})
            horizons.append(
                {
                    "horizon": r.horizon,
                    "model": m.get("variant", r.model_name),
                    "mae": hold.get("mae", float("nan")),
                    "rmse": hold.get("rmse"),
                    "r2": hold.get("r2"),
                    "aqi_category_accuracy": hold.get("aqi_cat_acc"),
                    "unhealthy_recall": hold.get("unhealthy_recall"),
                    "persistence_mae": base.get("persistence", {}).get("mae"),
                    "cams_mae": base.get("raw_cams", {}).get("mae"),
                    "interval_coverage": m.get("interval_coverage_p10_p90"),
                }
            )
        return {
            "city": city.slug,
            "version": rows[0].version,
            "holdout_start": None,
            "horizons": horizons,
        }
