"""API endpoint, alert and agent tests. Needs Postgres; the LLM is faked (no API cost)."""

from __future__ import annotations

import json
import re
from collections.abc import AsyncIterator, Iterator
from datetime import timedelta
from email import message_from_bytes, policy
from email.message import EmailMessage
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from pydantic_ai.messages import ModelMessage
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, DeltaToolCalls, FunctionModel
from pydantic_ai.models.test import TestModel
from sqlalchemy import Engine, func, select, text

from saans_api.agent.agent import create_agent, ungrounded_numbers
from saans_api.alerts import email as email_mod
from saans_api.alerts.job import run_alerts
from saans_api.alerts.tokens import make_token
from saans_api.cache import clear_cache
from saans_api.deps import app_settings, db_engine
from saans_api.main import create_app
from saans_api.ratelimit import limiter
from saans_core.db.models import AlertLog, EmailSubscription, PushSubscription
from saans_core.db.session import session_scope
from saans_core.settings import Settings
from saans_core.time_utils import floor_hour, utc_now
from tests.conftest import TEST_DB_URL

pytestmark = pytest.mark.db
NOW = floor_hour(utc_now())


@pytest.fixture
def api_settings() -> Settings:
    return Settings(
        _env_file=None,
        database_url=TEST_DB_URL,
        app_secret_key=SecretStr("test-secret"),
        public_api_url="http://testserver",
    )


@pytest.fixture
def seeded(db: Engine) -> Engine:
    """Lahore: 30 h of observations (2 sensors), a 48 h forecast and a champion model."""
    with db.begin() as conn:
        conn.execute(text("TRUNCATE forecasts, model_versions, email_subscriptions, "
                          "push_subscriptions, alert_log RESTART IDENTITY"))  # fmt: skip
        for i in range(30):
            ts = NOW - timedelta(hours=i + 1)
            for sensor, val in ((1, 150.0 + i), (2, 160.0 + i)):
                conn.execute(
                    text(
                        "INSERT INTO ground_pm25_hourly (city_id, sensor_id, ts, location_id, "
                        "pm2_5, source) VALUES (1, :s, :ts, 10, :v, 'openaq')"
                    ),
                    {"s": sensor, "ts": ts, "v": val},
                )
        for h in range(1, 49):
            pm = 100.0 + 4 * h  # rises to 292 (Very Unhealthy)
            conn.execute(
                text(
                    "INSERT INTO forecasts (city_id, issue_time, horizon, target_ts, pm25, p10, "
                    "p90, aqi, category, model_version) VALUES (1, :it, :h, :ts, :pm, :lo, :hi, "
                    ":aqi, :cat, 'v-test')"
                ),
                {
                    "it": NOW,
                    "h": h,
                    "ts": NOW + timedelta(hours=h - 1),
                    "pm": pm,
                    "lo": pm * 0.8,
                    "hi": pm * 1.2,
                    "aqi": 200 if pm < 125.5 else 250,
                    "cat": "Unhealthy" if pm < 125.5 else "Very Unhealthy",
                },
            )
        conn.execute(
            text(
                "INSERT INTO model_versions (city_id, version, horizon, model_name, metrics, "
                "artifact_path, is_champion) VALUES (1, 'v-test', 24, 'lightgbm', :m, 'x', true)"
            ),
            {
                "m": json.dumps(
                    {
                        "variant": "lightgbm_tuned",
                        "holdout": {"mae": 20.5, "rmse": 30.1},
                        "baselines_holdout": {
                            "persistence": {"mae": 30.0},
                            "raw_cams": {"mae": 60.0},
                        },
                    }
                )
            },
        )
    return db


@pytest.fixture
def client(
    seeded: Engine, api_settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    monkeypatch.setattr(email_mod, "OUTBOX", tmp_path / "outbox")
    limiter.enabled = False
    clear_cache()
    app = create_app(api_settings, agent=create_agent(TestModel()))
    app.dependency_overrides[db_engine] = lambda: seeded
    app.dependency_overrides[app_settings] = lambda: api_settings
    with TestClient(app) as c:
        yield c
    limiter.enabled = True
    clear_cache()


def test_health_and_cities(client: TestClient) -> None:
    h = client.get("/v1/health").json()
    assert h["db_ok"] is True
    assert h["champion_model_version"] == "v-test"
    cities = client.get("/v1/cities").json()
    assert [c["slug"] for c in cities][:2] == ["lahore", "faisalabad"]
    assert cities[0]["has_forecast"] is True


def test_current_uses_latest_hour_mean(client: TestClient) -> None:
    r = client.get("/v1/cities/lahore/current")
    assert r.status_code == 200
    body = r.json()
    assert body["pm25"] == 155.0  # mean of 150 and 160 at the newest hour
    assert body["n_sensors"] == 2
    assert body["category"] == "Very Unhealthy"
    assert "x-request-id" in r.headers


def test_forecast_and_bounds(client: TestClient) -> None:
    body = client.get("/v1/cities/lahore/forecast?hours=12").json()
    assert len(body["hours"]) == 12
    assert body["model_version"] == "v-test"
    assert body["hours"][0]["p10"] <= body["hours"][0]["pm25"] <= body["hours"][0]["p90"]
    assert client.get("/v1/cities/lahore/forecast?hours=99").status_code == 422


def test_unknown_city_uses_error_schema(client: TestClient) -> None:
    r = client.get("/v1/cities/karachi/current")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "not_found"


def test_history_and_metrics(client: TestClient) -> None:
    hist = client.get("/v1/cities/lahore/history?days=2").json()
    assert hist["points"]
    metrics = client.get("/v1/model/metrics?city=lahore").json()
    assert metrics["horizons"][0]["mae"] == 20.5
    assert metrics["horizons"][0]["cams_mae"] == 60.0


def test_email_double_opt_in_flow(
    client: TestClient, seeded: Engine, api_settings: Settings, tmp_path: Path
) -> None:
    r = client.post(
        "/v1/alerts/subscribe",
        json={"channel": "email", "city": "lahore", "email": "Test@Example.com", "language": "ur"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "confirmation_sent"
    mails = list((tmp_path / "outbox").glob("*.eml"))
    assert len(mails) == 1
    body = _mail_text(mails[0])
    link = re.search(r"http://testserver/v1/alerts/confirm\?token=[\w.\-]+", body)
    assert link is not None

    with session_scope(seeded) as s:
        sub = s.scalar(select(EmailSubscription))
        assert sub is not None and sub.email == "test@example.com" and not sub.confirmed
        sub_id = sub.id

    assert "confirmed" in client.get(link.group(0).replace("http://testserver", "")).text
    with session_scope(seeded) as s:
        sub = s.get(EmailSubscription, sub_id)
        assert sub is not None and sub.confirmed

    bad = client.get("/v1/alerts/confirm?token=forged")
    assert "invalid" in bad.text.lower()

    unsub = make_token(api_settings, "unsubscribe", sub_id)
    assert "Unsubscribed" in client.get(f"/v1/alerts/unsubscribe?token={unsub}").text
    with session_scope(seeded) as s:
        assert s.get(EmailSubscription, sub_id) is None


def test_webpush_subscribe_requires_subscription(client: TestClient, seeded: Engine) -> None:
    assert (
        client.post(
            "/v1/alerts/subscribe", json={"channel": "webpush", "city": "lahore"}
        ).status_code
        == 422
    )
    ok = client.post(
        "/v1/alerts/subscribe",
        json={
            "channel": "webpush",
            "city": "lahore",
            "subscription": {
                "endpoint": "https://push.example.com/abc",
                "keys": {"p256dh": "k", "auth": "a"},
            },
        },
    )
    assert ok.json()["status"] == "subscribed"
    with session_scope(seeded) as s:
        assert s.scalar(select(func.count()).select_from(PushSubscription)) == 1


async def test_alert_job_sends_once_per_12h(
    seeded: Engine, api_settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(email_mod, "OUTBOX", tmp_path / "outbox")
    with session_scope(seeded) as s:
        s.add(EmailSubscription(email="a@b.co", city_id=1, threshold_aqi=151, language="en",
                                confirmed=True, daily_digest=False))  # fmt: skip
        s.add(EmailSubscription(email="c@d.co", city_id=1, threshold_aqi=301, language="en",
                                confirmed=True, daily_digest=False))  # fmt: skip
        s.add(EmailSubscription(email="x@y.co", city_id=1, threshold_aqi=0, language="en",
                                confirmed=False, daily_digest=False))  # fmt: skip

    first = await run_alerts(seeded, api_settings, now=NOW)
    second = await run_alerts(seeded, api_settings, now=NOW + timedelta(hours=1))

    assert first["email"] == 1  # only the confirmed subscriber whose threshold is reached
    assert second["email"] == 0  # 12 h cooldown
    raw = next((tmp_path / "outbox").glob("*.eml"))
    assert "List-Unsubscribe" in raw.read_bytes().decode("utf-8", "ignore")
    assert "AQI 250" in _mail_text(raw)
    with session_scope(seeded) as s:
        logs = s.scalars(select(AlertLog).where(AlertLog.kind == "alert")).all()
        assert len(logs) == 1 and logs[0].status == "dry-run" and logs[0].peak_aqi == 250


def _mail_text(path: Path) -> str:
    msg = message_from_bytes(path.read_bytes(), policy=policy.default)
    assert isinstance(msg, EmailMessage)
    part = msg.get_body(preferencelist=("plain",))
    assert part is not None
    return str(part.get_content())


def _sse_events(raw: str) -> list[dict[str, Any]]:
    return [json.loads(line[6:]) for line in raw.splitlines() if line.startswith("data: ")]


def test_chat_streams_and_calls_tools(client: TestClient) -> None:
    r = client.post("/v1/chat", json={"message": "kal Lahore mein jogging kab karun?"})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/event-stream")
    events = _sse_events(r.text)
    assert events[-1]["type"] == "done"
    assert any(e["type"] == "token" for e in events)


def _forecast_then_answer(answer: str) -> FunctionModel:
    """Fake LLM: first call the forecast tool, then reply with `answer` (streamed)."""

    async def stream(
        messages: list[ModelMessage], info: AgentInfo
    ) -> AsyncIterator[str | DeltaToolCalls]:
        if len(messages) == 1:
            yield {
                0: DeltaToolCall(name="get_forecast", json_args='{"city": "lahore", "hours": 6}')
            }
        else:
            for word in answer.split(" "):
                yield word + " "

    return FunctionModel(stream_function=stream)


def _client_with(model: FunctionModel, seeded: Engine, api_settings: Settings) -> TestClient:
    limiter.enabled = False
    app = create_app(api_settings, agent=create_agent(model))
    app.dependency_overrides[db_engine] = lambda: seeded
    return TestClient(app)


def test_grounded_answer_uses_tool_numbers(seeded: Engine, api_settings: Settings) -> None:
    pm = round(100.0 + 4 * 1)  # first forecast hour from the seeded data
    with _client_with(
        _forecast_then_answer(f"Abhi PM2.5 takreeban {pm} hai."), seeded, api_settings
    ) as c:
        events = _sse_events(c.post("/v1/chat", json={"message": "abhi hawa kaisi hai?"}).text)
    assert events[-1] == {**events[-1], "type": "done", "grounded": True}


def test_invented_number_is_flagged(seeded: Engine, api_settings: Settings) -> None:
    with _client_with(_forecast_then_answer("PM2.5 will be 777."), seeded, api_settings) as c:
        events = _sse_events(c.post("/v1/chat", json={"message": "forecast?"}).text)
    assert events[-1]["grounded"] is False


def _no_model_client(seeded: Engine, api_settings: Settings) -> TestClient:
    """The production setup: the agent has no model and no server-side key."""
    limiter.enabled = False
    app = create_app(api_settings)
    app.dependency_overrides[db_engine] = lambda: seeded
    return TestClient(app)


def test_chat_without_visitor_key_spends_nothing(seeded: Engine, api_settings: Settings) -> None:
    with _no_model_client(seeded, api_settings) as c:
        events = _sse_events(c.post("/v1/chat", json={"message": "aaj hawa kaisi hai?"}).text)
    assert events == [{**events[0], "type": "error", "code": "key_required"}]


def test_chat_rejects_unknown_provider(seeded: Engine, api_settings: Settings) -> None:
    with _no_model_client(seeded, api_settings) as c:
        r = c.post(
            "/v1/chat",
            json={"message": "hi"},
            headers={"X-LLM-Key": "k", "X-LLM-Provider": "nope"},
        )
    assert _sse_events(r.text)[0]["code"] == "key_invalid"


def test_chat_uses_the_visitors_key(
    seeded: Engine, api_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    from saans_api.routers import chat as chat_mod

    seen: list[tuple[str, str]] = []

    def fake_build(provider: str, key: str) -> TestModel:
        seen.append((provider, key))
        return TestModel()

    monkeypatch.setattr(chat_mod, "build_model", fake_build)
    with _no_model_client(seeded, api_settings) as c:
        r = c.post(
            "/v1/chat",
            json={"message": "kal jogging kab karun?"},
            headers={"X-LLM-Key": "visitor-key", "X-LLM-Provider": "gemini"},
        )
    assert seen == [("gemini", "visitor-key")]
    assert _sse_events(r.text)[-1]["type"] == "done"


def test_build_model_uses_only_the_given_key() -> None:
    from saans_api.agent.agent import build_model

    with pytest.raises(ValueError):
        build_model("openai", "   ")
    with pytest.raises(ValueError):
        build_model("other", "k")
    assert build_model("anthropic", "k").model_name == "claude-haiku-4-5"


def test_tools_report_unavailable_instead_of_guessing(db: Engine) -> None:
    from saans_api.agent import tools

    with db.begin() as conn:
        conn.execute(text("TRUNCATE forecasts"))
    deps = tools.AgentDeps(engine=db)
    assert tools.get_forecast(deps, "lahore")["error"] == "data unavailable"
    assert tools.get_current_aqi(deps, "nowhere")["error"] == "data unavailable"


def test_ungrounded_numbers_ignores_allowed_tokens() -> None:
    assert (
        ungrounded_numbers("Wear an N95 mask; P10-P90 range 180-240", [{"r": [180, 240]}]) == set()
    )
    assert ungrounded_numbers("AQI 312 tomorrow", [{"aqi": 250}]) == {"312"}


def test_guidance_endpoint(client: TestClient) -> None:
    body = client.get("/v1/guidance?category=Very Unhealthy&language=ur").json()
    assert set(body["groups"]) == {
        "general",
        "children_elderly",
        "asthma_heart",
        "outdoor_workers",
        "schools",
    }
    assert body["disclaimer"]
    assert client.get("/v1/guidance?category=smoky").status_code == 422
