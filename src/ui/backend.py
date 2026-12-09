"""UI data layer: cached backend calls.

AI use: This file was created with the help of Claude Code Opus 5.5 (Anthropic).
AI was used to integrate API and model calls into the user interface.

The API and model calls of the app go through this module (only the model
metadata for the "synthetic data" warning is read in app.py directly), so that
Streamlit caches results across reruns (``st.cache_data``). The hourly prices
come from ``data/garage_prices.csv`` (see ``src/data/prices.py``).
"""

from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

from src import config
from src.data import database, geocoding, prices
from src.data.cities import registry, zurich
from src.data.garages import fetch_garages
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
    """Current time in Zurich (the server itself may run in UTC).

    Returns:
        A timezone-aware datetime in Europe/Zurich.
    """
    return datetime.now(TZ)


def display_name(name: str, garage_id: str) -> str:
    """Name to show for a garage: "Parkhaus Urania" instead of ParkenDD's bare "Urania".

    Args:
        name: Name from the data source.
        garage_id: Id of the garage; ids with "parkplatz" are open-air car parks.

    Returns:
        The name, with "Parkhaus " or "Parkplatz " in front if it does not start with "Park".
    """
    if name.lower().startswith("park"):
        return name
    if "parkplatz" in garage_id:
        return f"Parkplatz {name}"
    return f"Parkhaus {name}"


def availability(free: int) -> str:
    """Traffic-light status of a number of free spots (thresholds in config).

    Args:
        free: Free spaces.

    Returns:
        "good" (from ``FREE_GREEN_FROM``), "tight" (from ``FREE_ORANGE_FROM``) or "full".
    """
    if free >= config.FREE_GREEN_FROM:
        return "good"
    if free >= config.FREE_ORANGE_FROM:
        return "tight"
    return "full"


def status_color(status: str) -> str:
    """Colour of a traffic-light state in the light or dark palette (theme.py).

    The colour is always shown together with the label, never alone.

    Args:
        status: "good", "tight" or "full".

    Returns:
        The colour as "#rrggbb".
    """
    palette = theme.colors()
    if status == "good":
        return palette["available"]
    if status == "tight":
        return palette["limited"]
    return palette["unavailable"]


# Traffic-light state -> Streamlit's colour name for Markdown (":green[...]") and st.badge.
# config.toml sets these colours to the palette: greenColor = available, orangeColor = limited, redColor = full.
STATUS_TEXT_COLORS = {"good": "green", "tight": "orange", "full": "red"}


def free_color(free: int) -> str:
    """Streamlit colour name for a number of free spots (thresholds in config).

    Args:
        free: Free spaces.

    Returns:
        "green", "orange" or "red", for Markdown (":green[...]") and ``st.badge``.
    """
    return STATUS_TEXT_COLORS[availability(free)]


def status_label(status: str) -> str:
    """Label of a traffic-light state in the chosen language, e.g. "good" -> "Gut verfügbar".

    Args:
        status: "good", "tight" or "full".

    Returns:
        The label in German or English.
    """
    german, english = STATUS_LABELS[status]
    return tr(german, english)


def prices_known(city: str = config.DEFAULT_CITY) -> bool:
    """Check whether hourly prices are known for this city (Zurich, Basel, St. Gallen; not Winterthur, Geneva).

    Args:
        city: City key.

    Returns:
        True if at least one garage of the city has a price.
    """
    return prices.city_has_prices(city)


def prices_checked_on() -> str:
    """Date the prices were copied from the operators' websites.

    Returns:
        The date in the chosen language, e.g. "03.12.2026" / "3 Dec 2026".
    """
    day = date.fromisoformat(config.PRICES_CHECKED_ON)
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    return tr(day.strftime("%d.%m.%Y"), f"{day.day} {months[day.month - 1]} {day.year}")


def occupancy_source(city: str) -> str:
    """Where the occupancy of a city comes from and its licence.

    Args:
        city: City key.

    Returns:
        e.g. "Parkhäuser Basel-Stadt / Open Data Basel-Stadt, CC BY 4.0".
    """
    source = registry.get_source(city)
    return f"{source.attribution}, {source.licence}"


def uses_synthetic_db() -> bool:
    """Check whether the database contains invented (synthetic) data.

    Returns:
        True for synthetic development data, False otherwise (also without a database).
    """
    db = Path(config.DB_PATH)
    return db.exists() and database.is_synthetic(db)


# --- Geocoding -----------------------------------------------------------------


def geocode(query: str, city: str = config.DEFAULT_CITY) -> Location | None:
    """Resolve an address, place name or ``"lat, lon"`` (Nominatim, cached).

    Addresses in ``city`` are preferred. For Zurich the default area of the address search is used.

    Args:
        query: The text the user typed.
        city: City key of the chosen city.

    Returns:
        The place, with ``Location.name`` = the short name of what was found
        (e.g. "Höschgasse, 8008 Zürich"); ``None`` if nothing was found.
    """
    viewbox = None
    if city != config.DEFAULT_CITY:
        viewbox = registry.get_source(city).nominatim_viewbox()
    place = geocoding.find_place(query, viewbox)
    if place is None:
        return None
    lat, lon, name = place
    return Location(lat, lon, name=name)  # name: what was found, e.g. "Höschgasse, 8008 Zürich"


# --- Cached backend calls --------------------------------------------------------


# @st.cache_data: Streamlit remembers the result for the same arguments (here for 60 seconds),
# so the page does not calculate everything again after every click.
@st.cache_data(ttl=60, show_spinner=False)
def candidates(dest_lat: float, dest_lon: float, time_iso: str,
               origin_lat: float | None = None, origin_lon: float | None = None,
               city: str = config.DEFAULT_CITY, arrive_by: bool = False) -> pd.DataFrame:
    """All garages of the city for the trip (``build_candidates``, without price limit).

    The arguments are plain numbers and text (not ``Location`` or ``datetime``
    objects), so Streamlit can use them as the cache key.

    Args:
        dest_lat: Latitude of the destination.
        dest_lon: Longitude of the destination.
        time_iso: Departure time as ISO text (the wanted arrival if ``arrive_by``).
        origin_lat: Latitude of the start (None = unknown start).
        origin_lon: Longitude of the start (None = unknown start).
        city: City key.
        arrive_by: True if ``time_iso`` is when the user wants to be at the destination.

    Returns:
        The table of ``build_candidates`` (one row per garage).
    """
    origin = None
    if origin_lat is not None and origin_lon is not None:
        origin = Location(origin_lat, origin_lon)
    return build_candidates(origin, Location(dest_lat, dest_lon), datetime.fromisoformat(time_iso), city, arrive_by)


class TransitUnavailable(Exception):
    """No connection found. Raised so that Streamlit does not cache the failure."""


@st.cache_data(ttl=config.TRANSIT_CACHE_TTL_S, show_spinner=False)
def _transit(origin_lat: float, origin_lon: float, dest_lat: float, dest_lon: float, time_iso: str,
             arrive_by: bool = False) -> TransitOption:
    """Cached request to the transit API (plain arguments, so they can be the cache key).

    Args:
        origin_lat: Latitude of the start.
        origin_lon: Longitude of the start.
        dest_lat: Latitude of the destination.
        dest_lon: Longitude of the destination.
        time_iso: Departure time as ISO text (the wanted arrival if ``arrive_by``).
        arrive_by: True if ``time_iso`` is when the user wants to arrive.

    Returns:
        The transit option (see ``mode_compare.transit_option``).

    Raises:
        TransitUnavailable: If there is no connection; a raised error is not cached.
    """
    option = transit_option(
        Location(origin_lat, origin_lon), Location(dest_lat, dest_lon), datetime.fromisoformat(time_iso), arrive_by
    )
    if not option["available"]:
        raise TransitUnavailable
    return option


def transit(origin: Location, destination: Location, trip_time: datetime, arrive_by: bool = False) -> TransitOption:
    """Next public transport connection for the trip.

    Args:
        origin: Start of the trip.
        destination: Destination of the trip.
        trip_time: Planned departure (the wanted arrival if ``arrive_by``).
        arrive_by: True if ``trip_time`` is when the user wants to arrive.

    Returns:
        The transit option, or ``NO_TRANSIT`` if the API fails or finds no connection.
    """
    try:
        return _transit(origin.lat, origin.lon, destination.lat, destination.lon, trip_time.isoformat(), arrive_by)
    except TransitUnavailable:
        return NO_TRANSIT


@st.cache_data(ttl=config.PARKING_CACHE_TTL_S, show_spinner=False)
def forecast_curve(garage_id: str, hours: int) -> pd.DataFrame:
    """Cached forecast curve of one garage (``predict.forecast_curve``).

    Args:
        garage_id: Stable garage id.
        hours: Length of the curve in hours.

    Returns:
        DataFrame with ``timestamp`` and ``free_pred``, every 15 minutes.
    """
    return predict.forecast_curve(garage_id, hours)


LIVE_COLUMNS = ["garage_id", "name", "lat", "lon", "capacity", "free_now", "price_per_hour", "updated_at"]


@st.cache_data(ttl=config.PARKING_CACHE_TTL_S, show_spinner=False)
def live_garages(city: str = config.DEFAULT_CITY) -> pd.DataFrame:
    """All garages of a city with their live occupancy, one row each.

    Used for the overview cards and for the map before a destination is entered.
    Garages without a current value are left out.

    Args:
        city: City key.

    Returns:
        DataFrame with the columns ``LIVE_COLUMNS``.
    """
    rows = []
    for garage in fetch_garages(city):
        if garage.free_spots is None:
            continue
        rows.append({
            "garage_id": garage.id,
            "name": garage.name,
            "lat": garage.location.lat,
            "lon": garage.location.lon,
            "capacity": garage.capacity,
            "free_now": garage.free_spots,
            "price_per_hour": garage.hourly_rate_chf,
            "updated_at": garage.updated_at,
        })
    table = pd.DataFrame(rows, columns=LIVE_COLUMNS)
    table["price_per_hour"] = table["price_per_hour"].astype(float)  # None -> NaN
    return table


def summarize_garages(garages: pd.DataFrame) -> dict:
    """Key figures of all garages of a city right now (the four overview cards).

    Args:
        garages: Output of ``live_garages``.

    Returns:
        A dict with ``count`` (number of garages), ``free`` and ``capacity`` (spaces),
        ``occupied_percent`` (None without capacity), ``cheapest`` (None, or a dict with
        ``name`` and ``price`` of the cheapest garage that still has free spaces),
        ``updated_at`` (newest measurement, Zurich time, or None) and ``example_data``
        (True if the live data is not available and example garages are shown).
    """
    free = int(garages["free_now"].sum())
    capacity = int(garages["capacity"].sum())
    occupied_percent = None
    if capacity > 0:
        occupied_percent = round((capacity - free) / capacity * 100)

    # Cheapest garage with free spaces and a known price; with the same price, the one with more space.
    has_space = garages["free_now"] > 0  # True/False for every garage
    has_price = garages["price_per_hour"].notna()
    with_space = garages[has_space & has_price]  # "&" means "and": both must be True
    cheapest = None
    if not with_space.empty:
        row = with_space.sort_values(["price_per_hour", "free_now"], ascending=[True, False]).iloc[0]
        cheapest = {"name": display_name(row["name"], row["garage_id"]), "price": float(row["price_per_hour"])}

    updated_at = None
    measured = garages["updated_at"].dropna()
    if not measured.empty:
        updated_at = pd.Timestamp(measured.max()).tz_convert(TZ)

    example_data = False
    for garage_id in garages["garage_id"]:
        if zurich.is_dummy(garage_id):
            example_data = True
    return {"count": len(garages), "free": free, "capacity": capacity, "occupied_percent": occupied_percent,
            "cheapest": cheapest, "updated_at": updated_at, "example_data": example_data}
