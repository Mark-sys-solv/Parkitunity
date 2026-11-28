# AI citation: this file was written with Claude Code (Anthropic) on 2026-11-28,
# as an experiment next to compare_horizons.py.
"""Experiment: how accurate is the app's forecast for arrival times other than 1 hour?

``predict_free()`` combines the 1-hour model, the extra models for later
arrivals and the "typical week" (see the docstring of ``src/ml/predict.py``).
This script measures that on past data the models have not seen, once
WITH the extra models (the app now) and once WITHOUT them (the old rule):

1. Train the models like ``train.py`` does (best model on validation),
   but only in memory - nothing is saved, ``models/`` and ``docs/`` stay as they are.
2. Go back in time: pick moments in the validation period ("now"), give the
   rule only the data up to that moment, and let it forecast 15 min ... 6 h ahead.
3. Compare each forecast with what was really measured later (MAE in spaces).

To stay a fair check, the forecasts are computed with the app's own functions
from ``predict.py`` (single source of truth), not with a copy of the rule.
The results can be compared directly with ``compare_horizons.py`` (same
validation period when the same --validation-days / --test-days are used).

Usage:
    python -m src.ml.evaluate_forecast_rule --validation-days 7 --test-days 7
"""

from __future__ import annotations

import argparse
import logging
import math
from pathlib import Path

import pandas as pd

from src.config import DB_PATH, FORECAST_HORIZON_MIN, LONG_HORIZONS_MIN, TEST_DAYS, VALIDATION_DAYS
from src.data import database
from src.ml import predict
from src.ml.features import FEATURES, TARGET, add_features, build_table
from src.ml.train import compare_models, learn_fill_values, make_models, prepare, train_long_horizons

DEFAULT_HORIZONS = [15, 20, 60, 120, 180, 240, 360]  # minutes ahead
MATCH_TOLERANCE = pd.Timedelta(minutes=10)  # a measurement this close to the target time counts as "the truth"


def train_models(
    history: pd.DataFrame, validation_start: pd.Timestamp, test_start: pd.Timestamp,
    validation_days: int, test_days: int,
) -> dict:
    """Train the 1-hour model and the extra models on data before ``validation_start``.

    Returns:
        A model bundle in the same format as ``train.py`` saves it.
    """
    table = build_table(history, LONG_HORIZONS_MIN).dropna(subset=["free", TARGET])
    garages = sorted(table["garage"].unique())
    data = add_features(table, garages).reset_index(drop=True)
    answer_time = data["time"] + pd.Timedelta(minutes=FORECAST_HORIZON_MIN)
    train = data[answer_time < validation_start]
    validation = data[(data["time"] >= validation_start) & (answer_time < test_start)]

    capacities, medians = learn_fill_values(train, FEATURES)
    models = make_models()
    results = compare_models(
        models,
        prepare(train, FEATURES, capacities, medians), train[TARGET],
        prepare(validation, FEATURES, capacities, medians), validation[TARGET],
    )
    best = results.index[0]
    print(f"1-hour model: {best} (validation MAE {results['Validation MAE'].iloc[0]:.2f})")
    long_models, _ = train_long_horizons(data, list(FEATURES), LONG_HORIZONS_MIN, capacities, medians,
                                         validation_days, test_days)
    return {
        "model": models[best],
        "features": list(FEATURES),
        "garages": garages,
        "capacities": capacities,
        "medians": medians,
        "info": {"uses_weather": False, "model_name": best},
        "long_models": long_models,
    }


def evaluate_rule(
    history: pd.DataFrame,
    horizons: list[int],
    validation_start: pd.Timestamp,
    test_start: pd.Timestamp,
    every_hours: float,
) -> pd.DataFrame:
    """Forecast from many past moments with the app's rule and compare with reality.

    Returns:
        One row per horizon: MAE with and without the extra models, MAE of
        "same as now", number of forecasts.
    """
    errors = {h: {"new": [], "old": [], "same": []} for h in horizons}
    origins = pd.date_range(validation_start.ceil("h"), test_start, freq=pd.Timedelta(hours=every_hours))

    for garage_id, rows in history.groupby("garage_id"):
        rows = rows.astype({"free_spots": float, "capacity": float}).reset_index(drop=True)
        for now in origins:
            # Only what the app would have known at that moment: the last 4 weeks up to "now".
            known = rows[(rows["timestamp"] <= now)
                         & (rows["timestamp"] >= now - pd.Timedelta(weeks=predict.PROFILE_WEEKS))]
            if known.empty:
                continue
            forecast = predict._forecast_in_1h(known, garage_id, now)  # the models run once per "now"
            if forecast is None:  # no fresh measurement at that moment
                continue
            later = predict._forecasts_later(known, garage_id, now)
            capacity = known["capacity"].iloc[-1]
            upper = math.inf if not capacity or math.isnan(capacity) else capacity

            for h in horizons:
                target = now + pd.Timedelta(minutes=h)
                if target >= test_start:  # the answer must stay inside the validation period
                    continue
                # The truth: the measurement closest to the target time.
                nearest = (rows["timestamp"] - target).abs()
                if nearest.min() > MATCH_TOLERANCE:
                    continue
                actual = rows.loc[nearest.idxmin(), "free_spots"]
                # Same limits and rounding as predict_free(); "old" = without the extra models.
                for name, extra in (("new", later), ("old", {})):
                    value = round(min(max(predict._value_at(target, now, known, forecast, extra), 0.0), upper))
                    errors[h][name].append(abs(value - actual))
                errors[h]["same"].append(abs(forecast[0] - actual))

    return pd.DataFrame({
        f"{h} min": {
            "App with extra models": pd.Series(e["new"]).mean(),
            "Old rule (1-hour model only)": pd.Series(e["old"]).mean(),
            "Same as now": pd.Series(e["same"]).mean(),
            "Forecasts": len(e["new"]),
        }
        for h, e in errors.items()
    })


def main() -> None:
    """Train the 1-hour model in memory, then measure the app's rule for every horizon."""
    parser = argparse.ArgumentParser(description="Measure the app's forecast rule for several arrival times.")
    parser.add_argument("--db", type=Path, default=DB_PATH, help=f"SQLite file (default {DB_PATH})")
    parser.add_argument("--horizons", type=int, nargs="+", default=DEFAULT_HORIZONS, help="minutes ahead")
    parser.add_argument("--validation-days", type=int, default=VALIDATION_DAYS)
    parser.add_argument("--test-days", type=int, default=TEST_DAYS, help="newest days, left out (not used here)")
    parser.add_argument("--every", type=float, default=2, help="hours between two forecast moments (default 2)")
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING)

    history = database.load_history(db_path=args.db)
    if history.empty:
        raise SystemExit(f"No occupancy data in {args.db}.")
    test_start = history["timestamp"].max() - pd.Timedelta(days=args.test_days)
    validation_start = test_start - pd.Timedelta(days=args.validation_days)

    bundle = train_models(history, validation_start, test_start, args.validation_days, args.test_days)
    # Let predict.py use this in-memory model instead of models/model.pkl (nothing is written to disk).
    predict.load_model = lambda path=None: bundle

    print("Forecasting from past moments (takes a few minutes) ...")
    results = evaluate_rule(history, args.horizons, validation_start, test_start, args.every)
    print("\n=== Forecasts on the validation period (MAE in spaces, lower is better) ===")
    print(results.to_string(float_format="{:.2f}".format))


if __name__ == "__main__":
    main()
