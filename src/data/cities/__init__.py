"""Live parking data of Swiss cities: one adapter per city, one standard table for all.

AI citation: written with Claude Code (Anthropic) on 2026-12-03.

- ``base.py``: the standard columns and the description of a source (``CitySource``).
- ``normalizer.py``: cleans the data of every city in the same way.
- ``zurich.py``, ``basel.py``, ``st_gallen.py``, ``winterthur.py``, ``geneva.py``,
  ``bern.py``: one adapter per city.
- ``registry.py``: loads one or all cities, with cache and error isolation.

Sources, licences and the checks behind them: docs/swiss_parking_sources.md.
"""
