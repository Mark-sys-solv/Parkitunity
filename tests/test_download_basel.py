"""Tests for src/data/download_basel.py with a simulated Open Data Basel-Stadt export.

AI citation: written with Claude Code (Anthropic) on 2026-12-03.
"""

import io
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import pytest

from src.data import database
from src.data import download_basel as dl

# The export answers with CSV, ";" between the values (like the real answer of 2026-12-03).
CSV = """published;id;title;free;total
2026-11-30T12:00:24+00:00;baselparkhauscity;Parkhaus City;12;1114
2026-11-30T13:00:08+00:00;baselparkhauscity;Parkhaus City;16;1114
2026-11-30T13:00:08+00:00;baselparkhauscity;Parkhaus City;16;1114
2026-11-30T12:00:24+00:00;baselparkhausanfos;Parkhaus Anfos;171;165
2026-11-30T13:00:08+00:00;baselparkhausanfos;Parkhaus Anfos;-3;165
2026-11-30T12:00:24+00:00;baselparkhauspostbasel;Parkhaus Post Basel;;
"""


def _raw() -> pd.DataFrame:
    return pd.read_csv(io.StringIO(CSV), sep=";")


def test_clean_history_matches_the_zurich_columns() -> None:
    history = dl.clean_history(_raw())
    assert list(history.columns) == ["timestamp", "garage_id", "garage_name", "free", "total"]
    assert str(history["timestamp"].dt.tz) == "Europe/Zurich"
    assert history["timestamp"].iloc[0] == pd.Timestamp("2026-11-30 13:00:24", tz="Europe/Zurich")  # 12:00 UTC
    city = history[history["garage_id"] == "baselparkhauscity"]
    assert list(city["free"]) == [12, 16]  # the duplicate is gone
    anfos = history[history["garage_id"] == "baselparkhausanfos"]
    assert list(anfos["free"]) == [165]  # 171 is cut to the capacity, -3 is left out
    assert "baselparkhauspostbasel" not in set(history["garage_id"])  # no free spaces


def test_values_stuck_for_days_are_left_out() -> None:
    times = pd.date_range("2026-11-01", periods=100, freq="h", tz="UTC")
    stuck = [0.0] * 80 + list(range(1, 21))  # 80 hours at 0, then changing every hour
    history = pd.DataFrame({"timestamp": times, "garage_id": "baselparkhausrebgasse", "free": stuck})
    kept = dl.drop_stuck_values(history, max_values=72)
    assert list(kept["free"]) == list(range(1, 21))
    busy = history.assign(free=[float(i % 7) for i in range(100)])
    assert len(dl.drop_stuck_values(busy)) == 100  # a garage in use keeps every value


def test_fetch_history_asks_for_the_period(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []

    def fake_get_text(url, params=None, **kwargs):
        calls.append((url, params))
        return CSV

    monkeypatch.setattr(dl, "get_text", fake_get_text)
    raw = dl.fetch_history(datetime(2025, 12, 3, tzinfo=timezone.utc), datetime(2026, 12, 3, tzinfo=timezone.utc))
    assert len(raw) == 6 and list(raw.columns) == ["published", "id", "title", "free", "total"]
    url, params = calls[0]
    assert url.endswith("/datasets/100014/exports/csv")  # one request, no row limit
    assert params["where"] == "published >= date'2025-12-03' and published < date'2026-12-03'"
    assert params["timezone"] == "UTC"


def test_fetch_history_returns_none_when_the_portal_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(dl, "get_text", lambda url, params=None, **kwargs: None)
    assert dl.fetch_history(datetime(2026, 1, 1), datetime(2026, 2, 1)) is None


def test_main_saves_csv_and_imports_into_the_database(monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
                                                      capsys: pytest.CaptureFixture) -> None:
    database_path, csv_path = tmp_path / "real.db", tmp_path / "history_basel.csv"
    monkeypatch.setattr(dl, "get_text", lambda url, params=None, **kwargs: CSV)
    monkeypatch.setattr(dl, "DB_PATH", database_path)
    monkeypatch.setattr(dl, "BASEL_HISTORY_CSV_PATH", csv_path)
    monkeypatch.setattr(sys, "argv", ["download_basel", "--start", "2026-11-30", "--end", "2026-11-30"])
    dl.main()
    out = capsys.readouterr().out
    assert "Imported 3 new rows" in out and "Left out: 3 of 6 rows" in out
    assert pd.read_csv(csv_path)["timestamp"].iloc[0] == "2026-11-30T13:00:24+01:00"
    stored = database.load_history(db_path=database_path)
    assert set(stored["garage_id"]) == {"baselparkhauscity", "baselparkhausanfos"}
    assert stored["capacity"].max() == 1114
