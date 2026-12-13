"""Pydantic v2 response / request models for the public API."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, HttpUrl


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorBody


class Health(BaseModel):
    status: Literal["ok", "degraded"]
    db_ok: bool
    latest_ground_ts: datetime | None
    latest_cams_ts: datetime | None
    latest_forecast_issue: datetime | None
    champion_model_version: str | None


class CityOut(BaseModel):
    slug: str
    name: str
    lat: float
    lon: float
    timezone: str
    has_forecast: bool


class CurrentAQI(BaseModel):
    city: str
    pm25: float
    aqi: int
    category: str
    observed_at: datetime
    source: str
    n_sensors: int


class ForecastHour(BaseModel):
    ts: datetime
    horizon: int
    pm25: float
    p10: float | None
    p90: float | None
    aqi: int
    category: str


class ForecastOut(BaseModel):
    city: str
    issue_time: datetime
    model_version: str
    hours: list[ForecastHour]


class HistoryPoint(BaseModel):
    ts: datetime
    observed: float | None
    forecast_24h: float | None
    p10_24h: float | None
    p90_24h: float | None


class HistoryOut(BaseModel):
    city: str
    days: int
    mae_24h: float | None
    points: list[HistoryPoint]


class HorizonMetrics(BaseModel):
    horizon: int
    model: str
    mae: float
    rmse: float | None
    r2: float | None
    aqi_category_accuracy: float | None
    unhealthy_recall: float | None
    persistence_mae: float | None
    cams_mae: float | None
    interval_coverage: float | None


class ModelMetricsOut(BaseModel):
    city: str
    version: str
    holdout_start: str | None
    horizons: list[HorizonMetrics]


class GuidanceOut(BaseModel):
    category: str
    language: Literal["en", "ur"]
    groups: dict[str, str]
    disclaimer: str


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    session_id: str | None = Field(default=None, max_length=64)
    city: str | None = Field(default=None, max_length=64)


class PushKeys(BaseModel):
    p256dh: str = Field(max_length=256)
    auth: str = Field(max_length=128)


class PushSubscriptionIn(BaseModel):
    endpoint: HttpUrl
    keys: PushKeys


class SubscribeIn(BaseModel):
    channel: Literal["email", "webpush"]
    city: str = Field(max_length=64)
    threshold_aqi: int = Field(default=151, ge=0, le=500)
    language: Literal["en", "ur"] = "en"
    email: EmailStr | None = None
    daily_digest: bool = False
    subscription: PushSubscriptionIn | None = None


class SubscribeOut(BaseModel):
    status: Literal["confirmation_sent", "subscribed"]
    message: str


class TestPushIn(BaseModel):
    endpoint: HttpUrl
