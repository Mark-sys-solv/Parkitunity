"""Shared data types that the modules pass to each other.

AI use: This file was created with the help of Claude Code (Anthropic).
AI was used to define and structure shared data types, ensuring
consistent data exchange between the different modules.

- ``Location`` and ``Garage`` are dataclasses: small classes that only hold
  values. ``@dataclass`` writes the ``__init__`` method for us, so
  ``Location(47.37, 8.54)`` simply stores lat and lon.
- ``CarOption``, ``TransitOption`` and ``ModeComparison`` are normal
  dictionaries. The ``TypedDict`` classes only describe which keys such a
  dictionary has (for the reader and the editor); at runtime they are plain dicts.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import TypedDict


@dataclass(frozen=True)  # frozen: the values cannot be changed after creation
class Location:
    """A geographic point, optionally with a human-readable name.

    Attributes:
        lat: Latitude in degrees (WGS84), e.g. 47.37.
        lon: Longitude in degrees (WGS84), e.g. 8.54.
        name: Text shown to the user, e.g. the address that was found ("" if none).
    """

    lat: float
    lon: float
    name: str = ""


@dataclass
class Garage:
    """A parking garage and its (last known) occupancy.

    Attributes:
        id: Stable id of the source, e.g. "zuerichparkhausurania".
        name: Name as the source writes it.
        location: Position of the garage.
        capacity: Total number of spaces.
        free_spots: Free spaces at ``updated_at`` (None if unknown).
        hourly_rate_chf: Price of the first hour in CHF (None if unknown).
        updated_at: Time of the measurement, timezone-aware (None if unknown).
    """

    id: str
    name: str
    location: Location
    capacity: int
    free_spots: int | None = None
    hourly_rate_chf: float | None = None
    updated_at: datetime | None = None


class CarOption(TypedDict):
    """Car part of ``compare_modes``; the keys are explained next to each field.

    All numbers are ``None`` if ``available`` is False.
    """

    available: bool  # False: there is no garage in the ranking
    total_min: int | None  # drive + walk, one way
    cost_chf: float | None  # parking costs: hourly rate x length of stay
    garage: dict | None  # the recommended garage: row 1 of the ranking


class TransitOption(TypedDict):
    """Public transport part of ``compare_modes``; the keys are explained next to each field.

    All numbers are ``None`` if ``available`` is False.
    """

    available: bool  # False: API down or no connection found
    total_min: int | None  # waiting for the first departure + travel time, one way
    wait_min: int | None
    transfers: int | None  # no price: the app compares only the travel time


class ModeComparison(TypedDict):
    """Result of ``recommendation.mode_compare.compare_modes``: both options and the faster one."""

    car: CarOption
    transit: TransitOption
    recommendation: str | None  # "car", "transit", or None (tie or an option is missing)
