"""Build the table of all garages that could be used for a trip.

AI use: written with the help of Claude Code Opus 5.5 (Anthropic).
we defined the ranking rules ourselves (distance, free spaces, price, car vs. public transport). 
Claude helped us implement and test them.

For every garage of the city: drive there, forecast at arrival, walk to the
destination and price. ``parking_score.rank_garages`` then sorts this table.
The trip time is either the departure or the time the user wants to be at the
destination (``arrive_by``).
"""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd

from src import config
from src.data import garages as garage_data
from src.data import routing
from src.ml.predict import predict_free
from src.models import Location

COLUMNS = [
    "garage_id", "name", "lat", "lon", "capacity", "free_now", "drive_min", "drive_km",
    "walk_min", "price_per_hour", "arrival_time", "free_at_arrival",
]


def build_candidates(start: Location | None, ziel: Location, trip_time: datetime | None = None,
                     city: str = config.DEFAULT_CITY, arrive_by: bool = False) -> pd.DataFrame:
    """One row per garage with everything the ranking needs.

    Every garage gets its own arrival time (departure + its driving time), and
    the forecast is made for exactly that time. With ``arrive_by`` the driver
    must reach the garage earlier, by the walk to the destination.

    Args:
        start: Where the trip starts. ``None``: unknown, driving takes 0 minutes.
        ziel: Where the driver wants to go ("Ziel" is German for destination).
        trip_time: When the trip starts (naive = Zurich time). ``None``: now.
        city: Whose garages, e.g. "basel" (see ``src/data/cities/registry.py``). Default: Zurich.
        arrive_by: True if ``trip_time`` is when the driver wants to be at the destination.

    Returns:
        DataFrame with the columns ``COLUMNS``. ``free_now`` comes from the
        live API, ``free_at_arrival`` from ``predict_free``. ``price_per_hour``
        is NaN if no price is known (see ``src/data/prices.py``).
    """
    tz = ZoneInfo(config.ZURICH_TZ)
    if trip_time is None:
        trip_time = datetime.now(tz)
    elif trip_time.tzinfo is None:
        trip_time = trip_time.replace(tzinfo=tz)

    garages = garage_data.fetch_garages(city)
    # All drives at once: with OpenRouteService this is one request instead of one per garage.
    locations = []
    for garage in garages:
        locations.append(garage.location)
    if start is not None:
        drives = routing.get_drives(start, locations)  # one (km, minutes) per garage
    else:
        drives = [(0.0, 0.0)] * len(garages)  # unknown start: driving takes 0 minutes

    rows = []
    for i in range(len(garages)):
        garage = garages[i]
        drive_km, drive_min = drives[i]
        walk_min = routing.get_walking_time(garage.location, ziel)
        if arrive_by:
            # To be at the destination on time, the driver must park before it by the walking time.
            arrival_time = trip_time - timedelta(minutes=walk_min)
        else:
            arrival_time = trip_time + timedelta(minutes=drive_min)  # different for every garage
        rows.append({
            "garage_id": garage.id,
            "name": garage.name,
            "lat": garage.location.lat,
            "lon": garage.location.lon,
            "capacity": garage.capacity,
            "free_now": garage.free_spots,
            "drive_min": drive_min,
            "drive_km": drive_km,
            "walk_min": walk_min,
            "price_per_hour": garage.hourly_rate_chf,
            "arrival_time": arrival_time,
            "free_at_arrival": predict_free(garage.id, arrival_time)[0],
        })
    table = pd.DataFrame(rows, columns=COLUMNS)
    table["price_per_hour"] = table["price_per_hour"].astype(float)  # None -> NaN
    return table
