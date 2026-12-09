"""St. Gallen: live occupancy from the open data portal of the city of St. Gallen.

AI use: written with the help of Claude Code Opus 5.5 (Anthropic) on 2026-12-03.

Dataset "Freie Parkplätze in der Stadt St.Gallen" of PLS Parkleitsystem
St.Gallen AG. Checked on 2026-12-03: 14 garages, updated every minute, with
free, occupied and total spaces, coordinates and a time per garage.
Licence CC BY-NC 4.0: name the source, no commercial use.
"""

import logging

import pandas as pd

from src import config
from src.data.cities.base import LIVE, CitySource, empty_table
from src.data.cities.normalizer import normalize
from src.data.http_utils import get_json

logger = logging.getLogger(__name__)

SOURCE = CitySource(
    key="st-gallen",
    name="St. Gallen",
    status=LIVE,
    url="https://daten.stadt.sg.ch/api/explore/v2.1/catalog/datasets/freie-parkplatze-in-der-stadt-stgallen-pls/records",
    data_format="JSON (Opendatasoft Explore API v2.1)",
    licence="CC BY-NC 4.0 (no commercial use)",
    attribution="PLS Parkleitsystem St.Gallen AG / Open Data St.Gallen",
    update_frequency="every minute",
    center=(47.4245, 9.3767),
    bounds=(47.40, 47.45, 9.30, 9.43),
)

# Status words of the source -> standard status.
STATUS = {"offen": "open", "geschlossen": "closed", "zu": "closed"}


def fetch() -> pd.DataFrame:
    """Current occupancy of the St. Gallen garages.

    Returns:
        The standard table (``base.COLUMNS``); empty if the API is down or its
        answer has an unexpected shape.
    """
    data = get_json(SOURCE.url, params={"limit": 100}, timeout=config.CITY_TIMEOUT_S, retries=1)
    if not isinstance(data, dict) or not isinstance(data.get("results"), list):
        logger.error("%s: no usable parking data from %s", SOURCE.name, SOURCE.url)
        return empty_table()
    return normalize(parse(data), SOURCE)


def parse(data: dict) -> list[dict]:
    """Rename the fields of one API answer to the standard names.

    Args:
        data: The decoded JSON answer; its garages are in ``data["results"]``.

    Returns:
        One dict per garage with standard keys, ready for ``normalize``.
    """
    rows = []
    for record in data["results"]:
        point = record.get("koordinaten") or {}
        garage_id = None
        if record.get("ph_id") is not None:
            garage_id = f"stgallen-{record['ph_id']}"  # the source ids ("25") are only unique within the city
        rows.append({
            "garage_id": garage_id,
            "garage_name": record.get("ph_name"),
            "latitude": point.get("lat"),
            "longitude": point.get("lon"),
            "available_spaces": record.get("frei"),
            "total_spaces": record.get("anzahl_parkplatze"),
            "occupied_spaces": record.get("besetzt"),
            "status": STATUS.get(str(record.get("ph_status")).lower()),
            "last_updated": record.get("letzte_aktualisierung"),
        })
    return rows
