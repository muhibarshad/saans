"""Model registry: joblib artifacts on disk + model_versions rows in Postgres."""

from __future__ import annotations

import json
import logging
import subprocess
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import joblib
from sqlalchemy import Engine, select, update

from saans_core.db.models import ModelVersion
from saans_core.db.session import session_scope
from saans_ml.data import ML_DIR, load_city_id

logger = logging.getLogger(__name__)

ARTIFACTS_DIR = ML_DIR / "artifacts"


@dataclass
class Bundle:
    """Everything needed to forecast one horizon."""

    horizon: int
    model_name: str
    model: Any
    q10: Any
    q90: Any
    features: list[str]
    metrics: dict[str, Any] = field(default_factory=dict)
    version: str = ""


def git_sha() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
            cwd=ML_DIR,
        )
        return out.stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "nogit"


def new_version() -> str:
    return f"{datetime.now(UTC):%Y%m%d%H%M}-{git_sha()}"


def save_version(
    city: str, version: str, bundles: dict[int, Bundle], metadata: dict[str, Any]
) -> Path:
    out = ARTIFACTS_DIR / city / version
    out.mkdir(parents=True, exist_ok=True)
    for h, b in bundles.items():
        b.version = version
        joblib.dump(b, out / f"h{h}.joblib", compress=3)
    meta = {"city": city, "version": version, "git_sha": git_sha(), **metadata}
    (out / "metadata.json").write_text(json.dumps(meta, indent=2, default=str))
    return out


def register(
    engine: Engine, city: str, version: str, bundles: dict[int, Bundle], *, champion: bool
) -> None:
    """Insert model_versions rows; when `champion`, demote the previous champions first."""
    city_id = load_city_id(engine, city)
    with session_scope(engine) as session:
        if champion:
            session.execute(
                update(ModelVersion)
                .where(ModelVersion.city_id == city_id)
                .values(is_champion=False)
            )
        for h, b in bundles.items():
            session.add(
                ModelVersion(
                    city_id=city_id,
                    version=version,
                    horizon=h,
                    model_name=b.model_name,
                    metrics=json.loads(json.dumps(b.metrics, default=float)),
                    artifact_path=str(Path(city) / version / f"h{h}.joblib"),
                    is_champion=champion,
                )
            )
    logger.info("registered %s %s (champion=%s)", city, version, champion)


def load_champions(engine: Engine, city: str) -> dict[int, Bundle]:
    city_id = load_city_id(engine, city)
    with session_scope(engine) as session:
        rows = session.scalars(
            select(ModelVersion).where(
                ModelVersion.city_id == city_id, ModelVersion.is_champion.is_(True)
            )
        ).all()
        paths = {r.horizon: r.artifact_path for r in rows}
    if not paths:
        raise LookupError(f"no champion model registered for {city}")
    return {h: joblib.load(ARTIFACTS_DIR / p) for h, p in paths.items()}
