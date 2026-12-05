"""Train the model: how many spaces will be free in 1 hour?

AI use: written with Claude (Anthropic), following the group's document
"Parkitunity: The Machine Learning Pattern" (FCS Assignments 10 and 11); later
changes are marked "AI citation" below.

Usage:
    python -m src.ml.train                          # real data (config.DB_PATH)
    python -m src.ml.train --db data/synthetic.db   # development with synthetic data
    python -m src.ml.train --holiday                # optional extra feature: public holidays
    python -m src.ml.train --long-horizons          # only the 1-hour model (faster)
    python -m src.ml.train --city basel             # the model of Basel (models/model_basel.pkl)

Steps (the Assignment 11 pattern):
1. Build the table: one row per garage per 15 minutes, target ``free_in_1h``.
2. Split by TIME, never randomly: oldest = train, next = validation, newest = test.
   (Rows 15 minutes apart are nearly identical - shuffling would leak the answer.)
3. Train k-NN with several values of k and compare them on the validation set with the MAE.
4. Report only the best k, once, on the test set - next to the baseline
   "in 1 hour it will be the same as now".
5. Repeat steps 2 to 4 for later arrivals (``LONG_HORIZONS_MIN``, e.g. 2, 3, 4
   and 6 hours ahead): one extra model per horizon, chosen the same way.
6. Save the models with joblib, so the app does not have to train.

Every city with history has its own model (``--city``, default Zurich). All
cities share one database; training takes only the garages of the chosen city.
"""

import argparse
import html
import logging
from datetime import datetime, timezone
from pathlib import Path

import joblib
import pandas as pd
from sklearn.inspection import permutation_importance
from sklearn.metrics import mean_absolute_error
from sklearn.neighbors import KNeighborsRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import RobustScaler

from src.config import (
    BASEL_MODEL_PATH,
    DB_PATH,
    DOCS_DIR,
    FORECAST_HORIZON_MIN,
    LONG_HORIZONS_MIN,
    ML_CITY_ID_PREFIXES,
    MODEL_PATH,
    SYNTHETIC_DB_PATH,
    TEST_DAYS,
    VALIDATION_DAYS,
)
from src.data import database
from src.ml.features import FEATURE_LABELS, FEATURES, HOLIDAY_FEATURES, TARGET, add_features, build_table, target_column

logger = logging.getLogger(__name__)

# With fewer rows the MAE would say little, so training stops with a hint (see _DATA_HINT).
MIN_TRAIN_ROWS = 1_000
MIN_EVAL_ROWS = 200  # for validation and test
SAMPLE_ROWS = 20_000  # rows used for the train MAE and the feature importance (to save time)
BASELINE = "Baseline: same as now"
K_VALUES = [3, 5, 10, 20, 50]  # the numbers of neighbours (k) we try

# Per city: the model file, the folder of the report, the name and where the history comes from.
# AI citation: the cities were added with Claude Code (Anthropic) on 2026-12-03.
CITY_MODEL_PATHS = {"zurich": MODEL_PATH, "basel": BASEL_MODEL_PATH}
CITY_DOCS_DIRS = {"zurich": DOCS_DIR / "zurich", "basel": DOCS_DIR / "basel"}
CITY_NAMES = {"zurich": "Zurich", "basel": "Basel"}
CITY_SOURCES = {
    "zurich": "ParkenDD history, one row per garage per 15 minutes",
    "basel": "Open Data Basel-Stadt (dataset 100014), one row per garage per hour",
}


def make_models() -> dict:
    """The models we compare: k-NN with different numbers of neighbours (k).

    AI citation: changed to k-NN only with Claude Code (Anthropic) on 2026-12-05.

    k-NN predicts the average of the k most similar rows of the training data.
    k is the hyperparameter: a small k follows single rows closely (risk of
    overfitting), a large k averages over many rows (smoother, but less exact).

    k-NN measures distances between rows, so all features need the same scale
    (otherwise "capacity", in the hundreds, would count more than "hour").
    ``make_pipeline`` puts the scaler and the model together: the scaler is
    fitted on the same data as the model, so on the training data only.

    Returns:
        Name (e.g. "k-NN (k=10)") -> an untrained scikit-learn pipeline, one per value in ``K_VALUES``.
    """
    models = {}
    for k in K_VALUES:
        # RobustScaler scales with the median and the quartiles, so a few extreme values do not
        # squeeze all other rows together. n_jobs=-1: use all CPU cores.
        models[f"k-NN (k={k})"] = make_pipeline(RobustScaler(), KNeighborsRegressor(n_neighbors=k, n_jobs=-1))
    return models


def feature_columns(use_holiday: bool = False) -> list[str]:
    """Names of the columns the model may look at.

    Args:
        use_holiday: Also use ``is_holiday`` (command line option ``--holiday``).

    Returns:
        The feature names, e.g. ``["free", "hour", "weekday", "garage_id", "capacity"]``.
    """
    columns = list(FEATURES)
    if use_holiday:
        columns = columns + HOLIDAY_FEATURES
    return columns


def load_dataset(db_path: Path, long_horizons: list[int] | None = None, city: str | None = None) -> pd.DataFrame:
    """Load the history and return the finished table (rows without free or target are dropped).

    Args:
        db_path: The SQLite database.
        long_horizons: Adds one target column per extra horizon (see
            ``features.target_column``); those may be NaN near the end of the data.
        city: Keeps only the garages of this city (e.g. "basel"); ``None`` keeps
            every garage in the database.

    Returns:
        The table of ``build_table`` with the features of ``add_features``.

    Raises:
        SystemExit: If the database has no data for the city.
    """
    history = database.load_history(db_path=db_path)
    if city is not None:
        prefix = ML_CITY_ID_PREFIXES[city]  # e.g. "basel" -> ids like "baselparkhauscity"
        history = history[history["garage_id"].str.startswith(prefix)]
    if history.empty:
        raise SystemExit(f"No occupancy data in {db_path}. {_DATA_HINT}")
    table = build_table(history, long_horizons).dropna(subset=["free", TARGET])
    garages = sorted(table["garage"].unique())
    if city is None:
        city = "zurich"  # the public holidays of Zurich
    return add_features(table, garages, city).reset_index(drop=True)


def time_split(data: pd.DataFrame, validation_days: int = VALIDATION_DAYS, test_days: int = TEST_DAYS,
               horizon_min: int = FORECAST_HORIZON_MIN):
    """Split by time into train (oldest), validation and test (newest).

    The newest ``test_days`` are the test period and the ``validation_days``
    before them the validation period. A row also needs its answer
    (``horizon_min`` later, default 1 hour) inside its own period, so the last
    ``horizon_min`` before each border is left out. Otherwise the answer of the
    last training rows would already lie in the validation period.

    Args:
        data: Output of ``load_dataset``.
        validation_days: Length of the validation period.
        test_days: Length of the test period.
        horizon_min: Minutes between a row and its answer.

    Returns:
        ``(train, validation, test)``, three DataFrames.

    Raises:
        SystemExit: If one of the parts has too few rows (``MIN_TRAIN_ROWS`` / ``MIN_EVAL_ROWS``).
    """
    answer_time = data["time"] + pd.Timedelta(minutes=horizon_min)
    test_start = data["time"].max() - pd.Timedelta(days=test_days)
    validation_start = test_start - pd.Timedelta(days=validation_days)
    train = data[answer_time < validation_start]
    validation = data[(data["time"] >= validation_start) & (answer_time < test_start)]
    test = data[data["time"] >= test_start]
    if len(train) < MIN_TRAIN_ROWS or len(validation) < MIN_EVAL_ROWS or len(test) < MIN_EVAL_ROWS:
        raise SystemExit(
            f"Not enough data to train (train={len(train)}, validation={len(validation)}, test={len(test)} rows). "
            f"{_DATA_HINT}"
        )
    return train, validation, test


def learn_fill_values(train: pd.DataFrame, columns: list[str]):
    """What to use for missing values, learned from the TRAINING data only.

    Args:
        train: The training part of ``time_split``.
        columns: The feature columns.

    Returns:
        ``(capacities, medians)``: capacity per garage, and median per column.
        A garage without a known capacity gets the largest number of free
        spaces we have seen there.
    """
    last_capacity = train.groupby("garage")["capacity"].last()  # per garage: its last known capacity
    most_free = train.groupby("garage")["free"].max()  # per garage: the most free spaces ever seen
    capacities = last_capacity.fillna(most_free).to_dict()
    medians = train[columns].median().to_dict()
    return capacities, medians


def prepare(data: pd.DataFrame, columns: list[str], capacities: dict, medians: dict) -> pd.DataFrame:
    """The feature columns (X) without missing values.

    Args:
        data: One part of ``time_split``.
        columns: The feature columns.
        capacities: Capacity per garage (from ``learn_fill_values``).
        medians: Median per column (from ``learn_fill_values``).

    Returns:
        The feature columns as floats, gaps filled.
    """
    x = data[columns].copy()
    x["capacity"] = x["capacity"].fillna(data["garage"].map(capacities))
    return x.fillna(medians).astype(float)


def compare_models(models: dict, x_train: pd.DataFrame, y_train: pd.Series,
                   x_val: pd.DataFrame, y_val: pd.Series) -> pd.DataFrame:
    """Train every model and compare them on the validation set.

    Args:
        models: Output of ``make_models`` (the models are fitted here).
        x_train: Features of the training rows.
        y_train: Target of the training rows.
        x_val: Features of the validation rows.
        y_val: Target of the validation rows.

    Returns:
        Table with the MAE on train and validation, best model first. A train
        MAE far below the validation MAE is the sign of overfitting.
    """
    # The train MAE is measured on a sample only, to save time. random_state fixes the
    # sample, so every run gives the same numbers.
    sample = x_train.sample(min(SAMPLE_ROWS, len(x_train)), random_state=42)
    rows = {}
    for name, model in models.items():
        logger.info("Training %s ...", name)
        model.fit(x_train, y_train)
        rows[name] = {
            "Train MAE": mean_absolute_error(y_train.loc[sample.index], model.predict(sample)),
            "Validation MAE": mean_absolute_error(y_val, model.predict(x_val)),
        }
    table = pd.DataFrame(rows).T  # .T: one row per model instead of one column per model
    return table.sort_values("Validation MAE")


def train_long_horizons(data: pd.DataFrame, columns: list[str], horizons: list[int], capacities: dict,
                        medians: dict, validation_days: int = VALIDATION_DAYS, test_days: int = TEST_DAYS):
    """Steps 2 to 4 again for every later arrival: one model per horizon.

    AI citation: written with Claude Code (Anthropic) on 2026-11-28.

    Each horizon gets its own time split (the gap at the borders is as long as
    the horizon) and its own model comparison on the validation set. Only the
    best model of each horizon is tested, once. The fill values for missing
    data are the ones of the 1-hour model (``learn_fill_values``), so the app
    can build one input row for all models.

    Args:
        data: Output of ``load_dataset`` (with one target column per horizon).
        columns: The feature columns.
        horizons: Minutes ahead, e.g. ``[120, 180, 240, 360]``.
        capacities: Capacity per garage (from the 1-hour model).
        medians: Median per column (from the 1-hour model).
        validation_days: Length of the validation period.
        test_days: Length of the test period.

    Returns:
        ``(models_by_horizon, results)``: the best model per horizon
        ({minutes: model}), and one result row per horizon for the report.
    """
    models_by_horizon = {}
    results = []
    for horizon in horizons:
        target = target_column(horizon)
        rows = data.dropna(subset=[target])
        train, validation, test = time_split(rows, validation_days, test_days, horizon_min=horizon)
        x_train = prepare(train, columns, capacities, medians)
        x_val = prepare(validation, columns, capacities, medians)
        x_test = prepare(test, columns, capacities, medians)

        models = make_models()
        comparison = compare_models(models, x_train, train[target], x_val, validation[target])
        best_name = comparison.index[0]
        best = models[best_name]
        models_by_horizon[horizon] = best
        result = {
            "horizon_min": horizon,
            "model_name": best_name,
            "validation_mae": float(comparison["Validation MAE"].iloc[0]),
            "test_mae": float(mean_absolute_error(test[target], best.predict(x_test))),
            "baseline_test_mae": float(mean_absolute_error(test[target], test["free"])),
        }
        results.append(result)
        print(f"{horizon} min ahead: {best_name}, test MAE {result['test_mae']:.2f} "
              f"(baseline {result['baseline_test_mae']:.2f})")
    return models_by_horizon, results


def feature_importance(model, x: pd.DataFrame, y: pd.Series) -> pd.Series:
    """How much the MAE grows when the values of one feature are shuffled (permutation importance).

    Args:
        model: The fitted model.
        x: Features (the validation set); a sample of ``SAMPLE_ROWS`` rows is used.
        y: The matching target values.

    Returns:
        Extra MAE per feature, biggest first (negative values count as 0).
    """
    sample = x.sample(min(SAMPLE_ROWS, len(x)), random_state=42)
    result = permutation_importance(
        model, sample, y.loc[sample.index], scoring="neg_mean_absolute_error", n_repeats=5, random_state=42
    )
    importance = pd.Series(result.importances_mean, index=x.columns)
    importance = importance.clip(lower=0)  # negative values (= noise) count as 0
    return importance.sort_values(ascending=False)


def _format_spots(value: float) -> str:
    """E.g. "+12", "+5.7" or "+0.34" (fewer decimals for bigger numbers)."""
    if value >= 10:
        return f"+{value:.0f}"
    if value >= 1:
        return f"+{value:.1f}"
    return f"+{value:.2f}"


def save_importance_svg(importance: pd.Series, title: str, subtitle: str, path: Path) -> None:
    """Save the feature importance as a horizontal bar chart (SVG file).

    SVG is plain text, so we can write the chart ourselves without a plotting
    library: one ``<rect>`` per bar plus ``<text>`` labels.

    Args:
        importance: Output of ``feature_importance``.
        title: Title of the chart.
        subtitle: Smaller line below the title.
        path: The SVG file to write.
    """
    label_width = 200
    bar_area = 420
    bar_height = 16
    row_height = 26
    top = 70
    width = label_width + bar_area + 70
    height = top + row_height * len(importance) + 40
    biggest = max(importance.max(), 1e-9)  # avoid dividing by zero

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'font-family="sans-serif" font-size="12">',
        f'<rect width="{width}" height="{height}" fill="#fcfcfb"/>',
        f'<text x="10" y="26" font-size="16" font-weight="bold" fill="#0b0b0b">{html.escape(title)}</text>',
        f'<text x="10" y="46" fill="#52514e">{html.escape(subtitle)}</text>',
    ]
    row = 0
    for feature, value in importance.items():
        y = top + row * row_height
        bar = value / biggest * bar_area
        label = html.escape(FEATURE_LABELS.get(feature, feature))
        parts.append(f'<text x="{label_width - 8}" y="{y + 12}" text-anchor="end" fill="#52514e">{label}</text>')
        parts.append(f'<rect x="{label_width}" y="{y}" width="{bar:.1f}" height="{bar_height}" rx="3" fill="#2a78d6"/>')
        parts.append(f'<text x="{label_width + bar + 6:.1f}" y="{y + 12}" fill="#52514e">{_format_spots(value)}</text>')
        row += 1
    parts.append(f'<text x="{label_width}" y="{height - 12}" fill="#898781">'
                 "Extra error (MAE, free spots) when the feature is shuffled</text>")
    parts.append("</svg>")

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(parts), encoding="utf-8")


def _long_horizon_lines(info: dict) -> list[str]:
    """Report section for the extra models (empty if there are none)."""
    rows = info.get("long_horizons")
    if not rows:
        return []
    lines = [
        "## Later arrivals: one extra model per horizon",
        "",
        "Chosen on the validation set like the 1-hour model, tested once. Between two horizons "
        "the app blends the two models (e.g. at 90 min the 1-hour and the 2-hour model count half each).",
        "",
        f"| Minutes ahead | Best model | Validation MAE | Test MAE | {BASELINE} (test) |",
        "|---:|---|---:|---:|---:|",
    ]
    for r in rows:
        lines.append(f"| {r['horizon_min']} | {r['model_name']} | {r['validation_mae']:.2f} | {r['test_mae']:.2f} "
                     f"| {r['baseline_test_mae']:.2f} |")
    lines.append("")
    return lines


def write_report(results: pd.DataFrame, importance: pd.Series, info: dict, path: Path) -> None:
    """Write the results as a Markdown report (docs/<city>/model_report.md).

    Args:
        results: Output of ``compare_models`` (1-hour models).
        importance: Output of ``feature_importance``.
        info: The ``info`` dict that is also saved in the model bundle.
        path: The Markdown file to write.
    """
    lines = [f"# Occupancy model {CITY_NAMES[info['city']]} - evaluation", ""]
    if info["data_source"] == "synthetic":
        lines.append("> ⚠️ **Trained on SYNTHETIC data** - for development only, not real results.")
        lines.append("")

    lines.append(f"- Target: free spaces **{info['horizon_min']} min** ahead, per garage (regression)")
    lines.append(f"- Data: {info['data_source']}, {info['n_garages']} garages, {CITY_SOURCES[info['city']]}")
    lines.append(f"- Features: {', '.join(info['features'])}")
    lines.append("- Split by time (no shuffling):")
    for name, (first, last, rows) in info["periods"].items():
        lines.append(f"  - {name}: {first} to {last}, {rows:,} rows")
    lines.append(f"- Trained: {info['trained_at']}")
    lines.append("")

    lines.append("## Comparison on the validation set (MAE in spaces, lower is better)")
    lines.append("")
    lines.append("| Model | Train MAE | Validation MAE |")
    lines.append("|---|---:|---:|")
    for name, r in results.iterrows():
        lines.append(f"| {name} | {r['Train MAE']:.2f} | {r['Validation MAE']:.2f} |")
    lines.append(f"| {BASELINE} | {info['baseline_train_mae']:.2f} | {info['baseline_val_mae']:.2f} |")
    lines.append("")

    lines.append("## Final result on the test set (used once, best model only)")
    lines.append("")
    lines.append("| | Test MAE |")
    lines.append("|---|---:|")
    lines.append(f"| **{info['model_name']}** | **{info['test_mae']:.2f}** |")
    lines.append(f"| {BASELINE} | {info['baseline_test_mae']:.2f} |")
    lines.append("")
    lines.append(f"The model is off by {info['test_mae']:.1f} spaces on average, "
                 f"the baseline by {info['baseline_test_mae']:.1f}.")
    lines.append("")

    lines = lines + _long_horizon_lines(info)

    lines.append("## Feature importance")
    lines.append("")
    lines.append("How much larger the MAE gets on the validation set when a feature is shuffled.")
    lines.append("")
    lines.append("![Feature importance](feature_importance.svg)")
    lines.append("")
    lines.append("| Feature | Extra MAE when shuffled |")
    lines.append("|---|---:|")
    for column, value in importance.items():
        lines.append(f"| {FEATURE_LABELS[column]} | {_format_spots(value)} |")
    lines.append("")

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    """Run the whole training (see the steps at the top of the file).

    Raises:
        SystemExit: If there is no data or too little data to train.
    """
    parser = argparse.ArgumentParser(description="Train the parking occupancy forecast.")
    parser.add_argument("--db", type=Path, default=DB_PATH, help=f"SQLite file (default {DB_PATH})")
    parser.add_argument("--city", choices=list(ML_CITY_ID_PREFIXES), default="zurich",
                        help="train the model of this city (default zurich)")
    parser.add_argument("--holiday", action="store_true", help="add public holidays as a feature")
    parser.add_argument("--model-path", type=Path, help="where to save the model (default: the file of the city)")
    parser.add_argument("--docs-dir", type=Path, help="folder of the report (default: the folder of the city)")
    parser.add_argument(
        "--long-horizons", type=int, nargs="*", default=LONG_HORIZONS_MIN,
        help=f"extra models for later arrivals, minutes ahead (default {LONG_HORIZONS_MIN}; no value = none)",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if args.model_path is None:
        args.model_path = CITY_MODEL_PATHS[args.city]
    if args.docs_dir is None:
        args.docs_dir = CITY_DOCS_DIRS[args.city]
    print(f"Training the model of {CITY_NAMES[args.city]} -> {args.model_path}\n")

    synthetic = database.is_synthetic(args.db)
    if synthetic:
        print("⚠️  Training on SYNTHETIC data - results are for development only!\n")

    # 1. Table and 2. split by time
    data = load_dataset(args.db, args.long_horizons, args.city)
    columns = feature_columns(args.holiday)
    train, validation, test = time_split(data)
    capacities, medians = learn_fill_values(train, columns)
    x_train = prepare(train, columns, capacities, medians)
    y_train = train[TARGET]
    x_val = prepare(validation, columns, capacities, medians)
    y_val = validation[TARGET]
    x_test = prepare(test, columns, capacities, medians)
    y_test = test[TARGET]

    # 3. Compare the models on the validation set
    models = make_models()
    results = compare_models(models, x_train, y_train, x_val, y_val)
    best_name = results.index[0]
    best = models[best_name]
    baseline_val_mae = mean_absolute_error(y_val, validation["free"])
    print(f"\nMAE in spaces, {FORECAST_HORIZON_MIN} min ahead:\n")
    print(results.to_string(float_format="{:.2f}".format))
    print(f"{BASELINE}: validation MAE {baseline_val_mae:.2f}")
    if results["Validation MAE"].iloc[0] >= baseline_val_mae:
        print("⚠️  No model beats the baseline!")

    # 4. Only the best model is tested, and only once
    test_mae = mean_absolute_error(y_test, best.predict(x_test))
    baseline_test_mae = mean_absolute_error(y_test, test["free"])
    print(f"\nBest model: {best_name}")
    print(f"Test MAE:          {test_mae:.2f} spaces")
    print(f"Test MAE baseline: {baseline_test_mae:.2f} spaces")

    periods = {}
    for name, part in [("Train", train), ("Validation", validation), ("Test", test)]:
        periods[name] = (f"{part['time'].min():%Y-%m-%d}", f"{part['time'].max():%Y-%m-%d}", len(part))
    if synthetic:
        data_source = "synthetic"
    else:
        data_source = "real"
    info = {
        "model_name": best_name,
        "city": args.city,  # predict.py uses it for the public holidays of the city
        "data_source": data_source,
        "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "horizon_min": FORECAST_HORIZON_MIN,
        "features": columns,
        "n_garages": data["garage"].nunique(),
        "periods": periods,
        "test_mae": float(test_mae),
        "baseline_test_mae": float(baseline_test_mae),
        "baseline_val_mae": float(baseline_val_mae),
        "baseline_train_mae": float(mean_absolute_error(y_train, train["free"])),
    }

    # 5. The same for later arrivals: one extra model per horizon
    long_models = {}
    if args.long_horizons:
        horizon_names = []
        for horizon in args.long_horizons:
            horizon_names.append(f"{horizon} min")
        print(f"\nExtra models for later arrivals ({', '.join(horizon_names)}):")
        long_models, info["long_horizons"] = train_long_horizons(data, columns, args.long_horizons, capacities, medians)

    # 6. Save the tested models, so the test MAE describes exactly the models in the app
    bundle = {
        "model": best,
        "features": columns,
        "garages": sorted(data["garage"].unique()),  # position = garage_id
        "capacities": capacities,
        "medians": medians,
        "info": info,
        "long_models": long_models,  # {minutes ahead: model}, used by predict_free for later arrivals
    }
    args.model_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, args.model_path, compress=3)
    print(f"Saved model to {args.model_path}")

    importance = feature_importance(best, x_val, y_val)
    if synthetic:
        data_note = "SYNTHETIC DATA – development only"
    else:
        data_note = "real data"
    subtitle = (f"{CITY_NAMES[args.city]}: {best_name}, forecast {FORECAST_HORIZON_MIN} min ahead, "
                f"validation set · {data_note}")
    save_importance_svg(importance, "What the model looks at", subtitle, args.docs_dir / "feature_importance.svg")
    write_report(results, importance, info, args.docs_dir / "model_report.md")
    print(f"Saved report to {args.docs_dir}/")


_DATA_HINT = (
    f"The model needs more than {VALIDATION_DAYS + TEST_DAYS} days of data (validation + test period). "
    "Download the history first: python -m src.data.download_history (Zurich) or "
    "python -m src.data.download_basel (Basel) - or, for quick development, "
    "use synthetic data: python notebooks/generate_synthetic_data.py && "
    f"python -m src.ml.train --db {SYNTHETIC_DB_PATH.relative_to(SYNTHETIC_DB_PATH.parents[1])}"
)


if __name__ == "__main__":
    main()
