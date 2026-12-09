"""What every city adapter shares: the standard table and the description of a source.

AI use: written with the help of Claude Code Opus 5.5 (Anthropic) on 2026-12-03.
holds what every adapter shares:
 (``zurich.py``, ``basel.py``, ...) downloads the data of one city
and turns it into the same table with the columns ``COLUMNS`` below (see
``normalizer.normalize``). A value the source does not provide stays empty
(NaN / NaT / None); nothing is invented.
"""

from dataclasses import dataclass

import pandas as pd

# The standard table: one row per garage.
COLUMNS = [
    "city",  # key of the city, e.g. "basel"
    "garage_id",  # unique id, stable between requests
    "garage_name",
    "latitude",  # WGS84 degrees, e.g. 47.56
    "longitude",  # WGS84 degrees, e.g. 7.59
    "available_spaces",  # free spaces right now (NaN = unknown or outdated)
    "total_spaces",  # capacity (NaN = unknown)
    "occupied_spaces",
    "occupancy_rate",  # occupied / total, between 0 and 1 (NaN if it cannot be calculated)
    "price",  # CHF per hour (no source provides prices yet: NaN)
    "status",  # "open", "closed", or missing (NaN) if unknown
    "last_updated",  # time of the measurement, timezone-aware UTC (NaT = unknown)
    "source",  # where the row comes from (URL of the API)
]
NUMBER_COLUMNS = ["latitude", "longitude", "available_spaces", "total_spaces", "occupied_spaces",
                  "occupancy_rate", "price"]

# Status of a source.
LIVE = "live"  # integrated, delivers live occupancy
PERMISSION_REQUIRED = "permission_required"  # data exists, but only with the operator's permission


@dataclass(frozen=True)
class CitySource:
    """Everything the app needs to know about the parking data of one city.

    The areas are used by the app for the map and the address search. Each
    field is explained in the comment next to it.
    """

    key: str  # e.g. "st-gallen" (the same keys as the city selector of the app)
    name: str  # e.g. "St. Gallen"
    status: str  # LIVE or PERMISSION_REQUIRED
    url: str  # address of the API ("" if there is none we may use)
    data_format: str  # e.g. "JSON (Opendatasoft Explore API v2.1)"
    licence: str
    attribution: str  # who has to be named when the data is shown
    update_frequency: str  # as stated by the source
    center: tuple[float, float]  # (lat, lon) of the city centre
    bounds: tuple[float, float, float, float]  # city area: (lat_min, lat_max, lon_min, lon_max)
    note: str = ""  # anything special, e.g. why a city has no live data

    def nominatim_viewbox(self) -> str:
        """The city area in the format of the Nominatim address search.

        Returns:
            The text "lon_left,lat_top,lon_right,lat_bottom", e.g. "7.55,47.6,7.66,47.52".
        """
        lat_min, lat_max, lon_min, lon_max = self.bounds
        return f"{lon_min},{lat_max},{lon_max},{lat_min}"


def empty_table() -> pd.DataFrame:
    """A standard table without rows (e.g. when an API is down).

    Returns:
        An empty DataFrame with the columns ``COLUMNS``.
    """
    return pd.DataFrame(columns=COLUMNS)
