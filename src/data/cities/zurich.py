"""Zurich: the existing ParkenDD integration (``src/data/parking_api.py``), as a standard table.

AI use: written with Claude Code (Anthropic) on 2026-12-03.

Nothing new is downloaded here: ``parking_api.fetch_occupancy`` already reads
ParkenDD, which mirrors the official feed of PLS Parkleitsystem Zürich AG
(https://data.stadt-zuerich.ch/dataset/parkleitsystem, RSS/XML, CC0). We keep
ParkenDD because the trained model and the history in the database use its
garage ids (e.g. "zuerichparkhausurania"); a switch to the RSS feed would
need new ids and a new model.
"""

import pandas as pd

from src import config
from src.data import parking_api
from src.data.cities.base import LIVE, CitySource
from src.data.cities.normalizer import normalize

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


def fetch() -> pd.DataFrame:
    """Current occupancy of the Zurich garages.

    Returns:
        The standard table (``base.COLUMNS``); empty if ParkenDD is down.
    """
    return normalize(parse(parking_api.fetch_occupancy(retries=1)), SOURCE)


def parse(records: list[dict]) -> list[dict]:
    """Rename the fields of ``parking_api.fetch_occupancy`` to the standard names.

    ``fetch_occupancy`` already skips lots without data, sets closed lots to
    0 free spaces and cuts free spaces to the capacity.

    Args:
        records: Output of ``parking_api.fetch_occupancy``.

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
