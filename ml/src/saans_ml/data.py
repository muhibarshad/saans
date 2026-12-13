"""Dataset builder: one hourly, tidy frame per city (UTC index).

- Target `pm25` = mean of valid OpenAQ sensors per city-hour, after dropping broken
  sensors and per-hour outliers. Never interpolated; NaN where no sensor reported.
- CAMS and weather are joined on the hour and forward-filled at most 3 hours.
- Fire counts (if FIRMS data exists) are daily and joined by UTC date.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from sqlalchemy import Engine, text

logger = logging.getLogger(__name__)

ML_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ML_DIR / "data"
REPORTS_DIR = ML_DIR / "reports"

PM_MIN, PM_MAX = 0.0, 1000.0
MIN_SENSOR_HOURS = 168
MAX_OUTLIER_FRAC = 0.01
MAX_STUCK_FRAC = 0.2
STUCK_RUN_HOURS = 12
MIN_COVERAGE_PCT = 50.0
HOUR_OUTLIER_FACTOR = 3.0
FFILL_LIMIT = 3

WEATHER_COLS = (
    "temperature_2m",
    "relative_humidity_2m",
    "dew_point_2m",
    "surface_pressure",
    "precipitation",
    "wind_speed_10m",
    "wind_direction_10m",
    "boundary_layer_height",
)


@dataclass(frozen=True)
class SensorFilterReport:
    kept: list[int]
    dropped: dict[int, str]


def load_city_id(engine: Engine, slug: str) -> int:
    with engine.connect() as conn:
        city_id = conn.scalar(text("SELECT id FROM cities WHERE slug = :s"), {"s": slug})
    if city_id is None:
        raise ValueError(f"unknown city {slug!r}")
    return int(city_id)


def _read(engine: Engine, sql: str, **params: object) -> pd.DataFrame:
    with engine.connect() as conn:
        return pd.read_sql(text(sql), conn, params=params)


def load_ground(engine: Engine, city_id: int) -> pd.DataFrame:
    return _read(
        engine,
        "SELECT sensor_id, ts, pm2_5, coverage_pct FROM ground_pm25_hourly WHERE city_id = :c",
        c=city_id,
    )


def _stuck_fraction(values: pd.Series) -> float:
    """Share of readings inside runs of >= STUCK_RUN_HOURS identical consecutive values."""
    runs = (values != values.shift()).cumsum()
    run_len = values.groupby(runs).transform("size")
    return float((run_len >= STUCK_RUN_HOURS).mean())


def filter_sensors(ground: pd.DataFrame) -> tuple[pd.DataFrame, SensorFilterReport]:
    """Drop broken sensors (too short, too many outliers, stuck values) and bad readings."""
    dropped: dict[int, str] = {}
    kept: list[int] = []
    for sensor_id, g in ground.sort_values("ts").groupby("sensor_id"):
        vals = g["pm2_5"].dropna()
        outlier_frac = float(((vals < PM_MIN) | (vals > PM_MAX)).mean()) if len(vals) else 1.0
        valid = vals[(vals >= PM_MIN) & (vals <= PM_MAX)]
        sid = int(str(sensor_id))
        if len(valid) < MIN_SENSOR_HOURS:
            dropped[sid] = f"only {len(valid)} valid hours"
        elif outlier_frac > MAX_OUTLIER_FRAC:
            dropped[sid] = f"{outlier_frac:.1%} out-of-range values"
        elif (stuck := _stuck_fraction(valid)) > MAX_STUCK_FRAC:
            dropped[sid] = f"{stuck:.0%} stuck readings"
        else:
            kept.append(sid)
    clean = ground[ground["sensor_id"].isin(kept)]
    clean = clean[clean["pm2_5"].between(PM_MIN, PM_MAX)]
    low_cov = clean["coverage_pct"].notna() & (clean["coverage_pct"] < MIN_COVERAGE_PCT)
    return clean[~low_cov], SensorFilterReport(kept=sorted(kept), dropped=dropped)


def city_hourly_target(clean: pd.DataFrame) -> pd.DataFrame:
    """Mean PM2.5 per hour across sensors, after dropping readings far from the hour's median."""
    df = clean[["ts", "sensor_id", "pm2_5"]].copy()
    df["ts"] = pd.to_datetime(df["ts"], utc=True)
    grp = df.groupby("ts")["pm2_5"]
    median = grp.transform("median")
    count = grp.transform("size")
    ratio = df["pm2_5"].clip(lower=1.0) / median.clip(lower=1.0)
    far = (count >= 3) & ((ratio > HOUR_OUTLIER_FACTOR) | (ratio < 1 / HOUR_OUTLIER_FACTOR))
    df = df[~far]
    out = df.groupby("ts").agg(pm25=("pm2_5", "mean"), n_sensors=("sensor_id", "nunique"))
    return out


def complete_hours_mask(n_sensors: pd.Series, min_abs: int = 3, min_frac: float = 0.3) -> pd.Series:
    """True for hours with enough sensors reporting.

    OpenAQ providers report with different delays, so the newest hour often holds only one
    or two (unrepresentative) sensors. An hour counts as complete when it has at least
    `min_abs` sensors and `min_frac` of the typical (median) count over the series.
    """
    typical = float(n_sensors[n_sensors > 0].median()) if (n_sensors > 0).any() else 0.0
    need = max(min_abs, min_frac * typical) if typical >= min_abs else 1
    return n_sensors >= need


def trim_incomplete_tail(frame: pd.DataFrame, max_hours: int = 6) -> pd.DataFrame:
    """Blank `pm25` for incomplete hours at the end of the frame (at most `max_hours`)."""
    observed = frame.index[frame["pm25"].notna()]
    if len(observed) == 0:
        return frame
    recent = frame.loc[observed[-min(len(observed), 72)] :, "n_sensors"]
    ok = complete_hours_mask(recent)
    out = frame.copy()
    for ts in reversed(observed[-max_hours:]):
        if ok.get(ts, True):
            break
        out.loc[ts, "pm25"] = float("nan")
    return out


def load_features_tables(engine: Engine, city_id: int) -> pd.DataFrame:
    cams = _read(
        engine,
        "SELECT ts, pm2_5 AS cams_pm25, pm10 AS cams_pm10 FROM cams_hourly WHERE city_id = :c",
        c=city_id,
    )
    weather = _read(
        engine,
        f"SELECT ts, {', '.join(WEATHER_COLS)} FROM weather_hourly WHERE city_id = :c",
        c=city_id,
    )
    for df in (cams, weather):
        df["ts"] = pd.to_datetime(df["ts"], utc=True)
    return cams.set_index("ts").join(weather.set_index("ts"), how="outer")


def load_fires(engine: Engine, city_id: int) -> pd.Series:
    fires = _read(engine, "SELECT date, count FROM fire_counts_daily WHERE city_id = :c", c=city_id)
    if fires.empty:
        return pd.Series(dtype=float, name="fire_count")
    fires["date"] = pd.to_datetime(fires["date"], utc=True)
    return fires.set_index("date")["count"].astype(float).rename("fire_count")


def build_city_frame(engine: Engine, slug: str, end: datetime | None = None) -> pd.DataFrame:
    """Hourly frame from the first CAMS hour to `end` (default: last feature hour)."""
    city_id = load_city_id(engine, slug)
    clean, report = filter_sensors(load_ground(engine, city_id))
    logger.info("%s: kept %d sensors, dropped %d", slug, len(report.kept), len(report.dropped))
    target = city_hourly_target(clean)
    feats = load_features_tables(engine, city_id)
    if feats.empty:
        raise ValueError(f"no CAMS/weather data for {slug}")
    first = feats["cams_pm25"].first_valid_index() or feats.index.min()
    last = pd.Timestamp(end) if end is not None else feats.index.max()
    index = pd.date_range(first, last, freq="h", tz="UTC", name="ts")
    frame = feats.reindex(index).ffill(limit=FFILL_LIMIT).join(target, how="left")
    frame["n_sensors"] = frame["n_sensors"].fillna(0).astype(int)
    fires = load_fires(engine, city_id)
    if not fires.empty:
        day = frame.index.floor("D")
        frame["fire_count"] = fires.reindex(day).to_numpy()
    frame.attrs["sensor_report"] = {
        "kept": report.kept,
        "dropped": {str(k): v for k, v in report.dropped.items()},
    }
    return frame


def data_card(frame: pd.DataFrame, slug: str) -> dict[str, object]:
    labelled = frame[frame["pm25"].notna()]
    missing = {c: round(float(frame[c].isna().mean()) * 100, 2) for c in frame.columns}
    return {
        "city": slug,
        "rows_hourly_grid": len(frame),
        "rows_with_target": len(labelled),
        "date_range_utc": [str(frame.index.min()), str(frame.index.max())],
        "target_range_utc": [str(labelled.index.min()), str(labelled.index.max())]
        if len(labelled)
        else None,
        "target_coverage_pct": round(100 * len(labelled) / max(len(frame), 1), 2),
        "target_stats": {
            k: round(float(v), 1)
            for k, v in labelled["pm25"].describe(percentiles=[0.5, 0.9, 0.99]).items()
        },
        "missing_pct": missing,
        "sensors": frame.attrs.get("sensor_report", {}),
    }


def write_dataset(frame: pd.DataFrame, slug: str) -> tuple[Path, Path]:
    """Write the parquet and a markdown data card. Returns their paths."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    parquet = DATA_DIR / f"{slug}.parquet"
    frame.to_parquet(parquet)
    card = data_card(frame, slug)
    md = REPORTS_DIR / f"data_card_{slug}.md"
    md.write_text(_card_markdown(card))
    return parquet, md


def _card_markdown(card: dict[str, object]) -> str:
    missing = card["missing_pct"]
    assert isinstance(missing, dict)
    sensors = card["sensors"]
    assert isinstance(sensors, dict)
    dropped = sensors.get("dropped", {})
    lines = [
        f"# Data card: {card['city']}",
        "",
        f"- Hourly grid rows: {card['rows_hourly_grid']}",
        f"- Rows with ground-truth target: {card['rows_with_target']}"
        f" ({card['target_coverage_pct']}%)",
        f"- Grid range (UTC): {card['date_range_utc']}",
        f"- Target range (UTC): {card['target_range_utc']}",
        f"- Target PM2.5 stats (µg/m³): {card['target_stats']}",
        f"- Sensors kept: {len(sensors.get('kept', []))}, dropped: {len(dropped)}",
        "",
        "## Missing % per column",
        "",
        "| column | missing % |",
        "| --- | --- |",
        *[f"| {k} | {v} |" for k, v in missing.items()],
        "",
        "## Dropped sensors",
        "",
        *([f"- {k}: {v}" for k, v in dropped.items()] or ["- none"]),
        "",
    ]
    return "\n".join(lines)


def load_dataset(slug: str) -> pd.DataFrame:
    return pd.read_parquet(DATA_DIR / f"{slug}.parquet")


__all__ = [
    "build_city_frame",
    "data_card",
    "filter_sensors",
    "load_dataset",
    "np",
    "write_dataset",
]
