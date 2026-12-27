"""Register the newest bundled Lahore model as champion on an empty database.

Used once on a fresh deploy (for example Railway), where the model files ship in
the image but the model_versions table is empty. Does nothing if a champion exists.
"""

from __future__ import annotations

import logging
import sys

import joblib
import typer
from sqlalchemy import select

from saans_core.db.models import ModelVersion
from saans_core.db.session import get_engine, session_scope
from saans_ml.data import load_city_id
from saans_ml.registry import ARTIFACTS_DIR, register

logger = logging.getLogger("saans_ml.seed_champion")


def main(city: str = "lahore") -> None:
    engine = get_engine()
    city_id = load_city_id(engine, city)
    with session_scope(engine) as session:
        exists = session.scalars(
            select(ModelVersion.id).where(
                ModelVersion.city_id == city_id, ModelVersion.is_champion.is_(True)
            )
        ).first()
    if exists:
        typer.echo(f"champion already registered for {city}")
        return
    versions = sorted(p for p in (ARTIFACTS_DIR / city).iterdir() if p.is_dir())
    if not versions:
        typer.echo(f"no bundled models for {city}")
        return
    latest = versions[-1]
    bundles = {}
    for f in latest.glob("h*.joblib"):
        b = joblib.load(f)
        bundles[b.horizon] = b
    register(engine, city, latest.name, bundles, champion=True)
    typer.echo(f"registered {city} {latest.name} as champion ({len(bundles)} horizons)")


if __name__ == "__main__":
    main(*sys.argv[1:])
