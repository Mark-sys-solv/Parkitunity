"""Address search (geocoding) with OpenStreetMap Nominatim.

AI use: the short name of the found place was added with Claude Code (Anthropic)
on 2026-12-04 (marked below). All further contributions have been written with the help
of Claude Code

Nominatim usage policy – please read before changing anything here:
https://operations.osmfoundation.org/policies/nominatim/

How we follow it:
- We identify ourselves with our own User-Agent: project name + a contact
  address from ``.env`` (``NOMINATIM_CONTACT``).
- At most 1 request per second (``_wait_for_rate_limit``).
- Results are cached (``st.cache_data``), so each address is looked up only once.
- No search-as-you-type: Streamlit text fields only send the text when the
  user presses Enter or leaves the field.

Search results are © OpenStreetMap contributors (ODbL); the app shows this
attribution in its footer.
"""

import logging
import threading
import time

import requests
import streamlit as st

from src import config

logger = logging.getLogger(__name__)

MIN_SECONDS_BETWEEN_REQUESTS = 1.0  # policy: "an absolute maximum of 1 request per second"
# Several app users may search at the same time. The lock makes them wait for
# each other, so that two requests never leave at the same moment.
_rate_lock = threading.Lock()
_last_request = 0.0  # time of our last request (time.monotonic)


def geocode(address: str, viewbox: str | None = None) -> tuple[float, float] | None:
    """Find the coordinates of an address or place in Switzerland.

    Results in the area ``viewbox`` are preferred (default: Zurich). Coordinates
    typed as ``"47.3697, 8.5391"`` are returned directly, without asking Nominatim.

    Args:
        address: e.g. "Bahnhofstrasse 1, Zürich" or "Kunsthaus Zürich".
        viewbox: Preferred area as "lon_left,lat_top,lon_right,lat_bottom", e.g. of
            another city: ``registry.get_source("basel").nominatim_viewbox()``.

    Returns:
        ``(lat, lon)``, or ``None`` if nothing was found or the service is
        not reachable (the error is logged).
    """
    place = find_place(address, viewbox)
    if place is None:
        return None
    return place[0], place[1]


def find_place(address: str, viewbox: str | None = None) -> tuple[float, float, str] | None:
    """Like ``geocode``, but also return a short name of the place that was found.

    The name shows the user what the app understood, e.g. "höschgasse" ->
    "Höschgasse, 8008 Zürich". Typed coordinates keep the typed text as name.

    Args:
        address: The text the user typed.
        viewbox: Preferred area (see ``geocode``); None = Zurich.

    Returns:
        ``(lat, lon, name)``, or ``None`` if nothing was found or the service is not reachable.
    """
    # AI citation: the found-place name was added with Claude Code (Anthropic) on 2026-12-04.
    text = " ".join(address.split())  # remove extra spaces
    if not text:
        return None
    coords = parse_coordinates(text)
    if coords is not None:
        return coords[0], coords[1], text
    try:
        if viewbox is None:
            return _lookup(text.lower())  # lower case: "Paradeplatz" and "paradeplatz" share a cache entry
        return _lookup(text.lower(), viewbox)
    except (requests.RequestException, ValueError, KeyError) as error:
        logger.warning("Address search for %r failed: %s", text, error)
        return None


@st.cache_data(ttl=config.GEOCODING_CACHE_TTL_S, show_spinner=False)
def _lookup(query: str, viewbox: str = config.NOMINATIM_VIEWBOX) -> tuple[float, float, str] | None:
    """Ask Nominatim (cached); return ``(lat, lon, short name)``.

    "Not found" (``None``) is cached; network errors raise an exception and
    are therefore NOT cached, so the next attempt asks again.

    Args:
        query: The search text in lower case (one cache entry per spelling).
        viewbox: Preferred area as "lon_left,lat_top,lon_right,lat_bottom".

    Returns:
        ``(lat, lon, short name)``, or None if Nominatim found nothing.

    Raises:
        requests.RequestException: If Nominatim cannot be reached or answers with an error.
    """
    _wait_for_rate_limit()
    response = requests.get(
        config.NOMINATIM_URL,
        params={
            "q": query,
            "format": "jsonv2",
            "limit": 1,
            "addressdetails": 1,  # street, postcode and town separately, for the short name
            "countrycodes": "ch",  # only Switzerland
            "viewbox": viewbox,  # prefer this area (default: Zurich) ...
            "bounded": 0,  # ... but also accept places outside of it
        },
        headers={"User-Agent": user_agent(), "Accept-Language": "de"},
        timeout=config.REQUEST_TIMEOUT_S,
    )
    response.raise_for_status()
    results = response.json()
    if not results:
        return None
    return float(results[0]["lat"]), float(results[0]["lon"]), short_name(results[0], query)


def short_name(result: dict, fallback: str) -> str:
    """A short, readable name of a Nominatim result, e.g. "Kunsthaus Zürich, Heimplatz 1, 8001 Zürich".

    Nominatim's full ``display_name`` lists district, county, canton and country as well,
    which is too long for the search bar. We keep: the name of the place (if it has one),
    street and house number, postcode and town.

    Args:
        result: One result of Nominatim (``format=jsonv2`` with ``addressdetails=1``).
        fallback: Used if the result has no usable parts (the typed text).

    Returns:
        The short name, or ``fallback``.
    """
    address = result.get("address") or {}
    parts = []
    name = (result.get("name") or "").strip()
    street = " ".join(p for p in [address.get("road", ""), address.get("house_number", "")] if p).strip()
    if name:
        parts.append(name)
    if street and street != name:
        parts.append(street)
    town = address.get("city") or address.get("town") or address.get("village") or address.get("municipality") or ""
    place = " ".join(p for p in [address.get("postcode", ""), town] if p).strip()
    if place and place != name:
        parts.append(place)
    if parts:
        return ", ".join(parts)
    display = (result.get("display_name") or "").split(",")
    if display[0].strip():
        return ", ".join(d.strip() for d in display[:2])
    return fallback


def user_agent() -> str:
    """Our own User-Agent for Nominatim, as the usage policy asks.

    Returns:
        Project name and, if ``NOMINATIM_CONTACT`` is set, the contact address.
    """
    contact = config.NOMINATIM_CONTACT.strip()
    if contact:
        return f"Parkitunity/0.1 (university project; {contact})"
    return "Parkitunity/0.1 (university project)"


def parse_coordinates(text: str) -> tuple[float, float] | None:
    """Parse ``"lat,lon"`` text into numbers.

    Args:
        text: e.g. "47.3697, 8.5391".

    Returns:
        ``(lat, lon)``, or ``None`` if the text is not two numbers in the valid range.
    """
    parts = text.split(",")
    if len(parts) != 2:
        return None
    try:
        lat, lon = float(parts[0]), float(parts[1])
    except ValueError:
        return None
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    return (lat, lon)


def _wait_for_rate_limit() -> None:
    """Sleep so that at least one second lies between two requests (Nominatim policy)."""
    global _last_request  # we change the variable defined at the top of this file
    with _rate_lock:  # only one user at a time runs the next lines
        wait = MIN_SECONDS_BETWEEN_REQUESTS - (_now() - _last_request)
        if wait > 0:
            _sleep(wait)
        _last_request = _now()


def _now() -> float:
    """Monotonic clock (separate function so tests can fake the time)."""
    return time.monotonic()


def _sleep(seconds: float) -> None:
    """Sleep (separate function so tests can skip waiting)."""
    time.sleep(seconds)
