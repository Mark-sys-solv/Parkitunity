"""Compare driving + parking with public transport for one trip.

AI use: written with the help of Claude Opus 5.5 (Anthropic).

- Car: rank 1 of the ranking; time = drive + walk,
  costs = 2 x drive_km x costs per km + hourly rate x length of stay.
- Public transport: the next connection; time = waiting + travel time.
  There is no ticket price: a good estimate would depend on zones, Halbtax, GA, …
- Decision: only the travel time counts, the faster option is recommended.

Everything except ``transit_option`` (asks the API) is pure calculation.
"""

from datetime import datetime

import pandas as pd

from src import config
from src.data import transit_api
from src.models import CarOption, Location, ModeComparison, TransitOption

# Result when there is no public transport connection (or the API is down).
NO_TRANSIT = {"available": False, "total_min": None, "wait_min": None, "transfers": None}


def car_option(best: dict | None, parking_hours: float) -> CarOption:
    """Time and costs for driving to the recommended garage.

    Args:
        best: Rank 1 of the ranking as dict, or None if there is no garage.
        parking_hours: Length of stay in hours.

    Returns:
        The car option: travel time one way (drive + walk) and costs there and
        back (km costs + parking fee). A garage without a known price is counted
        with ``ASSUMED_RATE_IF_UNKNOWN_CHF_PER_H``.
    """
    if best is None:
        return {"available": False, "total_min": None, "cost_chf": None, "garage": None}
    rate = best["price_per_hour"]
    if pd.isna(rate):
        rate = config.ASSUMED_RATE_IF_UNKNOWN_CHF_PER_H
    cost = 2 * best["drive_km"] * config.COST_PER_KM_CHF + rate * parking_hours
    return {
        "available": True,
        "total_min": round(best["drive_min"] + best["walk_min"]),
        "cost_chf": round(cost, 2),
        "garage": best,
    }


def transit_option(origin: Location, destination: Location, departure: datetime) -> TransitOption:
    """Next public transport connection departing at or after ``departure``.

    Args:
        origin: Start of the trip.
        destination: Destination of the trip.
        departure: Planned departure (timezone-aware).

    Returns:
        The transit option: waiting + travel time, waiting time and transfers;
        ``NO_TRANSIT`` if the API fails or finds no connection.
    """
    connection = transit_api.get_transit_options(origin, destination, departure)
    if connection is None:
        return NO_TRANSIT
    # The API is asked with the time rounded down to the minute, so a departure can lie a few
    # seconds before ``departure``: the waiting time is never negative.
    wait = max(0.0, (connection["departure"] - departure).total_seconds() / 60)
    # From the planned departure to the arrival (waiting included), but never less than the ride itself.
    total = max(connection["duration_min"], (connection["arrival"] - departure).total_seconds() / 60)
    return {
        "available": True,
        "total_min": round(total),
        "wait_min": round(wait),
        "transfers": connection["transfers"],
    }


def decide(car: CarOption, transit: TransitOption) -> str | None:
    """Pick the faster mode.

    Args:
        car: Output of ``car_option``.
        transit: Output of ``transit_option``.

    Returns:
        "car", "transit", or ``None`` if both take the same time or one is missing.
    """
    if not car["available"] or not transit["available"]:
        return None
    if car["total_min"] < transit["total_min"]:
        return "car"
    if transit["total_min"] < car["total_min"]:
        return "transit"
    return None  # both take the same time


def compare_modes(best: dict | None, transit: TransitOption, parking_hours: float) -> ModeComparison:
    """Compare car and public transport.

    Args:
        best: Rank 1 of the ranking (``parking_score.best_garage``), None = no garage.
        transit: Output of ``transit_option``.
        parking_hours: Length of stay in hours (for the car costs).

    Returns:
        ``{"car": ..., "transit": ..., "recommendation": "car" | "transit" | None}``.
    """
    car = car_option(best, parking_hours)
    return {"car": car, "transit": transit, "recommendation": decide(car, transit)}


def savings(comparison: ModeComparison) -> dict | None:
    """How much time the recommended mode saves compared to the other one.

    Args:
        comparison: Output of ``compare_modes``.

    Returns:
        ``minutes`` and ``percent`` (time saved / longer travel time),
        or ``None`` without a recommendation.
    """
    winner = comparison["recommendation"]
    if winner is None:
        return None
    best = comparison[winner]
    if winner == "car":
        other = comparison["transit"]
    else:
        other = comparison["car"]
    minutes = other["total_min"] - best["total_min"]
    percent = round(minutes / other["total_min"] * 100)  # the other option is the slower one, so never 0
    return {"minutes": minutes, "percent": percent}
