"""Weekly champion/challenger retraining.

Challenger = the champion's model type and hyper-parameters, refit on everything before
the last 14 days. Both are scored on the last 14 days. The challenger is promoted (refit
on all data and registered as champion) ONLY if mean MAE improves and mean
'Unhealthy or worse' recall does not drop. Every decision is appended to
ml/reports/retrain_log.md.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime

import numpy as np
import pandas as pd
from sklearn.base import clone
from sqlalchemy import Engine

from saans_ml.data import REPORTS_DIR, build_city_frame
from saans_ml.features import build_horizon
from saans_ml.models import MODELS
from saans_ml.registry import Bundle, load_champions, new_version, register, save_version
from saans_ml.train import fit_bundle
from saans_ml.validate import regression_metrics

logger = logging.getLogger(__name__)

EVAL_DAYS = 14
LOG_PATH = REPORTS_DIR / "retrain_log.md"


@dataclass(frozen=True)
class Decision:
    promote: bool
    champion_mae: float
    challenger_mae: float
    champion_recall: float
    challenger_recall: float
    reason: str


def decide(champ: list[dict[str, float]], chall: list[dict[str, float]]) -> Decision:
    c_mae = float(np.mean([m["mae"] for m in champ]))
    n_mae = float(np.mean([m["mae"] for m in chall]))
    c_rec = float(np.nanmean([m.get("unhealthy_recall", np.nan) for m in champ]))
    n_rec = float(np.nanmean([m.get("unhealthy_recall", np.nan) for m in chall]))
    recall_ok = np.isnan(c_rec) or (not np.isnan(n_rec) and n_rec >= c_rec)
    if n_mae < c_mae and recall_ok:
        return Decision(True, c_mae, n_mae, c_rec, n_rec, "MAE improved and recall held")
    why = "MAE did not improve" if n_mae >= c_mae else "Unhealthy recall dropped"
    return Decision(False, c_mae, n_mae, c_rec, n_rec, why)


def _fit_challenger(champion: Bundle, X: pd.DataFrame, y: pd.Series) -> object:
    max_rows = MODELS[champion.model_name].max_train_rows
    if max_rows:
        X, y = X.iloc[-max_rows:], y.iloc[-max_rows:]
    return clone(champion.model).fit(X, y)


def retrain(engine: Engine, city: str) -> Decision:
    champions = load_champions(engine, city)
    frame = build_city_frame(engine, city)
    champ_m: list[dict[str, float]] = []
    chall_m: list[dict[str, float]] = []
    for h, bundle in sorted(champions.items()):
        hd = build_horizon(frame, h)
        cutoff = hd.target_ts.max() - pd.Timedelta(days=EVAL_DAYS)
        train, test = (hd.target_ts <= cutoff).to_numpy(), (hd.target_ts > cutoff).to_numpy()
        X_test, y_test = hd.X.loc[test, bundle.features], hd.y[test].to_numpy()
        challenger = _fit_challenger(bundle, hd.X.loc[train, bundle.features], hd.y[train])
        champ_m.append(regression_metrics(y_test, bundle.model.predict(X_test)))
        chall_m.append(regression_metrics(y_test, challenger.predict(X_test)))  # type: ignore[attr-defined]
    decision = decide(champ_m, chall_m)
    logger.info("%s retrain: %s", city, decision)
    if decision.promote:
        bundles = {
            h: fit_bundle(frame, h, b.model_name, b.metrics.get("params", {}), {"retrained": True})
            for h, b in champions.items()
        }
        version = new_version()
        save_version(city, version, bundles, {"retrain_decision": decision.__dict__})
        register(engine, city, version, bundles, champion=True)
    _log(city, decision)
    return decision


def _log(city: str, d: Decision) -> None:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    if not LOG_PATH.exists():
        LOG_PATH.write_text(
            "# Retrain log\n\n| when (UTC) | city | champion MAE | challenger MAE "
            "| champion recall | challenger recall | promoted | reason |\n"
            "| --- | --- | --- | --- | --- | --- | --- | --- |\n"
        )
    with LOG_PATH.open("a") as f:
        f.write(
            f"| {datetime.now(UTC):%Y-%m-%d %H:%M} | {city} | {d.champion_mae:.2f} "
            f"| {d.challenger_mae:.2f} | {d.champion_recall:.2f} | {d.challenger_recall:.2f} "
            f"| {'yes' if d.promote else 'no'} | {d.reason} |\n"
        )
