"""Zurich: live occupancy of the parking garages via the ParkenDD API.

AI use: the city adapter part (``SOURCE``, ``fetch``, ``parse``) was written with
Claude Code (Anthropic) on 2026-12-03; the former ``src/data/parking_api.py`` was
merged into this file with Claude Code on 2026-12-06.
Comment: the Zurich API was first accessed manually but as it got more complex and as we added more cities
we let Claude Anthropic take care of it to make the data fit with all different cities

ParkenDD (https://api.parkendd.de) mirrors the official feed of PLS
Parkleitsystem Zürich AG (https://data.stadt-zuerich.ch/dataset/parkleitsystem,
RSS/XML, CC0). We keep ParkenDD because the trained model and the history in
the database use its garage ids (e.g. "zuerichparkhausurania"); a switch to the
RSS feed would need new ids and a new model.

Three ways to get the data:
- ``fetch_occupancy()``: raw records of the current occupancy (always fresh).
- ``fetch_garages()``:   ``Garage`` objects for the app (cached, dummy fallback).
- ``fetch()``:           the standard table of all cities (see ``base.COLUMNS``),
  used by ``registry``.
"""

import logging
from datetime import datetime, timezone

import pandas as pd

from src import config
from src.data import prices
from src.data.cities.base import LIVE, CitySource
from src.data.cities.normalizer import normalize
from src.data.http_utils import TimedCache, get_json
from src.models import Garage, Location

logger = logging.getLogger(__name__)

SOURCE = CitySource(
    key="zurich",
    name="Zürich",
    status=LIVE,
    url=config.PARKENDD_URL,
    data_format="JSON (ParkenDD API, mirror of the PLS Zürich RSS feed)",
    licence="CC0 (PLS Parkleitsystem Zürich AG)",
    attribution="PLS Parkleitsystem Zürich AG via ParkenDD",
    update_frequency="every few minutes (the ParkenDD mirror lags about 10-15 minutes)",
    center=config.ZURICH_CENTER,
    bounds=config.MAP_PICK_BOUNDS,
)

# ParkenDD lot states that carry no usable occupancy value.
_STATES_WITHOUT_DATA = ["nodata", "unknown"]

# The garages for the app, remembered for PARKING_CACHE_TTL_S seconds.
_GARAGES_CACHE = TimedCache(config.PARKING_CACHE_TTL_S)

# Dummy garages so the app still works when the API is down.
# Coordinates and capacities are approximate; the rates are the real first-hour prices
# of these garages (data/garage_prices.csv).
_DUMMY_GARAGES = [
    Garage("urania", "Parkhaus Urania", Location(47.3744, 8.5396, "Urania"), 600, 120, 4.0),
    Garage("jelmoli", "Parkhaus Jelmoli", Location(47.3737, 8.5373, "Jelmoli"), 220, 15, 3.0),
    Garage("hb", "Parkhaus Hauptbahnhof", Location(47.3797, 8.5388, "Hauptbahnhof"), 180, 40, 4.0),
    Garage("opera", "Parkhaus Opéra", Location(47.3650, 8.5470, "Opernhaus"), 300, 90, 4.0),
    Garage("hohe-promenade", "Parkhaus Hohe Promenade", Location(47.3685, 8.5480, "Hohe Promenade"), 550, 210, 4.0),
]


# --- Raw occupancy from ParkenDD -------------------------------------------


def fetch_occupancy(retries: int = 2) -> list[dict]:
    """Fetch the current occupancy of all Zurich garages.

    Args:
        retries: Extra attempts if the API fails (it is occasionally flaky).

    Returns:
        One dict per garage with keys ``garage_id`` (str), ``name`` (str),
        ``free_spots`` (int), ``capacity`` (int | None), ``timestamp``
        (timezone-aware UTC datetime of the last source update), ``lat`` and
        ``lon`` (float | None). Empty list if the API is unavailable.
    """
    data = get_json(config.PARKENDD_URL, timeout=config.PARKING_TIMEOUT_S, retries=retries)
    # A usable answer is a dict with a list of garages under "lots".
    if not isinstance(data, dict) or not isinstance(data.get("lots"), list):
        logger.error("No usable parking data from %s", config.PARKENDD_URL)
        return []
    return parse_parkendd(data)


def parse_parkendd(data: dict) -> list[dict]:
    """Convert a ParkenDD city response into occupancy records.

    Cleans up known quirks of the feed: lots without data are skipped,
    a capacity of 0 is treated as unknown, and ``free_spots`` is clipped to
    ``[0, capacity]`` (the feed sometimes reports more free spots than exist).

    Args:
        data: The decoded JSON answer of ``/Zuerich``.

    Returns:
        One record per usable lot (see ``fetch_occupancy`` for the keys).
    """
    timestamp = _parse_timestamp(data.get("last_updated"))
    records = []
    for lot in data.get("lots", []):
        try:
            if lot.get("state") in _STATES_WITHOUT_DATA or lot.get("free") is None:
                continue
            capacity = None  # 0 or missing = unknown
            if lot.get("total"):
                capacity = int(lot["total"])
            free = max(0, int(lot["free"]))
            if lot.get("state") == "closed":
                free = 0
            if capacity is not None:
                free = min(free, capacity)
            name = lot.get("name")
            if not name:
                name = str(lot["id"])
            coords = lot.get("coords")
            if not coords:
                coords = {}
            records.append({
                "garage_id": str(lot["id"]),
                "name": name,
                "free_spots": free,
                "capacity": capacity,
                "timestamp": timestamp,
                "lat": coords.get("lat"),
                "lon": coords.get("lng"),
            })
        except (KeyError, TypeError, ValueError) as error:
            logger.warning("Skipping malformed lot %r: %s", lot.get("id"), error)
    return records


def _parse_timestamp(value) -> datetime:
    """Parse ParkenDD's ``last_updated`` (ISO string in UTC, usually without time zone).

    Args:
        value: The ``last_updated`` field of the answer.

    Returns:
        A timezone-aware UTC datetime; the current time if the value cannot be read.
    """
    try:
        timestamp = datetime.fromisoformat(str(value))
        if timestamp.tzinfo is None:
            return timestamp.replace(tzinfo=timezone.utc)  # no time zone given: it is UTC
        return timestamp.astimezone(timezone.utc)
    except ValueError:
        logger.warning("Invalid last_updated %r, using current time", value)
        return datetime.now(timezone.utc).replace(microsecond=0)


# --- Garages for the app (used by garages.py) ------------------------------


def fetch_garages() -> list[Garage]:
    """Return garages for the app, cached for ``PARKING_CACHE_TTL_S`` seconds.

    Only garages with coordinates and a known capacity are returned, since the
    map and ranking need both. Falls back to dummy garages if live data is
    unavailable (or ``USE_DUMMY_DATA`` is set), so the result is never empty
    and a failing API is queried at most once per cache period.

    Returns:
        The Zurich garages as ``Garage`` objects (or the five dummy garages).
    """
    if config.USE_DUMMY_DATA:
        return list(_DUMMY_GARAGES)
    cached = _GARAGES_CACHE.get("garages")
    if cached is not None:
        return cached

    garages = []
    for record in fetch_occupancy(retries=1):
        # Skip garages without coordinates or without a known capacity.
        if record["lat"] is None or record["lon"] is None or not record["capacity"]:
            continue
        garages.append(Garage(
            id=record["garage_id"],
            name=record["name"],
            location=Location(record["lat"], record["lon"], record["name"]),
            capacity=record["capacity"],
            free_spots=record["free_spots"],
            hourly_rate_chf=prices.hourly_rate(record["garage_id"]),  # ParkenDD has no prices
            updated_at=record["timestamp"],
        ))
    if not garages:
        logger.warning("Live parking data unavailable, using dummy garages")
        garages = list(_DUMMY_GARAGES)
    _GARAGES_CACHE.put("garages", garages)
    return garages


def is_dummy(garage_id: str) -> bool:
    """Check whether a garage is one of the built-in example garages.

    Args:
        garage_id: Id of the garage.

    Returns:
        True for a dummy garage (live data unavailable), False otherwise.
    """
    for garage in _DUMMY_GARAGES:
        if garage.id == garage_id:
            return True
    return False


def get_garage(garage_id: str) -> Garage | None:
    """Return a single Zurich garage by id.

    Args:
        garage_id: ParkenDD id, e.g. "zuerichparkhausurania".

    Returns:
        The garage, or ``None`` if it is unknown.
    """
    for garage in fetch_garages():
        if garage.id == garage_id:
            return garage
    return None


# --- Standard table for the city registry ----------------------------------


def fetch() -> pd.DataFrame:
    """Current occupancy of the Zurich garages.

    Returns:
        The standard table (``base.COLUMNS``); empty if ParkenDD is down.
    """
    return normalize(parse(fetch_occupancy(retries=1)), SOURCE)


def parse(records: list[dict]) -> list[dict]:
    """Rename the fields of ``fetch_occupancy`` to the standard names.

    ``fetch_occupancy`` already skips lots without data, sets closed lots to
    0 free spaces and cuts free spaces to the capacity.

    Args:
        records: Output of ``fetch_occupancy``.

    Returns:
        One dict per garage with standard keys, ready for ``normalize``.
    """
    rows = []
    for record in records:
        rows.append({
            "garage_id": record["garage_id"],
            "garage_name": record["name"],
            "latitude": record["lat"],
            "longitude": record["lon"],
            "available_spaces": record["free_spots"],
            "total_spaces": record["capacity"],
            "last_updated": record["timestamp"],
        })
    return rows
