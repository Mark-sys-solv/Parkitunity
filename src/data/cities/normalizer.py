"""Turn the garages of one city into the standard table (``base.COLUMNS``).

AI use: written with th help of Claude Code Opus 5.5 (Anthropic) on 2026-12-03.

The adapters only rename the fields of their source (e.g. "frei" -> "available_spaces")
and give the result to ``normalize``. All cleaning happens here, the same way for
every city:

1. Numbers become real numbers; text that is not a number becomes NaN.
2. Impossible values become NaN: negative counts, a capacity of 0.
3. A missing count is calculated if the other two are known (free + occupied = total).
4. More free spaces than the capacity are cut to the capacity.
5. Coordinates outside Switzerland are checked: swapped latitude/longitude is
   repaired, anything else becomes NaN.
6. Times become timezone-aware UTC (a time without time zone counts as UTC).
7. Outdated garages (last update older than ``MAX_DATA_AGE_MIN``, or no time at all)
   keep their name and place, but their counts become NaN: an old number must not
   look like live data. Missing data never becomes 0.
8. The occupancy rate is calculated only when occupied and total are both known.
9. Duplicates (the same garage id twice) are removed; the newest row is kept.

Reading the pandas code: a comparison like ``table["total_spaces"] == 0`` gives one
True/False per row (a "mask"), and ``table[mask]`` keeps only the rows with True.
Masks are combined with ``&`` (and), ``|`` (or) and ``~`` (not), e.g. ``~inside & ~swapped``
means "neither inside Switzerland nor swapped".
"""

import logging

import numpy as np
import pandas as pd

from src import config
from src.data.cities.base import COLUMNS, NUMBER_COLUMNS, CitySource, empty_table

logger = logging.getLogger(__name__)

COUNT_COLUMNS = ["available_spaces", "total_spaces", "occupied_spaces"]
STATUS_VALUES = ["open", "closed"]


def _now() -> pd.Timestamp:
    """Current time in UTC (a separate function, so tests can fake the time)."""
    return pd.Timestamp.now(tz="UTC")


def normalize(records: list[dict], source: CitySource, url: str | None = None) -> pd.DataFrame:
    """Build the standard table from the garages of one city.

    Args:
        records: One dict per garage with some of the keys of ``COLUMNS``
            (``garage_id`` is required). Missing keys stay empty.
        source: The city the garages belong to.
        url: Value of the column ``source``; default: ``source.url``.

    Returns:
        DataFrame with exactly the columns ``COLUMNS``, sorted by name.
    """
    if not records:
        return empty_table()
    table = pd.DataFrame(records)
    for column in COLUMNS:
        if column not in table.columns:
            table[column] = None
    table["city"] = source.key
    table["source"] = url or source.url

    table = _clean_ids_and_names(table, source)
    table = _clean_numbers(table, source)
    table = _clean_coordinates(table, source)
    table["status"] = table["status"].where(table["status"].isin(STATUS_VALUES), None)
    table["last_updated"] = pd.to_datetime(table["last_updated"], utc=True, errors="coerce", format="mixed")
    table = _hide_outdated_counts(table, source)

    # Occupancy rate only when both numbers are known (and the capacity is not 0).
    table["occupancy_rate"] = table["occupied_spaces"] / table["total_spaces"]

    table = _remove_duplicates(table, source)
    return table[COLUMNS].sort_values("garage_name").reset_index(drop=True)


def _clean_ids_and_names(table: pd.DataFrame, source: CitySource) -> pd.DataFrame:
    """Ids as text; rows without id are dropped; a missing name becomes the id.

    Args:
        table: The table being cleaned.
        source: The city, for the log messages.

    Returns:
        The cleaned table.
    """
    table["garage_id"] = table["garage_id"].astype("string").str.strip()
    without_id = table["garage_id"].isna() | (table["garage_id"] == "")
    if without_id.any():
        logger.warning("%s: %d garage(s) without id skipped", source.name, int(without_id.sum()))
        table = table[~without_id].copy()
    table["garage_id"] = table["garage_id"].astype(str)
    names = table["garage_name"].astype("string").str.strip()
    names = names.where(names.notna() & (names != ""), table["garage_id"])
    table["garage_name"] = names.astype(str)
    return table


def _clean_numbers(table: pd.DataFrame, source: CitySource) -> pd.DataFrame:
    """Steps 1-4 of the list at the top of the file.

    Args:
        table: The table being cleaned.
        source: The city, for the log messages.

    Returns:
        The cleaned table.
    """
    for column in NUMBER_COLUMNS:
        values = pd.to_numeric(table[column], errors="coerce")
        broken = values.isna() & table[column].notna()
        if broken.any():
            logger.warning("%s: %d value(s) in %s are not numbers and were set to NaN",
                           source.name, int(broken.sum()), column)
        table[column] = values.astype(float)

    _negative_to_nan(table, source)
    # A capacity of 0 means "unknown" in the feeds (e.g. Geneva), not "no spaces".
    table.loc[table["total_spaces"] == 0, "total_spaces"] = np.nan

    free = table["available_spaces"]
    total = table["total_spaces"]
    occupied = table["occupied_spaces"]
    # Calculate a missing count from the other two.
    table["available_spaces"] = free.fillna(total - occupied)
    table["occupied_spaces"] = occupied.fillna(total - free)
    table["total_spaces"] = total.fillna(free + occupied)

    # Some feeds report more free spaces than exist: cut to the capacity.
    too_many = table["available_spaces"] > table["total_spaces"]
    if too_many.any():
        names = list(table.loc[too_many, "garage_name"])
        logger.info("%s: more free spaces than capacity, cut to capacity: %s", source.name, names)
        table.loc[too_many, "available_spaces"] = table.loc[too_many, "total_spaces"]
        table.loc[too_many, "occupied_spaces"] = 0.0
    _negative_to_nan(table, source)  # e.g. "occupied" larger than the capacity gave a negative "free"
    return table


def _negative_to_nan(table: pd.DataFrame, source: CitySource) -> None:
    """Negative counts are impossible: they become NaN (changes ``table`` itself).

    Args:
        table: The table being cleaned.
        source: The city, for the log messages.
    """
    for column in COUNT_COLUMNS:
        negative = table[column] < 0
        if negative.any():
            logger.warning("%s: %d negative value(s) in %s set to NaN", source.name, int(negative.sum()), column)
            table.loc[negative, column] = np.nan


def _clean_coordinates(table: pd.DataFrame, source: CitySource) -> pd.DataFrame:
    """Step 5: coordinates must lie in Switzerland; swapped ones are repaired.

    Args:
        table: The table being cleaned.
        source: The city, for the log messages.

    Returns:
        The cleaned table.
    """
    lat_min, lat_max, lon_min, lon_max = config.SWITZERLAND_BOUNDS
    lat = table["latitude"]
    lon = table["longitude"]
    inside = lat.between(lat_min, lat_max) & lon.between(lon_min, lon_max)
    swapped = lon.between(lat_min, lat_max) & lat.between(lon_min, lon_max)
    if swapped.any():
        logger.warning("%s: latitude and longitude swapped for %d garage(s), repaired",
                       source.name, int(swapped.sum()))
        table.loc[swapped, ["latitude", "longitude"]] = table.loc[swapped, ["longitude", "latitude"]].to_numpy()
    wrong = ~inside & ~swapped & lat.notna() & lon.notna()
    if wrong.any():
        logger.warning("%s: coordinates outside Switzerland set to NaN for %s",
                       source.name, list(table.loc[wrong, "garage_name"]))
    missing = ~inside & ~swapped  # wrong or not given at all
    table.loc[missing, ["latitude", "longitude"]] = np.nan
    return table


def _hide_outdated_counts(table: pd.DataFrame, source: CitySource) -> pd.DataFrame:
    """Step 7: counts of garages without a recent update become NaN (never 0).

    Args:
        table: The table being cleaned (``last_updated`` already in UTC).
        source: The city, for the log messages.

    Returns:
        The cleaned table.
    """
    oldest_allowed = _now() - pd.Timedelta(minutes=config.MAX_DATA_AGE_MIN)
    outdated = table["last_updated"].isna() | (table["last_updated"] < oldest_allowed)
    if outdated.any():
        logger.info("%s: no current data (older than %d min or no time) for %s",
                    source.name, config.MAX_DATA_AGE_MIN, list(table.loc[outdated, "garage_name"]))
        table.loc[outdated, ["available_spaces", "occupied_spaces"]] = np.nan
    return table


def _remove_duplicates(table: pd.DataFrame, source: CitySource) -> pd.DataFrame:
    """Step 9: keep only the newest row of every garage id.

    Args:
        table: The table being cleaned.
        source: The city, for the log messages.

    Returns:
        The table with one row per garage id.
    """
    duplicated = table["garage_id"].duplicated(keep=False)
    if duplicated.any():
        logger.info("%s: duplicate garages removed (newest kept): %s",
                    source.name, sorted(set(table.loc[duplicated, "garage_id"])))
        # Newest last: rows without time come first, so a row with a time wins.
        table = table.sort_values("last_updated", na_position="first")
        table = table.drop_duplicates("garage_id", keep="last")
    return table
