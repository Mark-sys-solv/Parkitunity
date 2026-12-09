"""All cities in one place: the description of every city and the parking data of one city.

AI use: written with the help of Claude Code Opus 5.5 (Anthropic) on 2026-12-03.

Usage::

    from src.data.cities import registry

    registry.load_city("basel")      # standard table (see base.COLUMNS) of one city
    registry.get_source("basel")     # description: name, licence, centre, ...

Every city is asked at most once per ``CITY_CACHE_TTL_S`` seconds. If a
city's API fails (or its adapter has a bug), that city simply has no rows;
the app keeps running.

is the one place the app goes for city data: it maps each city key 
to its adapter, and load_city() fetches that city's standard 
garage table and caches it, returning an empty table if the API fails.

"""

import logging

import pandas as pd

from src import config
from src.data.cities import basel, bern, geneva, st_gallen, winterthur, zurich
from src.data.cities.base import CitySource, empty_table
from src.data.http_utils import TimedCache

logger = logging.getLogger(__name__)

# City key -> adapter module. The order is the order of the city selector.
ADAPTERS = {
    zurich.SOURCE.key: zurich,
    basel.SOURCE.key: basel,
    bern.SOURCE.key: bern,
    geneva.SOURCE.key: geneva,
    st_gallen.SOURCE.key: st_gallen,
    winterthur.SOURCE.key: winterthur,
}

_CACHE = TimedCache(config.CITY_CACHE_TTL_S)


def get_source(city: str) -> CitySource:
    """Description of one city, e.g. ``get_source("basel").center``.

    Args:
        city: City key, e.g. "basel".

    Returns:
        The ``CitySource`` of the city.

    Raises:
        KeyError: If the city key is unknown.
    """
    return ADAPTERS[city].SOURCE


def load_city(city: str) -> pd.DataFrame:
    """Standard table of one city (cached for ``CITY_CACHE_TTL_S`` seconds).

    Args:
        city: City key, e.g. "basel".

    Returns:
        A copy of the standard table; empty if the city is unknown, has no live
        data or its API fails.
    """
    if city not in ADAPTERS:
        logger.error("Unknown city %r (known: %s)", city, list(ADAPTERS))
        return empty_table()
    cached = _CACHE.get(city)
    if cached is not None:
        return cached.copy()  # a copy, so the caller cannot change the cached table

    adapter = ADAPTERS[city]
    try:
        table = adapter.fetch()
    except Exception:  # a bug in one adapter must not break the app or the other cities
        logger.exception("%s: loading the parking data from %s failed", adapter.SOURCE.name, adapter.SOURCE.url)
        table = empty_table()
    # Also an empty table is remembered: a failing API is asked again only after the cache time.
    _CACHE.put(city, table)
    return table.copy()


def clear_cache() -> None:
    """Forget all loaded data (used by the tests)."""
    _CACHE.clear()
