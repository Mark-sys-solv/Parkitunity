"""Build the table the model learns from: one row per garage per 15 minutes.

AI use: written with Claude (Anthropic), following the group's document
"Parkitunity: The Machine Learning Pattern" (FCS Assignments 10 and 11); later
changes are marked "AI citation" below.

Columns: ``time`` (Zurich time), ``garage``, ``capacity``, ``free``. On top come

- the target ``free_in_1h``: free spaces in the same garage 1 hour later, and
- the features: only things that are known at ``time`` (no future values!).

Training and prediction both use ``add_features``, so a feature always means
the same thing.
"""

from datetime import date, timedelta

import pandas as pd

from src.config import FEATURE_FREQ_MIN, FORECAST_HORIZON_MIN, ZURICH_TZ

FREQ = f"{FEATURE_FREQ_MIN}min"

TARGET = "free_in_1h"
FEATURES = ["free", "hour", "weekday", "garage_id", "capacity"]
HOLIDAY_FEATURES = ["is_holiday"]  # optional (python -m src.ml.train --holiday)

# Human-readable names for the report and the video.
FEATURE_LABELS = {
    "free": "Free spaces now",
    "hour": "Hour of day",
    "weekday": "Weekday",
    "garage_id": "Garage",
    "capacity": "Capacity",
    "is_holiday": "Public holiday",
}


def target_column(horizon_min: int) -> str:
    """Name of the target column for a forecast horizon.

    Args:
        horizon_min: Minutes ahead, e.g. 60 or 180.

    Returns:
        ``free_in_1h`` for 60 minutes, otherwise e.g. ``free_in_180min``.
    """
    if horizon_min == FORECAST_HORIZON_MIN:
        return TARGET
    return f"free_in_{horizon_min}min"


def build_table(history: pd.DataFrame, extra_horizons_min: list[int] | None = None) -> pd.DataFrame:
    """Turn raw measurements into one row per garage per 15 minutes, plus the target.

    Args:
        history: Output of ``database.load_history`` (columns ``timestamp``,
            ``garage_id``, ``free_spots``, ``capacity``).
        extra_horizons_min: Further targets to add, e.g. ``[180]`` adds
            ``free_in_180min`` (free spaces 3 hours later). Used for the
            extra models for later arrivals.

    Returns:
        DataFrame with ``time``, ``garage``, ``capacity``, ``free``,
        ``free_in_1h`` and one column per extra horizon. Slots without a
        measurement are NaN.
    """
    # AI citation: the extra horizons were added with Claude Code (Anthropic) on 2026-11-28.
    horizons = [FORECAST_HORIZON_MIN]
    if extra_horizons_min:
        horizons = horizons + list(extra_horizons_min)

    parts = []
    for garage, rows in history.groupby("garage_id"):
        # The last measurement in every 15-minute slot. Empty slots stay as NaN rows, so
        # "4 rows later" is always exactly 1 hour later, even next to a data gap. (Basel's
        # history has one value per hour, so only every 4th slot is filled there.)
        slots = rows.set_index("timestamp")  # the time becomes the row label
        slots = slots[["free_spots", "capacity"]].astype(float)
        slots = slots.resample(FREQ).last()  # one row per 15 minutes: the last value in it
        part = pd.DataFrame({
            "time": slots.index.tz_convert(ZURICH_TZ),
            "garage": garage,
            "capacity": slots["capacity"].ffill().bfill().to_numpy(),  # fill gaps with the neighbouring value
            "free": slots["free_spots"].to_numpy(),
        })
        parts.append(part)

    if not parts:  # no data at all: an empty table with the right columns
        columns = ["time", "garage", "capacity", "free"]
        for horizon in horizons:
            columns.append(target_column(horizon))
        return pd.DataFrame(columns=columns)

    table = pd.concat(parts, ignore_index=True).sort_values(["garage", "time"]).reset_index(drop=True)
    # Target: free spaces 1 hour (or the extra horizon) later in the same garage.
    # Shifting by rows is exact because the grid has a row for every 15 minutes, even in gaps.
    for horizon in horizons:
        rows_ahead = horizon // FEATURE_FREQ_MIN  # e.g. 60 min = 4 rows of 15 minutes
        table[target_column(horizon)] = table.groupby("garage")["free"].shift(-rows_ahead)
    return table


def add_features(table: pd.DataFrame, garages: list[str], city: str = "zurich") -> pd.DataFrame:
    """Add the feature columns to a table with ``time``, ``garage``, ``capacity`` and ``free``.

    The new columns are ``hour``, ``weekday`` (0 = Monday), ``garage_id`` (a
    number) and ``is_holiday`` (0 or 1). ``free`` and ``capacity`` are features
    as they are.

    Args:
        table: Output of ``build_table`` (or one row in the same format).
        garages: All garage names; the position in this list is the ``garage_id`` number.
        city: Key of the city (for its public holidays), e.g. "zurich" or "basel".

    Returns:
        A copy of the table with the feature columns added.
    """
    table = table.copy()
    table["hour"] = table["time"].dt.hour
    table["weekday"] = table["time"].dt.day_of_week  # 0 = Monday

    # The model needs numbers, not names: garage -> its position in the list.
    garage_numbers = {}
    for number, name in enumerate(garages):
        garage_numbers[name] = number
    table["garage_id"] = table["garage"].map(garage_numbers)

    holidays = city_holidays(city, table["time"].dt.year.unique())
    table["is_holiday"] = table["time"].dt.date.isin(holidays).astype(int)  # True/False -> 1/0
    return table


def easter_sunday(year: int) -> date:
    """Date of Easter Sunday in the Gregorian calendar.

    Uses the well-known "anonymous Gregorian algorithm" (Meeus/Jones/Butcher):
    only integer arithmetic, valid for all years after 1583.

    Args:
        year: e.g. 2026.

    Returns:
        The date of Easter Sunday in that year.
    """
    a = year % 19
    b = year // 100
    c = year % 100
    d = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i = c // 4
    k = c % 4
    weekday_shift = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * weekday_shift) // 451
    month = (h + weekday_shift - 7 * m + 114) // 31
    day = (h + weekday_shift - 7 * m + 114) % 31 + 1
    return date(year, month, day)


def zurich_holidays(years) -> set[date]:
    """Public holidays in the canton of Zurich in the given years, plus Berchtoldstag (2 January).

    Berchtoldstag is not an official cantonal holiday, but most businesses in
    Zurich are closed, so it behaves like one for parking demand.

    Args:
        years: A list (or other collection) of years, e.g. ``[2025, 2026]``.

    Returns:
        The holidays as a set of dates.
    """
    days = set()
    for year in years:
        year = int(year)
        # Fixed dates: New Year, Berchtoldstag, Labour Day, National Day, Christmas, St Stephen.
        for month, day in [(1, 1), (1, 2), (5, 1), (8, 1), (12, 25), (12, 26)]:
            days.add(date(year, month, day))
        # Movable holidays: a fixed number of days after Easter Sunday
        # (Good Friday -2, Easter Monday +1, Ascension +39, Whit Monday +50).
        easter = easter_sunday(year)
        for offset in [-2, 1, 39, 50]:
            days.add(easter + timedelta(days=offset))
    return days


def basel_holidays(years) -> set[date]:
    """Public holidays in the canton of Basel-Stadt in the given years.

    The same days as ``zurich_holidays`` without Berchtoldstag: 2 January is a
    normal working day in Basel.

    Args:
        years: A list (or other collection) of years.

    Returns:
        The holidays as a set of dates.
    """
    days = zurich_holidays(years)
    for year in years:
        days.discard(date(int(year), 1, 2))
    return days


def city_holidays(city: str, years) -> set[date]:
    """Public holidays of a city: Basel's own calendar, Zurich's for every other city.

    Args:
        city: City key, e.g. "basel".
        years: A list (or other collection) of years.

    Returns:
        The holidays as a set of dates.
    """
    if city == "basel":
        return basel_holidays(years)
    return zurich_holidays(years)
