"""UI data layer: cached backend calls.

Every API/model call of the app goes through this module, so that Streamlit
caches results across reruns (``st.cache_data``). Placeholder prices are
switched in ``config.USE_PLACEHOLDER_PRICES``.
"""

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

from src import config
from src.data import database, geocoding
from src.ml import predict
from src.models import Location, TransitOption
from src.recommendation.candidates import build_candidates
from src.recommendation.mode_compare import NO_TRANSIT, transit_option
from src.ui import theme
from src.ui.language import tr

TZ = ZoneInfo(config.ZURICH_TZ)

# The three traffic-light states "good", "tight" and "full" -> (German label, English label).
STATUS_LABELS = {
    "good": ("Gut verfügbar", "Plenty of space"),
    "tight": ("Wird knapp", "Getting tight"),
    "full": ("Fast voll", "Almost full"),
}


# --- Time & formatting helpers -------------------------------------------------


def now() -> datetime:
    """Current time in Zurich (the server itself may run in UTC)."""
    return datetime.now(TZ)


def display_name(name: str, garage_id: str) -> str:
    """"Parkhaus Urania" instead of ParkenDD's bare "Urania"."""
    if name.lower().startswith("park"):
        return name
    if "parkplatz" in garage_id:
        return f"Parkplatz {name}"
    return f"Parkhaus {name}"


def availability(free: int) -> str:
    """Traffic-light status of a number of free spots: "good", "tight" or "full" (thresholds: config)."""
    if free >= config.FREE_GREEN_FROM:
        return "good"
    if free >= config.FREE_ORANGE_FROM:
        return "tight"
    return "full"


def status_color(status: str) -> str:
    """Colour of a traffic-light state in the light or dark palette (theme.py).

    The colour is always shown together with the label, never alone.
    """
    palette = theme.colors()
    if status == "good":
        return palette["available"]
    if status == "tight":
        return palette["limited"]
    return palette["unavailable"]


def status_label(status: str) -> str:
    """Label of a traffic-light state in the chosen language, e.g. "good" -> "Gut verfügbar"."""
    german, english = STATUS_LABELS[status]
    return tr(german, english)


def prices_are_placeholders() -> bool:
    """True while the hourly prices are only guesses."""
    return config.USE_PLACEHOLDER_PRICES


def uses_synthetic_db() -> bool:
    """True if the database contains invented data."""
    db = Path(config.DB_PATH)
    return db.exists() and database.is_synthetic(db)


# --- Geocoding -----------------------------------------------------------------


def geocode(query: str) -> Location | None:
    """Resolve an address, place name or ``"lat, lon"`` (Nominatim, cached); ``None`` if unknown."""
    coords = geocoding.geocode(query)
    if coords is None:
        return None
    return Location(coords[0], coords[1], name=query.strip())


# --- Cached backend calls --------------------------------------------------------


# @st.cache_data: Streamlit remembers the result for the same arguments (here for 60 seconds),
# so the page does not calculate everything again after every click.
@st.cache_data(ttl=60, show_spinner=False)
def candidates(dest_lat: float, dest_lon: float, departure_iso: str,
               origin_lat: float | None = None, origin_lon: float | None = None) -> pd.DataFrame:
    """All garages for the trip (``build_candidates``, without price limit)."""
    origin = None
    if origin_lat is not None and origin_lon is not None:
        origin = Location(origin_lat, origin_lon)
    return build_candidates(origin, Location(dest_lat, dest_lon), datetime.fromisoformat(departure_iso))


class TransitUnavailable(Exception):
    """No connection found. Raised so that Streamlit does not cache the failure."""


@st.cache_data(ttl=config.TRANSIT_CACHE_TTL_S, show_spinner=False)
def _transit(origin_lat: float, origin_lon: float, dest_lat: float, dest_lon: float, departure_iso: str) -> TransitOption:
    """Cached request to the transit API."""
    option = transit_option(
        Location(origin_lat, origin_lon), Location(dest_lat, dest_lon), datetime.fromisoformat(departure_iso)
    )
    if not option["available"]:
        raise TransitUnavailable
    return option


def transit(origin: Location, destination: Location, departure: datetime) -> TransitOption:
    """Next public transport connection (``NO_TRANSIT`` if the API fails)."""
    try:
        return _transit(origin.lat, origin.lon, destination.lat, destination.lon, departure.isoformat())
    except TransitUnavailable:
        return NO_TRANSIT


@st.cache_data(ttl=config.PARKING_CACHE_TTL_S, show_spinner=False)
def forecast_curve(garage_id: str, hours: int) -> pd.DataFrame:
    """Cached forecast (``predict.forecast_curve``)."""
    return predict.forecast_curve(garage_id, hours)
