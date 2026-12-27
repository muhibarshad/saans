"""POST /v1/chat: streams the agent's answer as Server-Sent Events.

Events (one JSON object per `data:` line):
  {"type": "token", "text": "..."}    incremental text
  {"type": "done", "session_id": "...", "grounded": true}
  {"type": "error", "code": "...", "message": "..."}
Conversations live only in process memory (no personal data stored in the database).

Bring your own key: Saans has no LLM key of its own. The visitor's browser sends its own key
in the `X-LLM-Key` header (and `X-LLM-Provider`: openai, gemini or anthropic) with every
question. The key is used for that one request only; it is never stored or logged.
Without a key the endpoint answers with a `key_required` error event and spends nothing.
"""

from __future__ import annotations

import json
import logging
import threading
import time
import uuid
from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import StreamingResponse
from pydantic_ai import Agent
from pydantic_ai.exceptions import ModelHTTPError
from pydantic_ai.messages import ModelMessage
from pydantic_ai.models import Model
from sqlalchemy import Engine

from saans_api.agent.agent import USAGE_LIMITS, build_model, ungrounded_numbers
from saans_api.agent.tools import AgentDeps, detect_language
from saans_api.deps import db_engine
from saans_api.ratelimit import limiter
from saans_api.schemas import ChatIn

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/v1", tags=["chat"])

SESSION_TTL_S = 3600
MAX_HISTORY = 12  # messages kept per session (keeps token cost low)
_sessions: dict[str, tuple[float, list[ModelMessage]]] = {}
_lock = threading.Lock()


def _history(session_id: str) -> list[ModelMessage]:
    now = time.monotonic()
    with _lock:
        for sid in [s for s, (t, _) in _sessions.items() if now - t > SESSION_TTL_S]:
            del _sessions[sid]
        return list(_sessions.get(session_id, (now, []))[1])


def _save(session_id: str, messages: list[ModelMessage]) -> None:
    with _lock:
        _sessions[session_id] = (time.monotonic(), messages[-MAX_HISTORY:])


def get_agent(request: Request) -> Agent[AgentDeps, str]:
    agent: Agent[AgentDeps, str] = request.app.state.agent
    return agent


def _sse(payload: dict[str, Any]) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


KEY_REQUIRED = "Add your own AI API key to use the assistant."
KEY_INVALID = "Your API key was rejected by the provider. Check the key and its credit."
UNAVAILABLE = "The assistant is unavailable right now."


def _error(code: str, message: str) -> str:
    return _sse({"type": "error", "code": code, "message": message})


async def _one(event: str) -> AsyncIterator[str]:
    yield event


async def stream_answer(
    agent: Agent[AgentDeps, str], body: ChatIn, engine: Engine, model: Model | None = None
) -> AsyncIterator[str]:
    session_id = body.session_id or uuid.uuid4().hex
    deps = AgentDeps(
        engine=engine,
        default_city=(body.city or "lahore").lower(),
        reply_language=detect_language(body.message),
    )
    text = ""
    try:
        async with agent.run_stream(
            body.message,
            model=model,
            deps=deps,
            message_history=_history(session_id),
            usage_limits=USAGE_LIMITS,
        ) as result:
            async for delta in result.stream_text(delta=True):
                text += delta
                yield _sse({"type": "token", "text": delta})
            _save(session_id, result.all_messages())
    except ModelHTTPError as exc:
        # Log only the status: provider error bodies can echo part of the visitor's key.
        logger.warning("chat provider error: status %s", exc.status_code)
        if exc.status_code in (400, 401, 403):
            yield _error("key_invalid", KEY_INVALID)
        else:
            yield _error("unavailable", UNAVAILABLE)
        return
    except Exception as exc:
        logger.warning("chat failed: %s", type(exc).__name__)
        yield _error("unavailable", UNAVAILABLE)
        return
    flagged = ungrounded_numbers(text, deps.tool_outputs)
    if flagged:
        logger.warning("chat reply has numbers not found in tool outputs: %s", sorted(flagged))
    yield _sse({"type": "done", "session_id": session_id, "grounded": not flagged})


@router.post("/chat")
@limiter.limit("10/minute")
async def chat(
    request: Request,
    body: ChatIn,
    engine: Annotated[Engine, Depends(db_engine)],
    agent: Annotated[Agent[AgentDeps, str], Depends(get_agent)],
    x_llm_key: Annotated[str | None, Header(include_in_schema=False)] = None,
    x_llm_provider: Annotated[str, Header(include_in_schema=False)] = "openai",
) -> StreamingResponse:
    stream: AsyncIterator[str]
    if x_llm_key:
        try:
            stream = stream_answer(agent, body, engine, build_model(x_llm_provider, x_llm_key))
        except ValueError:
            stream = _one(_error("key_invalid", KEY_INVALID))
    elif agent.model is not None:  # only in tests, which inject a fake model
        stream = stream_answer(agent, body, engine)
    else:
        stream = _one(_error("key_required", KEY_REQUIRED))
    return StreamingResponse(
        stream,
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
