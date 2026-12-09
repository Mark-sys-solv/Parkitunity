"""Geneva: live occupancy from the ArcGIS FeatureServer of the canton (SITG).

AI use: written with the help of Claude Code Opus 5.5 (Anthropic) on 2026-12-03.

Checked on 2026-12-03:
- The FeatureServer ``Hosted/Parkings_LAST`` answers public queries without a
  login (capabilities "Query,Extract"). The layer in the SITG catalogue
  (``SITG/INFOMOB_PARKING_TEMPS_REEL``) exists, but its queries fail
  ("Failed to execute query", HTTP 400), so we use the hosted one.
- Fields: nom (name), placedisponible (free), capacite (capacity), date (time in
  milliseconds since 1970, UTC), etat (a state code 0-3 that the service does not
  explain, so we do not use it), id. Coordinates come in WGS84 with ``outSR=4326``.
- Quirks: some entries have id -1, no position and capacity 0; "Mont-Blanc" appears
  twice; some garages have not been updated for months; some report more free
  spaces than their capacity. The normalizer handles all of these.
- Licence: the service itself names none. The SITG catalogue describes its
  real-time parking data as open data for free use; check this before publishing.
"""

import logging

import pandas as pd

from src import config
from src.data.cities.base import LIVE, CitySource, empty_table
from src.data.cities.normalizer import normalize
from src.data.http_utils import get_json

logger = logging.getLogger(__name__)

SOURCE = CitySource(
    key="geneva",
    name="Genève",
    status=LIVE,
    url="https://app2.ge.ch/tergeoservices/rest/services/Hosted/Parkings_LAST/FeatureServer/0/query",
    data_format="JSON (ArcGIS REST FeatureServer query)",
    licence="not stated by the service; SITG lists its real-time parking data as open data (free use)",
    attribution="SITG / État de Genève (Fondation des Parkings)",
    update_frequency="every 5 minutes (SITG)",
    center=(46.2044, 6.1432),
    bounds=(46.16, 46.25, 6.09, 6.22),
)

PARAMS = {
    "where": "1=1",  # all garages
    "outFields": "id,nom,placedisponible,capacite,date",
    "outSR": "4326",  # coordinates in WGS84 degrees
    "f": "json",
}


def fetch() -> pd.DataFrame:
    """Current occupancy of the Geneva garages.

    Returns:
        The standard table (``base.COLUMNS``); empty if the API is down or
        answers with an error.
    """
    data = get_json(SOURCE.url, params=PARAMS, timeout=config.CITY_TIMEOUT_S, retries=1)
    # ArcGIS reports errors as a normal answer with the key "error".
    if not isinstance(data, dict) or not isinstance(data.get("features"), list):
        error = None
        if isinstance(data, dict):
            error = data.get("error")
        logger.error("%s: no usable parking data from %s (%s)", SOURCE.name, SOURCE.url, error)
        return empty_table()
    if data.get("exceededTransferLimit"):
        logger.warning("%s: the server returned only part of the garages", SOURCE.name)
    return normalize(parse(data), SOURCE)


def parse(data: dict) -> list[dict]:
    """Rename the fields of one API answer to the standard names.

    Args:
        data: The decoded JSON answer; its garages are in ``data["features"]``.

    Returns:
        One dict per garage with standard keys, ready for ``normalize``.
    """
    rows = []
    for feature in data["features"]:
        attributes = feature.get("attributes") or {}
        point = feature.get("geometry") or {}  # None for garages without a position
        rows.append({
            "garage_id": _garage_id(attributes),
            "garage_name": attributes.get("nom"),
            "latitude": point.get("y"),
            "longitude": point.get("x"),
            "available_spaces": attributes.get("placedisponible"),
            "total_spaces": attributes.get("capacite"),
            "last_updated": _time(attributes.get("date")),
        })
    return rows


def _garage_id(attributes: dict) -> str | None:
    """Stable id of a Geneva garage: "geneva-80", or "geneva-mont-blanc" for entries without a real id (id -1).

    Args:
        attributes: The ``attributes`` of one ArcGIS feature.

    Returns:
        The id, or None if the entry has neither an id nor a name.
    """
    number = attributes.get("id")
    if isinstance(number, (int, float)) and number > 0:
        return f"geneva-{int(number)}"
    name = attributes.get("nom")
    if not name:
        return None
    return "geneva-" + _slug(name)


def _slug(name) -> str:
    """Name as a short id: lower case, every other character becomes "-": "Mont-Blanc (P+R)" -> "mont-blanc-p-r".

    Only the letters a-z and the digits 0-9 are kept. Several other characters in a
    row give a single "-", and there is no "-" at the start or the end.

    Args:
        name: The name of the garage (any value; it is turned into text first).

    Returns:
        The short id, e.g. "mont-blanc-p-r".
    """
    text = ""
    for character in str(name).lower():
        if "a" <= character <= "z" or "0" <= character <= "9":
            text = text + character
        elif not text.endswith("-"):
            text = text + "-"
    return text.strip("-")


def _time(milliseconds) -> pd.Timestamp | None:
    """Convert an ArcGIS time (milliseconds since 1970, UTC) to a timestamp.

    Args:
        milliseconds: The ``date`` attribute of a feature.

    Returns:
        A timezone-aware UTC timestamp, or None if the value is missing or not a number.
    """
    if not isinstance(milliseconds, (int, float)):
        return None
    return pd.to_datetime(milliseconds, unit="ms", utc=True)
