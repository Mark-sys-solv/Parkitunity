"""Basel: live occupancy from Open Data Basel-Stadt (dataset 100088).

AI use: written with the help of Claude Code Opus 5.5 (Anthropic) on 2026-12-03.

Checked on 2026-12-03: https://api.parkendd.de/Basel still answers, but its data
stopped on 2026-11-18 (``last_updated``). ParkenDD itself names this dataset of
the canton as its source, and the dataset is updated every minute, so we read it
directly. Each garage has its own time (``published``): a garage whose sensor
stopped (e.g. "Post Basel") is recognised as outdated by the normalizer.
"""

import logging

import pandas as pd

from src import config
from src.data.cities.base import LIVE, CitySource, empty_table
from src.data.cities.normalizer import normalize
from src.data.http_utils import get_json

logger = logging.getLogger(__name__)

SOURCE = CitySource(
    key="basel",
    name="Basel",
    status=LIVE,
    url="https://data.bs.ch/api/explore/v2.1/catalog/datasets/100088/records",
    data_format="JSON (Opendatasoft Explore API v2.1)",
    licence="CC BY 4.0",
    attribution="Parkhäuser Basel-Stadt / Open Data Basel-Stadt",
    update_frequency="every minute",
    center=(47.5596, 7.5886),
    bounds=(47.52, 47.60, 7.55, 7.66),
)

# Status words of the source -> standard status.
STATUS = {"offen": "open", "zu": "closed"}


def fetch() -> pd.DataFrame:
    """Current occupancy of the Basel garages.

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
        point = record.get("geo_point_2d") or {}  # None if the garage has no position
        name = record.get("title") or record.get("name")  # "Parkhaus City" (title) or "City" (name)
        rows.append({
            "garage_id": record.get("id"),
            "garage_name": name,
            "latitude": point.get("lat"),
            "longitude": point.get("lon"),
            "available_spaces": record.get("free"),
            "total_spaces": record.get("total"),
            "status": STATUS.get(record.get("status")),
            "last_updated": record.get("published"),
        })
    return rows
