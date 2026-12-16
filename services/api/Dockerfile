# syntax=docker/dockerfile:1.7
# Build from the repo root:  docker build -f services/api/Dockerfile -t saans-api .
FROM python:3.12-slim AS builder
COPY --from=ghcr.io/astral-sh/uv:0.8 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY packages packages
COPY pipelines pipelines
COPY ml/pyproject.toml ml/pyproject.toml
COPY ml/src ml/src
COPY services/api/pyproject.toml services/api/pyproject.toml
COPY services/api/src services/api/src
RUN --mount=type=cache,id=s/f43aa998-65e5-4d6b-8265-59a2b8982dce-uv,target=/root/.cache/uv \
    uv sync --frozen --no-dev --package saans-api

FROM python:3.12-slim AS runtime
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 curl \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 saans
WORKDIR /app
COPY --from=builder --chown=saans:saans /app /app
COPY --chown=saans:saans ml/artifacts ml/artifacts
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
USER saans
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD curl -fsS http://127.0.0.1:8000/v1/health || exit 1
CMD ["uvicorn", "saans_api.asgi:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
