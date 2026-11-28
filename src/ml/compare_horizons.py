# AI citation: this file was written with Claude Code (Anthropic) on 2026-11-28,
# as an experiment next to train.py.
"""Experiment: which model is best for other forecast horizons than 1 hour?

The real model (train.py) only predicts 1 hour ahead. This script trains the
same models again for several horizons (e.g. 15 min, 3 h, 6 h) and compares
them on the validation set. It does NOT save a model or touch docs/, so it is
safe to run. The test set is not used: this is model selection only.

Usage:
    python -m src.ml.compare_horizons                         # real data (config.DB_PATH)
    python -m src.ml.compare_horizons --db data/synthetic.db  # synthetic data
    python -m src.ml.compare_horizons --horizons 15 60 180 360 --validation-days 7 --test-days 7
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

import pandas as pd
from sklearn.metrics import mean_absolute_error

from src.config import DB_PATH, FEATURE_FREQ_MIN, TEST_DAYS, VALIDATION_DAYS
from src.data import database
from src.ml.features import FEATURES, add_features, build_table
from src.ml.train import compare_models, learn_fill_values, make_models, prepare

DEFAULT_HORIZONS = [15, 60, 180, 360]  # minutes; must be multiples of FEATURE_FREQ_MIN


def load_base_table(db_path: Path) -> pd.DataFrame:
    """One row per garage per 15 minutes with all features, but no target yet."""
    history = database.load_history(db_path=db_path)
    if history.empty:
        raise SystemExit(f"No occupancy data in {db_path}.")
    table = build_table(history).drop(columns="free_in_1h")  # the target is added per horizon below
    return add_features(table, sorted(table["garage"].unique()))


def add_target(table: pd.DataFrame, horizon_min: int) -> pd.DataFrame:
    """Add ``target``: free spaces in the same garage ``horizon_min`` minutes later."""
    data = table.copy()
    steps = horizon_min // FEATURE_FREQ_MIN  # e.g. 3 hours = 12 rows of 15 minutes
    data["target"] = data.groupby("garage")["free"].shift(-steps)
    return data.dropna(subset=["free", "target"]).reset_index(drop=True)


def split_train_validation(
    data: pd.DataFrame, horizon_min: int, validation_days: int, test_days: int
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split by time like train.time_split, with a gap as long as the horizon.

    A row only belongs to a period if its answer (``horizon_min`` later) is in
    the same period, so no training row "knows" a validation value.
    """
    answer_time = data["time"] + pd.Timedelta(minutes=horizon_min)
    test_start = data["time"].max() - pd.Timedelta(days=test_days)
    validation_start = test_start - pd.Timedelta(days=validation_days)
    train = data[answer_time < validation_start]
    validation = data[(data["time"] >= validation_start) & (answer_time < test_start)]
    if train.empty or validation.empty:
        raise SystemExit("Not enough data for this split - try fewer --validation-days / --test-days.")
    return train, validation


def typical_week_mae(train: pd.DataFrame, validation: pd.DataFrame, horizon_min: int) -> float:
    """MAE of the baseline "typical week".

    For each garage, weekday and 15-minute slot, the mean of the training
    answers. This is roughly what the app uses for arrivals far ahead.
    """
    def keys(part: pd.DataFrame) -> list[pd.Series]:
        """Garage, weekday and slot of the time the answer refers to."""
        when = part["time"] + pd.Timedelta(minutes=horizon_min)
        return [part["garage"], when.dt.day_of_week, when.dt.hour * 60 // FEATURE_FREQ_MIN + when.dt.minute // FEATURE_FREQ_MIN]

    profile = train["target"].groupby(keys(train)).mean()
    lookup = pd.MultiIndex.from_arrays(keys(validation))
    typical = pd.Series(profile.reindex(lookup).to_numpy(), index=validation.index)
    # A slot never seen in training: fall back to the current value.
    return mean_absolute_error(validation["target"], typical.fillna(validation["free"]))


def compare_horizon(table: pd.DataFrame, horizon_min: int, validation_days: int, test_days: int) -> pd.DataFrame:
    """Train all models for one horizon; validation MAE of each model and both baselines."""
    data = add_target(table, horizon_min)
    train, validation = split_train_validation(data, horizon_min, validation_days, test_days)
    capacities, medians = learn_fill_values(train, FEATURES)  # learned on training data only
    x_train, y_train = prepare(train, FEATURES, capacities, medians), train["target"]
    x_val, y_val = prepare(validation, FEATURES, capacities, medians), validation["target"]

    results = compare_models(make_models(), x_train, y_train, x_val, y_val)
    results.loc["Baseline: same as now"] = [
        mean_absolute_error(y_train, train["free"]),
        mean_absolute_error(y_val, validation["free"]),
    ]
    results.loc["Baseline: typical week"] = [float("nan"), typical_week_mae(train, validation, horizon_min)]
    print(f"\n=== {horizon_min} min ahead (train {len(train):,} rows, validation {len(validation):,} rows) ===")
    results = results.sort_values("Validation MAE")
    print(results.to_string(float_format="{:.2f}".format))
    return results


def main() -> None:
    """Compare the models for every horizon and print a summary table."""
    parser = argparse.ArgumentParser(description="Compare models for several forecast horizons (validation only).")
    parser.add_argument("--db", type=Path, default=DB_PATH, help=f"SQLite file (default {DB_PATH})")
    parser.add_argument("--horizons", type=int, nargs="+", default=DEFAULT_HORIZONS, help="minutes ahead")
    parser.add_argument("--validation-days", type=int, default=VALIDATION_DAYS)
    parser.add_argument("--test-days", type=int, default=TEST_DAYS, help="newest days, left out (not used here)")
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING)

    bad = [h for h in args.horizons if h <= 0 or h % FEATURE_FREQ_MIN]
    if bad:
        raise SystemExit(f"Horizons must be positive multiples of {FEATURE_FREQ_MIN} minutes: {bad}")

    table = load_base_table(args.db)
    columns = {}
    for horizon in args.horizons:
        results = compare_horizon(table, horizon, args.validation_days, args.test_days)
        columns[f"{horizon} min"] = results["Validation MAE"]

    print("\n=== Validation MAE by horizon (spaces, lower is better) ===")
    summary = pd.DataFrame(columns)
    print(summary.sort_values(summary.columns[0]).to_string(float_format="{:.2f}".format))
    print("\nBest model per horizon:")
    for column in summary.columns:
        print(f"  {column}: {summary[column].idxmin()} ({summary[column].min():.2f})")


if __name__ == "__main__":
    main()
