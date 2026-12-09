"""Driving times, walking times, distances and address search.

AI use: ``get_drives`` and ``_ask_openrouteservice`` were written with
Claude Opus 5.5 on 2026-12-02 (marked below). All further functions were also
written with the help of Claude Code Opus 5.5
Driving times:

- With ``ROUTING_API_KEY`` in ``.env`` (free key from openrouteservice.org):
  real road network from OpenRouteService (no live traffic). One request
  returns the drives from the start to ALL garages (the "matrix" API).
- Without a key, if the API fails, or if it finds no route: an estimate,
  straight-line distance x ``ROAD_FACTOR`` at ``AVG_CITY_SPEED_KMH`` (config).

A point can be given as a ``Location`` or as a ``(lat, lon)`` tuple.
A drive is a tuple ``(distance in km, duration in minutes)``.
"""

import logging
import math

from src import config
from src.data.geocoding import geocode as find_coordinates
from src.data.http_utils import TimedCache, post_json
from src.models import Location

logger = logging.getLogger(__name__)

EARTH_RADIUS_KM = 6371.0
# Roads do not change quickly: the same question is sent at most once an hour.
_ROUTES_CACHE = TimedCache(config.ROUTING_CACHE_TTL_S)


def to_coords(point) -> tuple[float, float]:
    """Read the coordinates of a point.

    Args:
        point: A ``Location`` or a ``(lat, lon)`` tuple.

    Returns:
        ``(lat, lon)`` as floats.
    """
    if isinstance(point, Location):
        return (point.lat, point.lon)
    lat, lon = point
    return (float(lat), float(lon))


def haversine_km(a, b) -> float:
    """Straight-line distance between two points in km (on the curved surface of the earth).

    Args:
        a: First point (``Location`` or ``(lat, lon)``).
        b: Second point.

    Returns:
        The distance in kilometres.
    """
    lat1, lon1 = to_coords(a)
    lat2, lon2 = to_coords(b)
    # Haversine formula: the distance between two points on a sphere.
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    h = math.sin(dlat / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(h))


def estimate_drive(origin, destination) -> tuple[float, float]:
    """Estimated drive: straight line x road factor at an average city speed.

    Args:
        origin: Start point (``Location`` or ``(lat, lon)``).
        destination: End point.

    Returns:
        ``(km, minutes)``.
    """
    km = haversine_km(origin, destination) * config.ROAD_FACTOR
    minutes = km / config.AVG_CITY_SPEED_KMH * 60
    return (km, minutes)


def is_estimate() -> bool:
    """Check whether driving times are only estimated.

    Returns:
        True if no routing API key is set.
    """
    return config.ROUTING_API_KEY == ""


def get_drives(origin, destinations: list) -> list[tuple[float, float]]:
    """Drives from ``origin`` to every destination, e.g. to all garages.

    AI citation: written with Claude Opus 5.5 on 2026-12-02.

    With an API key, all destinations are asked in one request. Every drive the
    API cannot answer is estimated instead, so the result always has one
    entry per destination.

    Args:
        origin: Start point (``Location`` or ``(lat, lon)``).
        destinations: The end points, in any order.

    Returns:
        One ``(km, minutes)`` per destination, in the same order.
    """
    start = to_coords(origin)
    targets = []
    for destination in destinations:
        targets.append(to_coords(destination))

    real_drives = None
    if not is_estimate():
        real_drives = _ask_openrouteservice(start, targets)

    drives = []
    for i in range(len(targets)):
        if real_drives is not None and real_drives[i] is not None:
            drives.append(real_drives[i])
        else:
            drives.append(estimate_drive(start, targets[i]))
    return drives


def _ask_openrouteservice(start: tuple, targets: list) -> list | None:
    """Ask the OpenRouteService matrix API: one start, many destinations.

    AI citation: written with Claude Opus 5.5 on 2026-12-02.

    Args:
        start: ``(lat, lon)`` of the start.
        targets: ``(lat, lon)`` of every destination.

    Returns:
        One ``(km, minutes)`` per destination (``None`` where no route was
        found), or ``None`` if the request failed.
    """
    key = (start, tuple(targets))  # tuples can be used as dictionary keys, lists cannot
    cached = _ROUTES_CACHE.get(key)
    if cached is not None:
        return cached

    # ORS wants [lon, lat] - the other way round than we write it.
    locations = [[start[1], start[0]]]
    for lat, lon in targets:
        locations.append([lon, lat])
    body = {
        "locations": locations,
        "sources": [0],  # the first location is the start ...
        "destinations": list(range(1, len(locations))),  # ... all others are destinations
        "metrics": ["distance", "duration"],
        "units": "km",
    }
    data = post_json(config.OPENROUTESERVICE_MATRIX_URL, body, headers={"Authorization": config.ROUTING_API_KEY})
    if not data or "distances" not in data or "durations" not in data:
        logger.warning("No answer from OpenRouteService, estimating the driving times")
        return None

    # The answer has one row per start; we only have one start, so we take row 0.
    distances = data["distances"][0]
    durations = data["durations"][0]
    if len(distances) != len(targets) or len(durations) != len(targets):
        logger.warning("Unexpected answer from OpenRouteService, estimating the driving times")
        return None
    drives = []
    for i in range(len(targets)):
        if distances[i] is None or durations[i] is None:
            drives.append(None)  # no route found to this destination
        else:
            drives.append((float(distances[i]), float(durations[i]) / 60))  # seconds -> minutes
    _ROUTES_CACHE.put(key, drives)
    return drives


def get_walking_time(origin, destination) -> int:
    """Estimated walking time in whole minutes, rounded up (e.g. garage -> destination).

    Straight-line distance x ``WALKING_DETOUR_FACTOR`` at ``WALKING_SPEED_KMH`` (config).

    Args:
        origin: Start point (``Location`` or ``(lat, lon)``).
        destination: End point.

    Returns:
        The walking time in minutes.
    """
    minutes = haversine_km(origin, destination) * config.WALKING_DETOUR_FACTOR / config.WALKING_SPEED_KMH * 60
    return math.ceil(minutes)


def geocode(address: str) -> Location | None:
    """Convert an address or place name into a ``Location``.

    Uses OpenStreetMap Nominatim (see ``src/data/geocoding.py``); coordinates
    like ``"47.3769,8.5417"`` are read directly.

    Args:
        address: Free text, e.g. "Bahnhofstrasse 1, Zürich".

    Returns:
        The location, or ``None`` if the address was not found.
    """
    coords = find_coordinates(address)
    if coords is None:
        return None
    return Location(coords[0], coords[1], name=address)
