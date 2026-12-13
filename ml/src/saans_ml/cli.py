"""`saans-ml` CLI: build-dataset, compare, predict, retrain."""

from __future__ import annotations

import logging
from typing import Annotated

import typer

from saans_core.db.session import get_engine
from saans_core.logs import configure_logging
from saans_core.settings import get_settings
from saans_ml import HORIZONS
from saans_ml.data import build_city_frame, write_dataset

app = typer.Typer(help="Saans ML pipeline.", no_args_is_help=True, add_completion=False)
logger = logging.getLogger(__name__)

CityArg = Annotated[str, typer.Option("--city", "-c", help="City slug.")]


@app.callback()
def _main() -> None:
    configure_logging(get_settings().log_level)


@app.command("build-dataset")
def build_dataset(city: CityArg = "lahore") -> None:
    """Build the hourly parquet + data card for a city."""
    frame = build_city_frame(get_engine(), city)
    parquet, card = write_dataset(frame, city)
    typer.echo(f"wrote {parquet} and {card}")


@app.command()
def compare(
    city: CityArg = "lahore",
    trials: Annotated[int, typer.Option(help="Optuna trials per tuned model.")] = 50,
    tune_timeout: Annotated[int, typer.Option(help="Seconds per model tuning.")] = 900,
    register_champion: Annotated[bool, typer.Option("--register/--no-register")] = True,
) -> None:
    """Compare all models, write reports, and register the champions."""
    from saans_ml.compare import run_comparison
    from saans_ml.report import write_model_card, write_reports
    from saans_ml.train import train_champions

    engine = get_engine()
    frame = build_city_frame(engine, city)
    write_dataset(frame, city)
    comp = run_comparison(
        frame, city, horizons=HORIZONS, n_trials=trials, tune_timeout_s=tune_timeout
    )
    path = write_reports(comp)
    write_model_card(comp, frame)
    typer.echo(f"wrote {path}")
    if register_champion:
        version = train_champions(engine, frame, comp)
        typer.echo(f"registered champion version {version}")


@app.command()
def predict(city: CityArg = "lahore") -> None:
    """Forecast the next 48 h and write them to the forecasts table."""
    from saans_ml.predict import run_predict

    n = run_predict(get_engine(), city)
    typer.echo(f"{city}: {n} forecast hours written")


@app.command()
def retrain(city: CityArg = "lahore") -> None:
    """Champion/challenger retrain on the last 14 days."""
    from saans_ml.retrain import retrain as do_retrain

    d = do_retrain(get_engine(), city)
    typer.echo(
        f"{city}: promote={d.promote} ({d.reason}); "
        f"MAE {d.champion_mae:.2f} -> {d.challenger_mae:.2f}"
    )


if __name__ == "__main__":  # pragma: no cover
    app()
