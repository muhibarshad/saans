"""Fit production models on all data and register them."""

from __future__ import annotations

import logging
from typing import Any

import pandas as pd
from sqlalchemy import Engine

from saans_ml.compare import ComparisonResult, parse_variant
from saans_ml.features import build_horizon
from saans_ml.models import MODELS, build_model, build_quantile
from saans_ml.registry import Bundle, new_version, register, save_version

logger = logging.getLogger(__name__)


def fit_bundle(
    frame: pd.DataFrame, h: int, model_name: str, params: dict[str, Any], metrics: dict[str, Any]
) -> Bundle:
    """Fit point + P10/P90 models for horizon h on every labelled row of `frame`."""
    hd = build_horizon(frame, h)
    X, y = hd.X, hd.y
    max_rows = MODELS[model_name].max_train_rows
    Xp, yp = (X.iloc[-max_rows:], y.iloc[-max_rows:]) if max_rows else (X, y)
    model = build_model(model_name, params).fit(Xp, yp)
    q_params = params if model_name == "lightgbm" else {}
    q10 = build_quantile(0.1, q_params).fit(X, y)
    q90 = build_quantile(0.9, q_params).fit(X, y)
    return Bundle(
        horizon=h,
        model_name=model_name,
        model=model,
        q10=q10,
        q90=q90,
        features=list(X.columns),
        metrics={**metrics, "params": params},
    )


def train_champions(engine: Engine, frame: pd.DataFrame, comp: ComparisonResult) -> str:
    """Refit each horizon's CV-selected champion on all data, save and register it."""
    bundles: dict[int, Bundle] = {}
    for h, res in comp.results.items():
        name, params = parse_variant(res.champion, comp.tuned_params)
        metrics = {
            "variant": res.champion,
            "holdout": res.holdout[res.champion],
            "holdout_smog": res.holdout_smog.get(res.champion, {}),
            "cv": res.cv[res.champion],
            "baselines_holdout": {
                b: res.holdout[b] for b in ("persistence", "seasonal_persistence", "raw_cams")
            },
            "interval_coverage_p10_p90": res.interval_coverage,
        }
        bundles[h] = fit_bundle(frame, h, name, params, metrics)
        logger.info("fitted production model h=%d (%s)", h, res.champion)
    version = new_version()
    labelled = frame[frame["pm25"].notna()].index
    save_version(
        comp.city,
        version,
        bundles,
        {
            "features": bundles[min(bundles)].features,
            "train_range_utc": [str(labelled.min()), str(labelled.max())],
            "holdout_start_utc": str(comp.holdout_start),
            "champions": {h: comp.results[h].champion for h in bundles},
            "tuned_params": comp.tuned_params,
            "metrics": {h: b.metrics for h, b in bundles.items()},
        },
    )
    register(engine, comp.city, version, bundles, champion=True)
    return version
