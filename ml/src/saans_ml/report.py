"""Write model_comparison.md and the figures from a ComparisonResult."""

from __future__ import annotations

import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.inspection import permutation_importance

from saans_ml import SEED
from saans_ml.compare import BASELINES, ComparisonResult
from saans_ml.data import REPORTS_DIR

FIG_DIR = REPORTS_DIR / "figures"
METRICS = ("mae", "rmse", "r2", "smape", "aqi_cat_acc", "unhealthy_recall")
HEADERS = ("MAE", "RMSE", "R²", "sMAPE %", "AQI cat acc", "Unhealthy recall")


def _fmt(v: float, metric: str) -> str:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "–"
    if metric in ("aqi_cat_acc", "unhealthy_recall", "r2"):
        return f"{v:.2f}"
    return f"{v:.1f}"


def _improvement(model_mae: float, base_mae: float) -> str:
    return f"{100 * (base_mae - model_mae) / base_mae:+.1f}%"


def comparison_markdown(comp: ComparisonResult) -> str:
    pvd = comp.pooled_vs_direct
    direct, pooled = pvd["direct_mean_cv_mae"], pvd["pooled_mean_cv_mae"]
    winner = "direct" if direct <= pooled else "pooled"
    lines = [
        f"# Model comparison: {comp.city}",
        "",
        f"- Training targets: {comp.train_range[0]} → {comp.train_range[1]} (UTC)",
        f"- Holdout: target hours after {comp.holdout_start}"
        " (last 60 days, never used for selection)",
        "- CV: expanding-window TimeSeriesSplit (4 folds, gap = horizon)."
        " Champion = lowest CV MAE.",
        "- All models trained on log1p(PM2.5). Units µg/m³. **Bold** = champion.",
        "- Direct (one model per horizon) vs pooled (horizon as feature), LightGBM mean CV"
        f" MAE: direct {direct:.2f}, pooled {pooled:.2f} → {winner} is better.",
        f"- Tuned (Optuna, seed 42, at h=24): {', '.join(comp.tuned_params) or 'none'}",
        "",
        "## Summary (holdout)",
        "",
        "| h | champion | MAE | vs persistence | vs raw CAMS | smog-season MAE"
        " | P10–P90 coverage |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for h, r in sorted(comp.results.items()):
        c = r.champion
        mae = r.holdout[c]["mae"]
        smog = r.holdout_smog.get(c, {}).get("mae", float("nan"))
        lines.append(
            f"| {h} | {c} | {mae:.1f} | {_improvement(mae, r.holdout['persistence']['mae'])}"
            f" | {_improvement(mae, r.holdout['raw_cams']['mae'])} | {_fmt(smog, 'mae')}"
            f" | {100 * r.interval_coverage:.0f}% |"
        )
    for h, r in sorted(comp.results.items()):
        lines += ["", f"## Horizon {h} h", "", _table(r.holdout, r.champion, "Holdout")]
        if any(v.get("n", 0) for v in r.holdout_smog.values()):
            lines += ["", _table(r.holdout_smog, r.champion, "Holdout, smog season (Nov–Jan)")]
        lines += ["", _table(r.cv, r.champion, "Cross-validation (training period)")]
    lines += ["", "## Tuned hyper-parameters", ""]
    lines += [f"- {n}: `{p}`" for n, p in comp.tuned_params.items()] or ["- none"]
    return "\n".join(lines) + "\n"


def _table(metrics: dict[str, dict[str, float]], champion: str, title: str) -> str:
    rows = [
        f"**{title}**",
        "",
        "| model | " + " | ".join(HEADERS) + " |",
        "|---" * (len(HEADERS) + 1) + "|",
    ]
    order = [*BASELINES, *sorted(k for k in metrics if k not in BASELINES)]
    for name in order:
        if name not in metrics or metrics[name].get("n", 0) == 0:
            continue
        cells = [_fmt(metrics[name].get(m, float("nan")), m) for m in METRICS]
        label = f"**{name}**" if name == champion else name
        if name == champion:
            cells = [f"**{c}**" for c in cells]
        rows.append(f"| {label} | " + " | ".join(cells) + " |")
    return "\n".join(rows)


def write_reports(comp: ComparisonResult) -> Path:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    path = REPORTS_DIR / "model_comparison.md"
    path.write_text(comparison_markdown(comp))
    _plot_pred_vs_actual(comp)
    _plot_error_by_horizon(comp)
    _plot_residuals_by_hour(comp)
    _plot_importance(comp)
    plt.close("all")
    return path


def _main_h(comp: ComparisonResult) -> int:
    return 24 if 24 in comp.results else sorted(comp.results)[len(comp.results) // 2]


def _plot_pred_vs_actual(comp: ComparisonResult) -> None:
    h = _main_h(comp)
    df = comp.results[h].holdout_pred
    assert df is not None
    df = df.sort_values("target_ts")
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 5), gridspec_kw={"width_ratios": [3, 1]})
    t = pd.to_datetime(df["target_ts"])
    ax1.fill_between(t, df["p10"], df["p90"], alpha=0.25, label="P10–P90")
    ax1.plot(t, df["actual"], lw=1, color="black", label="observed")
    ax1.plot(t, df["champion"], lw=1, label=f"{comp.results[h].champion}")
    ax1.plot(t, df["raw_cams"], lw=0.8, alpha=0.7, label="raw CAMS")
    ax1.set_title(f"{comp.city}: holdout, {h} h ahead")
    ax1.set_ylabel("PM2.5 µg/m³")
    ax1.legend()
    lim = float(np.nanmax(df[["actual", "champion"]].to_numpy()))
    ax2.scatter(df["actual"], df["champion"], s=3, alpha=0.4)
    ax2.plot([0, lim], [0, lim], color="grey", lw=1)
    ax2.set_xlabel("observed")
    ax2.set_ylabel("predicted")
    fig.tight_layout()
    fig.savefig(FIG_DIR / f"pred_vs_actual_{comp.city}_h{h}.png", dpi=120)


def _plot_error_by_horizon(comp: ComparisonResult) -> None:
    hs = sorted(comp.results)
    fig, ax = plt.subplots(figsize=(8, 5))
    for name in ("champion", *BASELINES):
        vals = [
            comp.results[h].holdout[comp.results[h].champion if name == "champion" else name]["mae"]
            for h in hs
        ]
        ax.plot(hs, vals, marker="o", label=name)
    ax.set_xlabel("horizon (h)")
    ax.set_ylabel("holdout MAE µg/m³")
    ax.set_title(f"{comp.city}: error by horizon")
    ax.legend()
    fig.tight_layout()
    fig.savefig(FIG_DIR / f"error_by_horizon_{comp.city}.png", dpi=120)


def _plot_residuals_by_hour(comp: ComparisonResult) -> None:
    h = _main_h(comp)
    df = comp.results[h].holdout_pred
    assert df is not None
    hour = pd.to_datetime(df["target_ts"]).dt.tz_convert("Asia/Karachi").dt.hour
    resid = df["champion"] - df["actual"]
    fig, ax = plt.subplots(figsize=(9, 4.5))
    data = [resid[hour == k].dropna().to_numpy() for k in range(24)]
    ax.boxplot(data, showfliers=False)
    ax.set_xticks(range(1, 25), [str(k) for k in range(24)])
    ax.axhline(0, color="grey", lw=1)
    ax.set_xlabel("hour of day (PKT)")
    ax.set_ylabel("predicted − observed µg/m³")
    ax.set_title(f"{comp.city}: residuals by hour, {h} h ahead (holdout)")
    fig.tight_layout()
    fig.savefig(FIG_DIR / f"residuals_by_hour_{comp.city}_h{h}.png", dpi=120)


def _plot_importance(comp: ComparisonResult) -> None:
    h = _main_h(comp)
    fitted = comp.fitted[h]
    ho = fitted["holdout"]
    X, y = ho.X, ho.y
    if len(X) > 2000:
        X, y = X.iloc[-2000:], y.iloc[-2000:]
    imp = permutation_importance(
        fitted["champion"], X, y, n_repeats=5, random_state=SEED, scoring="neg_mean_absolute_error"
    )
    order = np.argsort(imp.importances_mean)[-20:]
    fig, ax = plt.subplots(figsize=(8, 7))
    ax.barh(np.array(X.columns)[order], imp.importances_mean[order])
    ax.set_xlabel("MAE increase when shuffled (µg/m³)")
    ax.set_title(f"{comp.city}: permutation importance, {h} h ahead")
    fig.tight_layout()
    fig.savefig(FIG_DIR / f"feature_importance_{comp.city}_h{h}.png", dpi=120)


def write_model_card(comp: ComparisonResult, frame: pd.DataFrame) -> Path:
    """MODEL_CARD.md: intended use, data, metrics, limitations."""
    labelled = frame[frame["pm25"].notna()]
    sensors = frame.attrs.get("sensor_report", {})
    rows = []
    for h, r in sorted(comp.results.items()):
        m = r.holdout[r.champion]
        rows.append(
            f"| {h} | {r.champion} | {m['mae']:.1f} | {m['rmse']:.1f} | {m['r2']:.2f} "
            f"| {m['aqi_cat_acc']:.2f} | {_fmt(m['unhealthy_recall'], 'unhealthy_recall')} "
            f"| {r.holdout['persistence']['mae']:.1f} | {r.holdout['raw_cams']['mae']:.1f} "
            f"| {100 * r.interval_coverage:.0f}% |"
        )
    text = f"""# Model card: Saans PM2.5 forecaster ({comp.city})

## Intended use
Hour-by-hour forecasts of ground-level PM2.5 (µg/m³) for the next 1–48 hours in
{comp.city.title()}, converted to US EPA AQI categories (2024 breakpoints), with a P10–P90
range. Meant for general public guidance (plan outdoor activity, masks, school runs).
**Not medical advice.** People with symptoms should see a doctor.

## Data
- Target: mean hourly PM2.5 across valid OpenAQ sensors within 25 km (US Embassy
  reference monitor, Clarity, AirGradient and Hawanama low-cost sensors), after dropping
  broken sensors and per-hour outliers. Sensors kept: {len(sensors.get("kept", []))},
  dropped: {len(sensors.get("dropped", {}))}.
- Labelled hours: {len(labelled)} from {labelled.index.min()} to {labelled.index.max()} (UTC).
- Inputs: CAMS global PM2.5/PM10 (Open-Meteo), weather (Open-Meteo archive/forecast),
  calendar features, fire counts when FIRMS data exists.
- Holdout: target hours after {comp.holdout_start} (UTC), untouched during selection.

## Holdout metrics (champion per horizon)

| h | model | MAE | RMSE | R² | AQI acc | Unh. recall | persist. MAE | CAMS MAE | P10–P90 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
{chr(10).join(rows)}

## Limitations
- **Historical inputs are not true forecasts.** Phase 1 stores the latest CAMS and
  weather values per hour; for past hours these are analyses / reanalysis, not the
  forecast that was available at issue time. Training therefore sees slightly better
  inputs than production will, so live errors at long horizons may be higher than shown.
- **Sensor coverage changes over time.** The US Embassy monitor stops in March 2025;
  most low-cost sensors start mid/late 2025. Low-cost sensors read differently from
  reference monitors (humidity bias) and the sensor mix shifts the target's level.
- **Smog-season extremes.** Very high episodes (> 300 µg/m³) are rare in training data;
  the models tend to under-predict peaks, and P90 may be too low on the worst days.
- AQI is defined by EPA on 24-hour averages; hourly AQI here is an approximation.
- Islamic holidays (moving dates) are not in the holiday feature.
"""
    path = REPORTS_DIR / "MODEL_CARD.md"
    path.write_text(text)
    return path
