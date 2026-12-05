import sys
from pathlib import Path

import joblib
import pandas as pd
import pytest
from sklearn.neighbors import KNeighborsRegressor

from notebooks import generate_synthetic_data as gen
from src.data import database
from src.ml import train
from src.ml.features import FEATURES, TARGET

END = pd.Timestamp("2026-11-20 12:00", tz="UTC")
GARAGES = ["zuerichparkhausjelmoli", "zuerichparkhaushardauii", "zuerichparkhausopéra"]


def tiny_models() -> dict:
    """Two small k-NN models, so the tests run fast."""
    return {
        "k-NN (k=3)": KNeighborsRegressor(n_neighbors=3),
        "k-NN (k=10)": KNeighborsRegressor(n_neighbors=10),
    }


@pytest.fixture(scope="module")
def synthetic_db(tmp_path_factory: pytest.TempPathFactory) -> Path:
    db = tmp_path_factory.mktemp("data") / "synthetic.db"
    df = gen.generate(weeks=6, seed=1, end=END)
    gen.write_db(df[df["garage_id"].isin(GARAGES)], db, seed=1)
    return db


@pytest.fixture(scope="module")
def dataset(synthetic_db: Path) -> pd.DataFrame:
    return train.load_dataset(synthetic_db)


def test_split_by_time(dataset: pd.DataFrame) -> None:
    train_rows, validation, test = train.time_split(dataset)
    hour = pd.Timedelta(hours=1)
    # Even the answers (1 hour later) of one period lie before the next period.
    assert train_rows["time"].max() + hour < validation["time"].min() + pd.Timedelta(minutes=15)
    assert validation["time"].max() + hour < test["time"].min() + pd.Timedelta(minutes=15)
    assert (test["time"].max() - test["time"].min()).days == 14


def test_only_knn_models_with_different_k() -> None:
    models = train.make_models()
    assert list(models) == [f"k-NN (k={k})" for k in train.K_VALUES]
    for model in models.values():
        assert isinstance(model[-1], KNeighborsRegressor)  # model[-1]: the last step of the pipeline
    neighbours = [model[-1].n_neighbors for model in models.values()]
    assert neighbours == train.K_VALUES


def test_feature_columns() -> None:
    assert train.feature_columns() == FEATURES == ["free", "hour", "weekday", "garage_id", "capacity"]
    assert train.feature_columns(use_holiday=True)[5:] == ["is_holiday"]


def test_missing_capacity_is_learned_from_training_data_only(dataset: pd.DataFrame) -> None:
    data = dataset.copy()
    data.loc[data["garage"] == GARAGES[0], "capacity"] = None
    train_rows, validation, _ = train.time_split(data)
    capacities, medians = train.learn_fill_values(train_rows, FEATURES)
    assert capacities[GARAGES[0]] == train_rows.loc[train_rows["garage"] == GARAGES[0], "free"].max()
    assert not train.prepare(validation, FEATURES, capacities, medians).isna().any().any()


def test_compare_models_sorts_by_validation_mae(dataset: pd.DataFrame) -> None:
    train_rows, validation, _ = train.time_split(dataset)
    results = train.compare_models(tiny_models(), train_rows[FEATURES], train_rows[TARGET],
                                   validation[FEATURES], validation[TARGET])
    assert set(results.index) == set(tiny_models())
    assert list(results["Validation MAE"]) == sorted(results["Validation MAE"])


def test_main_saves_model_plot_and_report(
    synthetic_db: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    model_path, docs = tmp_path / "model.pkl", tmp_path / "docs"
    monkeypatch.setattr(train, "make_models", tiny_models)
    monkeypatch.setattr(
        sys, "argv", ["train", "--db", str(synthetic_db), "--model-path", str(model_path), "--docs-dir", str(docs)]
    )
    train.main()

    out = capsys.readouterr().out
    assert "SYNTHETIC" in out and "Test MAE baseline" in out
    bundle = joblib.load(model_path)
    assert bundle["info"]["data_source"] == "synthetic"
    assert bundle["info"]["horizon_min"] == 60
    assert bundle["info"]["city"] == "zurich"  # the default city
    assert bundle["features"] == FEATURES and bundle["garages"] == sorted(GARAGES)
    assert bundle["info"]["test_mae"] > 0 and bundle["info"]["baseline_test_mae"] > 0
    svg = (docs / "feature_importance.svg").read_text()
    assert svg.startswith("<svg") and svg.count("<rect") == 1 + len(FEATURES)
    report = (docs / "model_report.md").read_text()
    assert "SYNTHETIC" in report and train.BASELINE in report
    assert report.startswith("# Occupancy model Zurich")


def test_load_dataset_keeps_only_the_garages_of_the_city(tmp_path: Path) -> None:
    """All cities share one database: training takes the garages of one city only."""
    db = tmp_path / "two_cities.db"
    df = gen.generate(weeks=1, seed=1, end=END)
    zurich = df[df["garage_id"] == GARAGES[0]]
    basel = zurich.assign(garage_id="baselparkhauscity")
    gen.write_db(pd.concat([zurich, basel]), db, seed=1)
    assert set(train.load_dataset(db, city="basel")["garage"]) == {"baselparkhauscity"}
    assert set(train.load_dataset(db, city="zurich")["garage"]) == {GARAGES[0]}
    assert set(train.load_dataset(db)["garage"]) == {GARAGES[0], "baselparkhauscity"}  # no city: every garage


def test_too_little_data_gives_a_helpful_error(tmp_path: Path) -> None:
    db = tmp_path / "small.db"
    gen.write_db(gen.generate(weeks=1, seed=1, end=END), db, seed=1)
    with pytest.raises(SystemExit, match="synthetic"):
        train.time_split(train.load_dataset(db))


def test_empty_database(tmp_path: Path) -> None:
    db = tmp_path / "empty.db"
    database.init_db(db)
    with pytest.raises(SystemExit, match="No occupancy data"):
        train.load_dataset(db)
