"""Model zoo. Every model is an sklearn Pipeline trained on log1p(PM2.5)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from lightgbm import LGBMRegressor
from sklearn.base import RegressorMixin
from sklearn.compose import TransformedTargetRegressor
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import PolynomialFeatures, StandardScaler
from sklearn.svm import SVR
from sklearn.tree import DecisionTreeRegressor

from saans_ml import SEED

Builder = Callable[[dict[str, Any]], RegressorMixin]


@dataclass(frozen=True)
class ModelSpec:
    name: str
    build: Builder
    default_params: dict[str, Any] = field(default_factory=dict)
    max_train_rows: int | None = None  # subsample (most recent rows) for slow models


def _log_target(pipe: Pipeline) -> TransformedTargetRegressor:
    return TransformedTargetRegressor(
        regressor=pipe, func=np.log1p, inverse_func=np.expm1, check_inverse=False
    )


def _dense(model: Any, *, scale: bool = True, poly: bool = False) -> TransformedTargetRegressor:
    steps: list[tuple[str, Any]] = [("impute", SimpleImputer(strategy="median"))]
    if poly:
        steps.append(("poly", PolynomialFeatures(degree=2, include_bias=False)))
    if scale:
        steps.append(("scale", StandardScaler()))
    steps.append(("model", model))
    return _log_target(Pipeline(steps))


def _native(model: Any) -> TransformedTargetRegressor:
    """Models that handle NaN themselves."""
    return _log_target(Pipeline([("model", model)]))


def _lgbm(p: dict[str, Any], **extra: Any) -> LGBMRegressor:
    params = {
        "n_estimators": 600,
        "learning_rate": 0.03,
        "num_leaves": 31,
        "min_child_samples": 40,
        "subsample": 0.8,
        "subsample_freq": 1,
        "colsample_bytree": 0.8,
        "reg_lambda": 1.0,
        "random_state": SEED,
        "n_jobs": 8,
        "verbose": -1,
    }
    return LGBMRegressor(**(params | p | extra))


MODELS: dict[str, ModelSpec] = {
    "linear": ModelSpec("linear", lambda p: _dense(LinearRegression(**p))),
    "ridge": ModelSpec("ridge", lambda p: _dense(Ridge(**({"alpha": 1.0} | p)))),
    "poly2_ridge": ModelSpec(
        "poly2_ridge", lambda p: _dense(Ridge(**({"alpha": 30.0} | p)), poly=True)
    ),
    "svr_rbf": ModelSpec(
        "svr_rbf",
        lambda p: _dense(SVR(**({"C": 3.0, "epsilon": 0.05, "gamma": "scale"} | p))),
        max_train_rows=8000,
    ),
    "decision_tree": ModelSpec(
        "decision_tree",
        lambda p: _dense(
            DecisionTreeRegressor(
                **({"max_depth": 10, "min_samples_leaf": 20} | p), random_state=SEED
            ),
            scale=False,
        ),
    ),
    "random_forest": ModelSpec(
        "random_forest",
        lambda p: _dense(
            RandomForestRegressor(
                **({"n_estimators": 200, "min_samples_leaf": 5, "max_features": 0.5} | p),
                random_state=SEED,
                n_jobs=8,
            ),
            scale=False,
        ),
    ),
    "hist_gb": ModelSpec(
        "hist_gb",
        lambda p: _native(
            HistGradientBoostingRegressor(
                **({"max_iter": 500, "learning_rate": 0.05, "l2_regularization": 1.0} | p),
                random_state=SEED,
            )
        ),
    ),
    "lightgbm": ModelSpec("lightgbm", lambda p: _native(_lgbm(p))),
}


def build_model(name: str, params: dict[str, Any] | None = None) -> RegressorMixin:
    return MODELS[name].build(params or {})


def build_quantile(alpha: float, params: dict[str, Any] | None = None) -> RegressorMixin:
    """LightGBM quantile regressor on log1p target (quantiles survive monotone transforms)."""
    return _native(_lgbm(params or {}, objective="quantile", alpha=alpha))


def search_space(name: str, trial: Any) -> dict[str, Any]:
    """Optuna search spaces for the models we may tune."""
    if name == "lightgbm":
        return {
            "n_estimators": trial.suggest_int("n_estimators", 200, 1500, step=100),
            "learning_rate": trial.suggest_float("learning_rate", 0.01, 0.1, log=True),
            "num_leaves": trial.suggest_int("num_leaves", 15, 127, log=True),
            "min_child_samples": trial.suggest_int("min_child_samples", 10, 200, log=True),
            "colsample_bytree": trial.suggest_float("colsample_bytree", 0.4, 1.0),
            "subsample": trial.suggest_float("subsample", 0.5, 1.0),
            "reg_lambda": trial.suggest_float("reg_lambda", 1e-3, 30, log=True),
        }
    if name == "hist_gb":
        return {
            "max_iter": trial.suggest_int("max_iter", 200, 1200, step=100),
            "learning_rate": trial.suggest_float("learning_rate", 0.01, 0.15, log=True),
            "max_leaf_nodes": trial.suggest_int("max_leaf_nodes", 15, 127, log=True),
            "min_samples_leaf": trial.suggest_int("min_samples_leaf", 10, 200, log=True),
            "l2_regularization": trial.suggest_float("l2_regularization", 1e-3, 30, log=True),
        }
    if name == "random_forest":
        return {
            "n_estimators": trial.suggest_int("n_estimators", 100, 400, step=50),
            "min_samples_leaf": trial.suggest_int("min_samples_leaf", 1, 50, log=True),
            "max_features": trial.suggest_float("max_features", 0.2, 1.0),
            "max_depth": trial.suggest_int("max_depth", 6, 30),
        }
    if name in ("ridge", "poly2_ridge"):
        return {"alpha": trial.suggest_float("alpha", 1e-2, 1e3, log=True)}
    if name == "svr_rbf":
        return {
            "C": trial.suggest_float("C", 0.1, 30, log=True),
            "epsilon": trial.suggest_float("epsilon", 0.01, 0.3, log=True),
        }
    if name == "decision_tree":
        return {
            "max_depth": trial.suggest_int("max_depth", 3, 25),
            "min_samples_leaf": trial.suggest_int("min_samples_leaf", 5, 200, log=True),
        }
    return {}
