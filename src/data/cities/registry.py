"""All cities in one place: load the parking data of one city or of all of them.

AI citation: written with Claude Code (Anthropic) on 2026-12-03.

Usage::

    from src.data.cities import registry

    registry.load_city("basel")      # standard table (see base.COLUMNS) of one city
    registry.load_cities()           # all live cities in one table
    registry.sources()               # descriptions: name, licence, centre, ...

Every city is asked at most once per ``CITY_CACHE_TTL_S`` seconds. If one
city's API fails (or its adapter has a bug), that city simply has no rows;
the other cities still load.

To add a city: write an adapter with ``SOURCE`` and ``fetch()`` (see basel.py)
and add it to ``ADAPTERS`` below.
"""

import logging

import pandas as pd

from src import config
from src.data.cities import basel, bern, geneva, st_gallen, winterthur, zurich
from src.data.cities.base import COLUMNS, LIVE, CitySource, empty_table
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


def sources() -> list[CitySource]:
    """Descriptions of all cities (live or not), in the order of ``ADAPTERS``."""
    result = []
    for adapter in ADAPTERS.values():
        result.append(adapter.SOURCE)
    return result


def get_source(city: str) -> CitySource:
    """Description of one city, e.g. ``get_source("basel").center``. Raises KeyError for an unknown key."""
    return ADAPTERS[city].SOURCE


def live_cities() -> list[str]:
    """Keys of the cities with live data, e.g. ["zurich", "basel", ...]."""
    keys = []
    for source in sources():
        if source.status == LIVE:
            keys.append(source.key)
    return keys


def load_city(city: str) -> pd.DataFrame:
    """Standard table of one city (cached). Empty if the city is unknown, not live or its API fails."""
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


def load_cities(cities: list[str] | None = None) -> pd.DataFrame:
    """Standard table of several cities (default: all live cities) in one table."""
    if cities is None:
        cities = live_cities()
    tables = []
    for city in cities:
        table = load_city(city)
        if not table.empty:
            tables.append(table)
    if not tables:
        return empty_table()
    return pd.concat(tables, ignore_index=True)[COLUMNS]


def clear_cache() -> None:
    """Forget all loaded data (used by the tests)."""
    _CACHE.clear()
