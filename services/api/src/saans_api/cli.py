"""`saans-api` CLI: serve, send-alerts, gen-vapid."""

from __future__ import annotations

import asyncio
from typing import Annotated

import typer

from saans_core.logs import configure_logging
from saans_core.settings import get_settings

app = typer.Typer(help="Saans API service.", no_args_is_help=True, add_completion=False)


@app.callback()
def _main() -> None:
    configure_logging(get_settings().log_level)


@app.command()
def serve(
    host: Annotated[str, typer.Option()] = "127.0.0.1",
    port: Annotated[int, typer.Option()] = 8000,
    reload: Annotated[bool, typer.Option()] = False,
) -> None:
    """Run the API with uvicorn."""
    import uvicorn

    uvicorn.run("saans_api.asgi:app", host=host, port=port, reload=reload, log_config=None)


@app.command("send-alerts")
def send_alerts() -> None:
    """Send due email / web-push alerts and the 7 AM digest (run hourly after predict)."""
    from saans_api.alerts.job import run_alerts
    from saans_core.db.session import get_engine

    counts = asyncio.run(run_alerts(get_engine(), get_settings()))
    typer.echo(f"alerts: {counts}")


@app.command("gen-vapid")
def gen_vapid() -> None:
    """Print a new VAPID key pair for Web Push; paste into .env."""
    from saans_api.alerts.push import generate_vapid_keys

    public, private = generate_vapid_keys()
    typer.echo(f"VAPID_PUBLIC_KEY={public}\nVAPID_PRIVATE_KEY={private}")


@app.command("export-openapi")
def export_openapi(
    out: Annotated[str, typer.Option(help="Output path")] = "apps/web/openapi.json",
) -> None:
    """Write the OpenAPI schema (used to generate the web app's typed client)."""
    import json
    from pathlib import Path

    from pydantic_ai.models.test import TestModel

    from saans_api.agent.agent import create_agent
    from saans_api.main import create_app

    schema = create_app(agent=create_agent(TestModel())).openapi()
    Path(out).write_text(json.dumps(schema, indent=1), encoding="utf-8")
    typer.echo(f"wrote {out}")


if __name__ == "__main__":  # pragma: no cover
    app()
