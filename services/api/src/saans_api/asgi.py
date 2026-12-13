"""ASGI entry point: `uvicorn saans_api.asgi:app`."""

from saans_api.main import create_app

app = create_app()
