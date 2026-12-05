"""Garages for the app, for any city: the recommendation and the forecasts use this module.

AI use: written with Claude Code (Anthropic) on 2026-12-03.

- Zurich (the default) still comes from ``parking_api`` exactly as before:
  ParkenDD and dummy garages if the API is down.
- The other cities come from ``cities.registry`` (one adapter per city).
  A garage is offered only if its position, capacity and current number of
  free spaces are known: without them it can be neither shown nor ranked.
  There are no dummy garages: if a city's API is down, the city simply has no garages.
- Prices come from ``prices`` (data/garage_prices.csv) for every city; a garage
  without a known price has ``hourly_rate_chf = None``.
"""

import logging

import pandas as pd

from src import config
from src.data import parking_api, prices
from src.data.cities import registry
from src.models import Garage, Location

logger = logging.getLogger(__name__)

# Garage id -> city key, filled whenever garages are loaded. ``get_garage`` uses it to
# know which city to ask. Ids that are not in it belong to Zurich (as before).
_CITY_OF_GARAGE: dict[str, str] = {}


def fetch_garages(city: str = config.DEFAULT_CITY) -> list[Garage]:
    """The garages of one city that the app can show and rank (cached by the data layer).

    Args:
        city: City key, e.g. "basel" (see ``registry.ADAPTERS``).

    Returns:
        One ``Garage`` per usable garage; may be empty for a city whose API is down.
    """
    if city == "zurich":
        return parking_api.fetch_garages()
    garages = to_garages(registry.load_city(city))
    for garage in garages:
        _CITY_OF_GARAGE[garage.id] = city
    return garages


def get_garage(garage_id: str) -> Garage | None:
    """One garage by id, from the city it belongs to.

    Args:
        garage_id: Id of the garage, e.g. "baselparkhauscity".

    Returns:
        The garage, or ``None`` if it is unknown.
    """
    city = _CITY_OF_GARAGE.get(garage_id, "zurich")
    if city == "zurich":
        return parking_api.get_garage(garage_id)
    for garage in fetch_garages(city):
        if garage.id == garage_id:
            return garage
    return None


def to_garages(table: pd.DataFrame) -> list[Garage]:
    """Standard table (``cities.base.COLUMNS``) -> ``Garage`` objects for the app.

    Rows without position, capacity or current free spaces are left out (and
    logged): the app could not place them on the map or rank them, and an
    unknown number of free spaces must not be shown as 0. A closed garage has
    0 free spaces, as in the Zurich data.

    Args:
        table: Output of ``registry.load_city``.

    Returns:
        One ``Garage`` per usable row, with the price from ``prices`` if known.
    """
    garages = []
    skipped = []
    for row in table.to_dict("records"):
        needed = [row["latitude"], row["longitude"], row["total_spaces"], row["available_spaces"]]
        something_missing = False
        for value in needed:
            if pd.isna(value):
                something_missing = True
        if something_missing:
            skipped.append(row["garage_name"])
            continue
        free = int(row["available_spaces"])
        if row["status"] == "closed":
            free = 0
        updated_at = None
        if not pd.isna(row["last_updated"]):
            updated_at = row["last_updated"].to_pydatetime()
        price = prices.hourly_rate(row["garage_id"])  # None if the price is unknown
        if not pd.isna(row["price"]):  # a source with its own prices would win
            price = float(row["price"])
        garages.append(Garage(
            id=row["garage_id"],
            name=row["garage_name"],
            location=Location(float(row["latitude"]), float(row["longitude"]), row["garage_name"]),
            capacity=int(row["total_spaces"]),
            free_spots=free,
            hourly_rate_chf=price,
            updated_at=updated_at,
        ))
    if skipped:
        logger.info("Left out (no position, capacity or current data): %s", skipped)
    return garages


def clear() -> None:
    """Forget which garage belongs to which city (used by the tests)."""
    _CITY_OF_GARAGE.clear()
