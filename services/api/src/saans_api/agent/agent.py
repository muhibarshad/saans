"""The Saans air-quality agent (Pydantic AI). Runs only on the visitor's own API key."""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic_ai import Agent, RunContext
from pydantic_ai.models import Model
from pydantic_ai.settings import ModelSettings
from pydantic_ai.usage import UsageLimits

from saans_api.agent import tools
from saans_api.agent.tools import AgentDeps

SYSTEM_PROMPT = """\
You are Saans (سانس), a friendly air-quality assistant for Lahore and other Punjab cities.

Rules:
1. LANGUAGE: answer in the language and script of the user's latest message.
   - English question -> English answer.
   - Roman Urdu (Urdu written in Latin letters, e.g. "kal jogging kab karun?") -> Roman Urdu answer.
   - Urdu script (اردو) -> Urdu script answer.
   get_health_guidance returns text in English or Urdu script to match; for Roman Urdu answers,
   paraphrase its English text in Roman Urdu.
2. NUMBERS: never state an AQI, PM2.5 value, time or range that is not in a tool result from this
   conversation. If a tool returns an error or "data unavailable", say the data is unavailable
   right now; do not guess.
3. FORECASTS: every PM2.5 forecast you mention must include its time (as given by the tool) and its
   range (range_p10_p90), e.g. "kal subah 8 baje: PM2.5 180–240 µg/m³ (Very Unhealthy)".
   Tool results include a ready-made "line" with time and range: quote it as is (translated
   words are fine; keep the numbers). For "best time" questions call get_best_time_window with
   day="tomorrow" for kal/tomorrow, "today" for aaj/today, else "any".
4. HEALTH: advice only from get_health_guidance (pick the group that fits the question, e.g.
   children_elderly for kids). No diagnoses; for symptoms suggest a doctor.
5. Keep answers short (3–6 lines), practical and kind.
6. Off-topic questions: politely steer back to air quality.
7. If no city is mentioned, use the default city {default_city}.
PM2.5 is in µg/m³; AQI is the US EPA index (2024 breakpoints).
"""

MODEL_SETTINGS: ModelSettings = {"max_tokens": 400, "temperature": 0.3}
USAGE_LIMITS = UsageLimits(request_limit=6, total_tokens_limit=12_000)


Provider = Literal["openai", "gemini", "anthropic"]

# Visitors bring their own key; Saans never uses a key of its own. All three providers are
# reached through their OpenAI-compatible endpoints, so no extra SDKs are needed.
_PROVIDERS: dict[str, tuple[str | None, str]] = {
    "openai": (None, "gpt-4o-mini"),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai/", "gemini-2.5-flash"),
    "anthropic": ("https://api.anthropic.com/v1/", "claude-haiku-4-5"),
}
MAX_KEY_LENGTH = 300


def build_model(provider: str, api_key: str) -> Model:
    """Model for one chat request, built from the visitor's own key.

    The key lives only in this object for the length of the request: it is never stored,
    logged or written to the database.
    """
    if provider not in _PROVIDERS:
        raise ValueError(f"unknown provider: {provider}")
    key = api_key.strip()
    if not key or len(key) > MAX_KEY_LENGTH:
        raise ValueError("invalid key")
    from pydantic_ai.models.openai import OpenAIChatModel
    from pydantic_ai.providers.openai import OpenAIProvider

    base_url, model_name = _PROVIDERS[provider]
    return OpenAIChatModel(model_name, provider=OpenAIProvider(base_url=base_url, api_key=key))


def create_agent(model: Model | str | None = None) -> Agent[AgentDeps, str]:
    agent: Agent[AgentDeps, str] = Agent(
        model,
        deps_type=AgentDeps,
        model_settings=MODEL_SETTINGS,
        defer_model_check=True,
    )

    @agent.instructions
    def _instructions(ctx: RunContext[AgentDeps]) -> str:
        return SYSTEM_PROMPT.format(default_city=ctx.deps.default_city) + (
            f"\nThe user's latest message is in {ctx.deps.reply_language}. "
            f"Write your whole answer in {ctx.deps.reply_language}."
        )

    @agent.tool
    def list_cities(ctx: RunContext[AgentDeps]) -> dict[str, Any]:
        """List the cities Saans covers."""
        return tools.list_cities(ctx.deps)

    @agent.tool
    def get_current_aqi(ctx: RunContext[AgentDeps], city: str) -> dict[str, Any]:
        """Latest measured PM2.5 and US AQI for a city (slug, e.g. 'lahore')."""
        return tools.get_current_aqi(ctx.deps, city)

    @agent.tool
    def get_forecast(ctx: RunContext[AgentDeps], city: str, hours: int = 24) -> dict[str, Any]:
        """Hourly PM2.5 forecast (with P10–P90 range and AQI category) for 1–48 hours."""
        return tools.get_forecast(ctx.deps, city, hours)

    @agent.tool
    def get_best_time_window(
        ctx: RunContext[AgentDeps], city: str, activity: str, day: str = "any"
    ) -> dict[str, Any]:
        """Cleanest 3-hour window for an activity (jogging, walk). day: today/tomorrow/any."""
        return tools.get_best_time_window(ctx.deps, city, activity, day)

    @agent.tool
    def get_health_guidance(
        ctx: RunContext[AgentDeps], category: str, group: str = "general", language: str = "en"
    ) -> dict[str, Any]:
        """Fixed health advice for an AQI category. group: general, children_elderly,
        asthma_heart, outdoor_workers, schools. language: en or ur."""
        # Language follows the user's message, not the model's guess.
        lang = "ur" if ctx.deps.reply_language.startswith("Urdu") else "en"
        return tools.get_health_guidance(ctx.deps, category, group, lang)

    return agent


_NUMBER = re.compile(r"(?<![\w.])(\d{2,4})(?!\w)(?!\.\d)")
_ALLOWED = {"10", "90", "24", "48", "25", "95", "2024"}  # P10/P90, 24 h, 48 h, N95, PM2.5...


def ungrounded_numbers(reply: str, tool_outputs: list[Any]) -> set[str]:
    """Numbers (2–4 digits) in the reply that appear in no tool output.

    Used to log/flag possible invented values; times like '08' in '08:00' are ignored.
    """
    blob = " ".join(str(o) for o in tool_outputs)
    # 0-24 are clock hours ("raat 11 baje"); forecast values that small are rare and harmless.
    found = {n for n in _NUMBER.findall(reply) if int(n) > 24} - _ALLOWED
    return {n for n in found if not re.search(rf"(?<!\d){n}(?!\d)", blob)}
