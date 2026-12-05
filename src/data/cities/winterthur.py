"""Winterthur: live occupancy from the WFS of the city's parking guidance system.

AI use: written with Claude Code (Anthropic) on 2026-12-03.

Checked on 2026-12-03 (https://stadtplan.winterthur.ch/wms/Parkleitsystem):
- The WFS offers only GML output (GML 3.2 / 3.1.1 / 2.1.2). A request for
  GeoJSON or JSON is answered with "400 Bad Request", so we read the GML (XML)
  with the standard library.
- Every feature has the attributes Name, FreiePlaetze, BelegtePlaetze,
  Kapazitaet, LetzteAktualisierung, Latitude and Longitude (all as text), and a
  point in Swiss coordinates (LV95, EPSG:2056).
- Asking for EPSG:4326 does NOT give degrees: the server only swaps the two
  LV95 numbers. So we use the Latitude/Longitude attributes, and convert the
  LV95 point ourselves only if they are missing.
"""

import logging
import xml.etree.ElementTree as ET

import pandas as pd

from src import config
from src.data.cities.base import LIVE, CitySource, empty_table
from src.data.cities.normalizer import normalize
from src.data.cities.swiss_coords import lv95_to_wgs84
from src.data.http_utils import get_text

logger = logging.getLogger(__name__)

SOURCE = CitySource(
    key="winterthur",
    name="Winterthur",
    status=LIVE,
    url="https://stadtplan.winterthur.ch/wms/Parkleitsystem",
    data_format="XML (OGC WFS 2.0, GML 3.2; no GeoJSON)",
    licence="opendata.swiss terms of use: open use (https://opendata.swiss/terms-of-use#terms_open)",
    attribution="Stadt Winterthur, Geoinformation",
    update_frequency="continuously (per-garage times are a few minutes old)",
    center=(47.4997, 8.7241),
    bounds=(47.46, 47.54, 8.65, 8.80),
)

# The WFS request: all features of the only layer.
PARAMS = {
    "SERVICE": "WFS",
    "VERSION": "2.0.0",
    "REQUEST": "GetFeature",
    "TYPENAMES": "ms:ParkleitsystemLayer",
}
FEATURE_NAME = "ParkleitsystemLayer"


def fetch() -> pd.DataFrame:
    """Current occupancy of the Winterthur garages.

    Returns:
        The standard table (``base.COLUMNS``); empty if the WFS is down.
    """
    text = get_text(SOURCE.url, params=PARAMS, timeout=config.CITY_TIMEOUT_S, retries=1)
    if text is None:
        logger.error("%s: no usable parking data from %s", SOURCE.name, SOURCE.url)
        return empty_table()
    return normalize(parse(text), SOURCE)


def parse(text: str) -> list[dict]:
    """Read the garages from the GML answer of the WFS.

    Args:
        text: The XML answer of the WFS as text.

    Returns:
        One dict per garage with standard keys, ready for ``normalize``.
        Broken XML gives an empty list.
    """
    try:
        root = ET.fromstring(text)
    except ET.ParseError as error:
        logger.error("%s: the WFS answer is not valid XML (%s)", SOURCE.name, error)
        return []
    rows = []
    for element in root.iter():
        if _local_name(element.tag) != FEATURE_NAME:
            continue
        values = _child_texts(element)
        lat, lon = _coordinates(element, values)
        uid = values.get("UID")
        garage_id = None
        if uid:
            garage_id = f"winterthur-{uid}"
        rows.append({
            "garage_id": garage_id,
            "garage_name": values.get("Name"),
            "latitude": lat,
            "longitude": lon,
            "available_spaces": values.get("FreiePlaetze"),
            "total_spaces": values.get("Kapazitaet"),
            "occupied_spaces": values.get("BelegtePlaetze"),
            "last_updated": values.get("LetzteAktualisierung"),
        })
    return rows


def _local_name(tag: str) -> str:
    """Tag name without its XML namespace.

    Example: "{http://mapserver.gis.umn.edu/mapserver}Name" -> "Name".

    Args:
        tag: The tag of an XML element, maybe with a namespace in curly brackets.

    Returns:
        The name after the namespace.
    """
    return tag.split("}")[-1]


def _child_texts(feature: ET.Element) -> dict[str, str]:
    """Text of every direct child of a feature, e.g. {"Name": "Archhöfe", "FreiePlaetze": "7", ...}.

    Args:
        feature: One ``ParkleitsystemLayer`` element of the GML answer.

    Returns:
        Child name (without namespace) -> its text; children without text are left out.
    """
    values = {}
    for child in feature:
        if child.text is not None and child.text.strip():
            values[_local_name(child.tag)] = child.text.strip()
    return values


def _coordinates(feature: ET.Element, values: dict[str, str]) -> tuple:
    """Position of a feature in degrees: from the attributes, or converted from the LV95 point.

    Args:
        feature: One ``ParkleitsystemLayer`` element of the GML answer.
        values: Its child texts (output of ``_child_texts``).

    Returns:
        ``(lat, lon)``, or ``(None, None)`` if neither source gives a usable position.
    """
    try:
        return float(values["Latitude"]), float(values["Longitude"])
    except (KeyError, ValueError):
        pass  # no usable attributes: try the point
    for element in feature.iter():
        if _local_name(element.tag) == "pos" and element.text:
            numbers = element.text.split()  # e.g. "2697123.4 1262456.7" -> ["2697123.4", "1262456.7"]
            if len(numbers) != 2:
                break
            try:
                east = float(numbers[0])
                north = float(numbers[1])
            except ValueError:
                break
            if east > 2_000_000 and north > 1_000_000:  # LV95 numbers look like this in Switzerland
                return lv95_to_wgs84(east, north)
            break
    return None, None
