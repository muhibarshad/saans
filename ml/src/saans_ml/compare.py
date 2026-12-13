"""Model comparison: CV every model on every horizon, tune the top 3, score the holdout.

Selection uses CV on the training period only; the 60-day holdout is scored once at the
end and never used for choosing models or hyper-parameters.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import optuna
import pandas as pd
from sklearn.base import RegressorMixin, clone

from saans_ml import HORIZONS, SEED
from saans_ml.features import HorizonData, build_horizon
from saans_ml.models import MODELS, build_model, build_quantile, search_space
from saans_ml.validate import (
    cv_folds,
    holdout_split,
    interval_coverage,
    regression_metrics,
    smog_mask,
)

logger = logging.getLogger(__name__)

BASELINES = ("persistence", "seasonal_persistence", "raw_cams")
TUNE_HORIZON = 24
TUNE_FOLDS = 3


@dataclass
class HorizonResult:
    horizon: int
    cv: dict[str, dict[str, float]] = field(default_factory=dict)  # model -> mean CV metrics
    holdout: dict[str, dict[str, float]] = field(default_factory=dict)
    holdout_smog: dict[str, dict[str, float]] = field(default_factory=dict)
    champion: str = ""
    interval_coverage: float = float("nan")
    holdout_pred: pd.DataFrame | None = None  # actual, champion, baselines, p10, p90


@dataclass
class ComparisonResult:
    city: str
    results: dict[int, HorizonResult]
    tuned_params: dict[str, dict[str, Any]]
    pooled_vs_direct: dict[str, float]
    holdout_start: pd.Timestamp
    train_range: tuple[str, str]
    fitted: dict[int, dict[str, Any]] = field(default_factory=dict)  # h -> fitted objects


def _fit(
    model: RegressorMixin, X: pd.DataFrame, y: pd.Series, max_rows: int | None
) -> RegressorMixin:
    if max_rows is not None and len(X) > max_rows:
        X, y = X.iloc[-max_rows:], y.iloc[-max_rows:]
    return model.fit(X, y)


def cv_score(
    name: str, params: dict[str, Any], hd: HorizonData, n_splits: int = 4
) -> dict[str, float]:
    """Mean CV metrics of one model configuration on the training rows of `hd`."""
    spec = MODELS[name]
    rows: list[dict[str, float]] = []
    for tr, va in cv_folds(len(hd.X), hd.horizon, n_splits):
        model = _fit(build_model(name, params), hd.X.iloc[tr], hd.y.iloc[tr], spec.max_train_rows)
        rows.append(regression_metrics(hd.y.iloc[va].to_numpy(), model.predict(hd.X.iloc[va])))
    return _mean(rows)


def _baseline_cv(hd: HorizonData, n_splits: int = 4) -> dict[str, dict[str, float]]:
    out: dict[str, dict[str, float]] = {}
    for b in BASELINES:
        rows = [
            regression_metrics(hd.y.iloc[va].to_numpy(), hd.baselines[b].iloc[va].to_numpy())
            for _, va in cv_folds(len(hd.X), hd.horizon, n_splits)
        ]
        out[b] = _mean(rows)
    return out


def _mean(rows: list[dict[str, float]]) -> dict[str, float]:
    keys = rows[0].keys()
    return {k: float(np.nanmean([r.get(k, np.nan) for r in rows])) for k in keys}


def _subset(hd: HorizonData, mask: np.ndarray) -> HorizonData:
    return HorizonData(hd.horizon, hd.X[mask], hd.y[mask], hd.target_ts[mask], hd.baselines[mask])


def tune(name: str, hd_train: HorizonData, n_trials: int, timeout_s: float) -> dict[str, Any]:
    """Optuna (TPE, seeded) minimising mean CV MAE at the tuning horizon."""

    def objective(trial: optuna.Trial) -> float:
        params = search_space(name, trial)
        return cv_score(name, params, hd_train, n_splits=TUNE_FOLDS)["mae"]

    optuna.logging.set_verbosity(optuna.logging.WARNING)
    study = optuna.create_study(direction="minimize", sampler=optuna.samplers.TPESampler(seed=SEED))
    study.optimize(objective, n_trials=n_trials, timeout=timeout_s)
    logger.info(
        "tuned %s: best CV MAE %.2f after %d trials", name, study.best_value, len(study.trials)
    )
    return dict(study.best_params)


def pooled_vs_direct(frame: pd.DataFrame, horizons: tuple[int, ...]) -> dict[str, float]:
    """Compare one LightGBM per horizon against one LightGBM with horizon as a feature."""
    parts = []
    direct_mae = []
    for h in horizons:
        hd = build_horizon(frame, h)
        split = holdout_split(hd.target_ts)
        tr = _subset(hd, split.train)
        direct_mae.append(cv_score("lightgbm", {}, tr)["mae"])
        X = tr.X.assign(horizon=h)
        parts.append((X, tr.y, tr.target_ts))
    X = pd.concat([p[0] for p in parts])
    y = pd.concat([p[1] for p in parts])
    order = np.argsort(pd.concat([p[2] for p in parts]).to_numpy(), kind="stable")
    X, y = X.iloc[order], y.iloc[order]
    pooled = []
    gap = len(horizons) * max(horizons)  # ~48 h of stacked rows
    for tr_idx, va_idx in cv_folds(len(X), gap):
        model = build_model("lightgbm").fit(X.iloc[tr_idx], y.iloc[tr_idx])
        pooled.append(
            regression_metrics(y.iloc[va_idx].to_numpy(), model.predict(X.iloc[va_idx]))["mae"]
        )
    return {
        "direct_mean_cv_mae": float(np.mean(direct_mae)),
        "pooled_mean_cv_mae": float(np.mean(pooled)),
    }


def run_comparison(
    frame: pd.DataFrame,
    city: str,
    *,
    horizons: tuple[int, ...] = HORIZONS,
    n_trials: int = 50,
    tune_timeout_s: float = 900,
    models: tuple[str, ...] | None = None,
) -> ComparisonResult:
    names = models or tuple(MODELS)
    data = {h: build_horizon(frame, h) for h in horizons}
    splits = {h: holdout_split(data[h].target_ts) for h in horizons}
    train = {h: _subset(data[h], splits[h].train) for h in horizons}
    results = {h: HorizonResult(h) for h in horizons}

    for h in horizons:
        t0 = time.monotonic()
        results[h].cv |= _baseline_cv(train[h])
        for name in names:
            results[h].cv[name] = cv_score(name, {}, train[h])
        logger.info("h=%d CV done in %.0fs", h, time.monotonic() - t0)

    top3 = _top_models(results, names, k=3)
    tune_h = TUNE_HORIZON if TUNE_HORIZON in horizons else horizons[len(horizons) // 2]
    tuned = {n: tune(n, train[tune_h], n_trials, tune_timeout_s) for n in top3}
    for h in horizons:
        for name, params in tuned.items():
            results[h].cv[f"{name}_tuned"] = cv_score(name, params, train[h])

    comparison = ComparisonResult(
        city=city,
        results=results,
        tuned_params=tuned,
        pooled_vs_direct=pooled_vs_direct(frame, horizons),
        holdout_start=splits[horizons[0]].holdout_start,
        train_range=(
            str(train[horizons[0]].target_ts.min()),
            str(splits[horizons[0]].holdout_start),
        ),
    )
    for h in horizons:
        _score_holdout(comparison, h, data[h], splits[h].train, splits[h].holdout, names, tuned)
    return comparison


def _top_models(results: dict[int, HorizonResult], names: tuple[str, ...], k: int) -> list[str]:
    mean_mae = {n: float(np.mean([r.cv[n]["mae"] for r in results.values()])) for n in names}
    return sorted(mean_mae, key=mean_mae.__getitem__)[:k]


def parse_variant(variant: str, tuned: dict[str, dict[str, Any]]) -> tuple[str, dict[str, Any]]:
    if variant.endswith("_tuned"):
        base = variant.removesuffix("_tuned")
        return base, tuned[base]
    return variant, {}


def _score_holdout(
    comp: ComparisonResult,
    h: int,
    hd: HorizonData,
    train_mask: np.ndarray,
    hold_mask: np.ndarray,
    names: tuple[str, ...],
    tuned: dict[str, dict[str, Any]],
) -> None:
    res = comp.results[h]
    tr, ho = _subset(hd, train_mask), _subset(hd, hold_mask)
    smog = smog_mask(ho.target_ts)
    y_true = ho.y.to_numpy()
    preds: dict[str, np.ndarray] = {b: ho.baselines[b].to_numpy() for b in BASELINES}
    fitted: dict[str, RegressorMixin] = {}
    for variant in [*names, *(f"{n}_tuned" for n in tuned)]:
        base, params = parse_variant(variant, tuned)
        model = _fit(build_model(base, params), tr.X, tr.y, MODELS[base].max_train_rows)
        fitted[variant] = model
        preds[variant] = model.predict(ho.X)
    for name, p in preds.items():
        res.holdout[name] = regression_metrics(y_true, p)
        res.holdout_smog[name] = (
            regression_metrics(y_true[smog], p[smog]) if smog.any() else {"n": 0.0}
        )
    model_variants = [v for v in res.cv if v not in BASELINES]
    res.champion = min(model_variants, key=lambda v: res.cv[v]["mae"])  # chosen on CV only
    champ_base, champ_params = parse_variant(res.champion, tuned)
    q_params = champ_params if champ_base == "lightgbm" else {}
    q10 = build_quantile(0.1, q_params).fit(tr.X, tr.y)
    q90 = build_quantile(0.9, q_params).fit(tr.X, tr.y)
    p10, p90 = q10.predict(ho.X), q90.predict(ho.X)
    res.interval_coverage = interval_coverage(y_true, p10, p90)
    res.holdout_pred = pd.DataFrame(
        {
            "target_ts": ho.target_ts.to_numpy(),
            "actual": y_true,
            "champion": preds[res.champion],
            "p10": p10,
            "p90": p90,
            **{b: preds[b] for b in BASELINES},
        },
        index=ho.X.index,
    )
    comp.fitted[h] = {"champion": fitted[res.champion], "train": tr, "holdout": ho}
    logger.info(
        "h=%d champion=%s holdout MAE %.1f (persistence %.1f, CAMS %.1f), P10-P90 coverage %.0f%%",
        h,
        res.champion,
        res.holdout[res.champion]["mae"],
        res.holdout["persistence"]["mae"],
        res.holdout["raw_cams"]["mae"],
        100 * res.interval_coverage,
    )


def clone_model(model: RegressorMixin) -> RegressorMixin:
    return clone(model)
