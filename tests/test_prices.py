"""Tests for the hourly prices in data/garage_prices.csv (src/data/prices.py).

AI citation: written with Claude Code (Anthropic) on 2026-12-03.
"""

import csv

from src import config
from src.data import prices
from src.data.cities import zurich


def read_rows() -> list[dict]:
    """All rows of the price file, also those without a price."""
    with open(config.GARAGE_PRICES_FILE, encoding="utf-8") as file:
        return list(csv.DictReader(file))


def test_price_file_is_complete_and_plausible() -> None:
    rows = read_rows()
    ids = [row["garage_id"] for row in rows]
    assert len(ids) == len(set(ids))  # every garage only once
    for row in rows:
        assert row["city"] in ("zurich", "basel", "st-gallen")
        if row["first_hour_chf"] == "":
            assert row["note"] != ""  # a missing price is explained
            continue
        assert 0.5 <= float(row["first_hour_chf"]) <= 10.0  # CHF for one hour
        assert row["source_url"].startswith("https://")  # every price names its page


def test_hourly_rate() -> None:
    assert prices.hourly_rate("zuerichparkhausurania") == 4.0
    assert prices.hourly_rate("baselparkhauscity") == 3.0
    assert prices.hourly_rate("stgallen-22") == 2.4  # Parkhaus Rathaus
    assert prices.hourly_rate("baselparkhausmesse") is None  # no tariff on the operator's page
    assert prices.hourly_rate("unknown-garage") is None


def test_cities_with_prices() -> None:
    for city in ("zurich", "basel", "st-gallen"):
        assert prices.city_has_prices(city)
    for city in ("winterthur", "geneva", "bern"):
        assert not prices.city_has_prices(city)


def test_zurich_garages_get_the_real_price(monkeypatch) -> None:
    record = {"garage_id": "zuerichparkhaushauptbahnhof", "name": "Hauptbahnhof", "free_spots": 50,
              "capacity": 176, "timestamp": None, "lat": 47.3797, "lon": 8.5388}
    monkeypatch.setattr(config, "USE_DUMMY_DATA", False)
    monkeypatch.setattr(zurich, "fetch_occupancy", lambda retries=2: [record])
    garage = zurich.fetch_garages()[0]
    assert garage.hourly_rate_chf == 4.0  # the old placeholder was 6.0
