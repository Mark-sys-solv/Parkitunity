"""Public transport connections via transport.opendata.ch.

AI use: the transit API first was set up manually (as in Assignment 6) but as the application
got more complex Claude Code implemented get_json into the file and rewrote the file 
tailored and it to the application

API docs: https://transport.opendata.ch/docs.html
"""

import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from src.config import TRANSIT_API_URL, TRANSIT_CACHE_TTL_S, ZURICH_TZ
from src.data.http_utils import TimedCache, get_json
from src.models import Location

logger = logging.getLogger(__name__)

_TZ = ZoneInfo(ZURICH_TZ)
_MAX_CONNECTIONS = 4  # the next few departures: enough to find the earliest arrival
_CONNECTIONS_CACHE = TimedCache(TRANSIT_CACHE_TTL_S)  # same question within 5 minutes: no new request


def get_transit_options(origin, destination, departure_time: datetime | None = None,
                        arrive_by: bool = False) -> dict | None:
    """Return the best public transport connection for a trip.

    "Best" means the earliest arrival among the next few connections departing
    at or after ``departure_time``. With ``arrive_by=True`` the time is the
    latest arrival instead, and "best" means the latest departure among the
    connections that arrive in time. Identical requests within
    ``TRANSIT_CACHE_TTL_S`` seconds are served from an in-memory cache.

    Args:
        origin: Address or station name (str), (lat, lon) tuple or ``Location``.
        destination: Same as ``origin``.
        departure_time: Earliest departure (or latest arrival, see ``arrive_by``).
            Naive datetimes are interpreted as Zurich local time. Defaults to now.
        arrive_by: True if ``departure_time`` is the time the user wants to arrive.

    Returns:
        ``{"duration_min": float, "transfers": int, "departure": datetime,
        "arrival": datetime, "sections": list[dict]}`` – see ``parse_section``
        for the section format. ``None`` if no connection was found or the
        API failed.
    """
    if departure_time is None:
        departure_time = datetime.now(_TZ)
    when = _to_zurich(departure_time).replace(second=0, microsecond=0)
    origin_text, destination_text = _format_place(origin), _format_place(destination)

    key = (origin_text, destination_text, when, arrive_by)
    cached = _CONNECTIONS_CACHE.get(key)
    if cached is not None:
        return cached
    best = _fetch_best_connection(origin_text, destination_text, when, arrive_by)
    if best is not None:  # do not remember failures, so the next call asks again
        _CONNECTIONS_CACHE.put(key, best)
    return best


def _fetch_best_connection(origin: str, destination: str, when: datetime, arrive_by: bool = False) -> dict | None:
    """Query the API and pick the connection with the earliest arrival.

    Args:
        origin: Start as the API expects it (see ``_format_place``).
        destination: Destination in the same format.
        when: Earliest departure, Zurich time (or latest arrival if ``arrive_by``).
        arrive_by: True: pick the connection that leaves last but still arrives by ``when``.

    Returns:
        The best connection (see ``parse_connection``), or None.
    """
    params = {
        "from": origin,
        "to": destination,
        "date": when.strftime("%Y-%m-%d"),
        "time": when.strftime("%H:%M"),
        "limit": _MAX_CONNECTIONS,
    }
    # AI citation: arrival time added with Claude Code (Anthropic) on 2026-12-09.
    if arrive_by:
        params["isArrivalTime"] = 1  # the API then looks for connections that arrive by this time
    data = get_json(TRANSIT_API_URL, params=params)
    if not isinstance(data, dict) or not data.get("connections"):
        logger.warning("No transit connection found from %r to %r at %s", origin, destination, when)
        return None
    best = None
    for raw_connection in data["connections"]:
        connection = parse_connection(raw_connection)
        if connection is None:
            continue  # malformed, skip it
        if arrive_by:
            if connection["arrival"] > when:
                continue  # arrives too late
            if best is None or connection["departure"] > best["departure"]:
                best = connection  # leaves later, so less time is lost
        elif best is None or connection["arrival"] < best["arrival"]:
            best = connection
    return best


def parse_connection(conn: dict) -> dict | None:
    """Convert one API connection into our result format.

    Args:
        conn: One entry of ``connections`` in the API answer.

    Returns:
        The connection (see ``get_transit_options``), or ``None`` if it is malformed.
    """
    try:
        departure = _parse_ts(conn["from"]["departure"])
        arrival = _parse_ts(conn["to"]["arrival"])
        if conn.get("duration"):
            duration = parse_duration(conn["duration"])
        else:
            duration = (arrival - departure).total_seconds() / 60
        transfers = conn.get("transfers") or 0  # missing = 0
        sections = []
        for section in conn.get("sections") or []:  # "or []": no sections = empty list
            sections.append(parse_section(section))
        return {
            "duration_min": duration,
            "transfers": int(transfers),
            "departure": departure,
            "arrival": arrival,
            "sections": sections,
        }
    except (KeyError, TypeError, ValueError) as error:
        logger.warning("Skipping malformed connection: %s", error)
        return None


def parse_section(section: dict) -> dict:
    """Summarise one leg of a connection.

    Args:
        section: One entry of ``sections`` in an API connection.

    Returns:
        ``{"mode": "walk" | "transit", "line": str | None, "from": str,
        "to": str, "departure": datetime, "arrival": datetime,
        "duration_min": float, "summary": str}``, e.g. summary
        ``"S19 Zürich Oerlikon → Zürich HB (5 min)"``.
    """
    departure = _parse_ts(section["departure"]["departure"])
    arrival = _parse_ts(section["arrival"]["arrival"])
    duration = round((arrival - departure).total_seconds() / 60, 1)
    from_name = section["departure"]["station"]["name"]
    to_name = section["arrival"]["station"]["name"]

    journey = section.get("journey")  # missing for walking parts
    if journey:
        mode = "transit"
        # e.g. category "S" + number "19" = line "S19"
        line = (journey.get("category") or "") + (journey.get("number") or "")
        if line == "":
            line = None
            label = "Transit"
        else:
            label = line
    else:
        mode = "walk"
        line = None
        label = "Walk"

    return {
        "mode": mode,
        "line": line,
        "from": from_name,
        "to": to_name,
        "departure": departure,
        "arrival": arrival,
        "duration_min": duration,
        "summary": f"{label} {from_name} → {to_name} ({duration:.0f} min)",
    }


def parse_duration(duration: str) -> float:
    """Convert an API duration like ``"00d00:23:00"`` to minutes.

    Args:
        duration: Days, then hours:minutes:seconds, e.g. "00d00:23:00".

    Returns:
        The duration in minutes, e.g. 23.0.
    """
    days, clock = duration.split("d")  # "00", "00:23:00"
    hours, minutes, seconds = clock.split(":")
    return int(days) * 1440 + int(hours) * 60 + int(minutes) + int(seconds) / 60


def _format_place(place) -> str:
    """Turn a place into the string the API expects (coordinates as "lat,lon")."""
    if isinstance(place, Location):
        return f"{place.lat},{place.lon}"
    if isinstance(place, tuple):
        lat, lon = place
        return f"{float(lat)},{float(lon)}"
    return place.strip()


def _parse_ts(value: str) -> datetime:
    """Parse API timestamps like ``"2026-11-20T14:02:00+0100"``."""
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%S%z")


def _to_zurich(dt: datetime) -> datetime:
    """Interpret naive datetimes as Zurich time; convert aware ones to it."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=_TZ)
    return dt.astimezone(_TZ)
