"""Hourly parking prices of the garages, read from ``data/garage_prices.csv``.

AI citation: written with Claude Code (Anthropic) on 2026-12-03.

None of the live data sources (ParkenDD, the city APIs) has prices. The prices in the
CSV were copied by hand from the official websites of the parking guidance systems of
Zurich, Basel and St. Gallen on ``config.PRICES_CHECKED_ON``; every row names its page.

The price is the price of the FIRST HOUR on a weekday during the day (CHF). The app
uses it as the hourly rate. Many garages get more expensive after the first hour, so
the costs of a long stay come out a bit too low. Winterthur and Geneva have no prices:
no official list could be used (see docs/swiss_parking_sources.md).
"""

import csv

from src import config

# Garage id -> price of the first hour in CHF. Filled the first time it is needed.
_PRICES: dict[str, float] = {}
# City key -> True if at least one garage of the city has a price.
_CITIES_WITH_PRICES: set[str] = set()


def load_prices() -> dict[str, float]:
    """All known prices: garage id -> CHF for the first hour (rows without a price are left out)."""
    if _PRICES:
        return _PRICES
    with open(config.GARAGE_PRICES_FILE, encoding="utf-8") as file:
        for row in csv.DictReader(file):
            if row["first_hour_chf"] == "":  # price unknown (e.g. not on the operator's page)
                continue
            _PRICES[row["garage_id"]] = float(row["first_hour_chf"])
            _CITIES_WITH_PRICES.add(row["city"])
    return _PRICES


def hourly_rate(garage_id: str) -> float | None:
    """Price of the first hour in CHF, or ``None`` if the garage has no known price."""
    return load_prices().get(garage_id)


def city_has_prices(city: str) -> bool:
    """True if prices are known for (some) garages of this city, e.g. "zurich"."""
    load_prices()
    return city in _CITIES_WITH_PRICES
