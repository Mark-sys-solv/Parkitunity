"""Shared test setup.

By default tests run offline: real HTTP requests fail with a ConnectionError
(which our code handles like an unreachable API). Tests marked ``@pytest.mark.live``
hit the real APIs and only run with ``RUN_LIVE_TESTS=1``.
"""

import json
import os
from pathlib import Path

import pytest
import requests
import streamlit as st

from src import config
from src.data import garages, geocoding, http_utils, parking_api, routing, transit_api
from src.data.cities import registry
from src.ml import predict

FIXTURES = Path(__file__).parent / "fixtures"


def pytest_configure(config: pytest.Config) -> None:
    """Register the "live" marker."""
    config.addinivalue_line("markers", "live: test calls real external APIs (set RUN_LIVE_TESTS=1)")


def pytest_collection_modifyitems(config: pytest.Config, items: list) -> None:
    """Skip live tests unless RUN_LIVE_TESTS=1."""
    if os.getenv("RUN_LIVE_TESTS") == "1":
        return
    skip = pytest.mark.skip(reason="live API test, set RUN_LIVE_TESTS=1 to run")
    for item in items:
        if "live" in item.keywords:
            item.add_marker(skip)


def _no_sleep(seconds: float) -> None:
    """Replaces time.sleep in the tests: do not wait."""


def _blocked(*args, **kwargs) -> None:
    """Replaces every HTTP request in the tests."""
    raise requests.ConnectionError("Network access is disabled in tests")


@pytest.fixture(autouse=True)
def _isolate(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Clear caches, skip retry sleeps, use temp model/DB paths and block the network."""
    parking_api._GARAGES_CACHE.clear()
    registry.clear_cache()  # parking data of the other cities
    garages.clear()
    transit_api._CONNECTIONS_CACHE.clear()
    routing._ROUTES_CACHE.clear()
    predict.clear_caches()
    st.cache_data.clear()  # e.g. geocoding results
    monkeypatch.setattr(http_utils, "_sleep", _no_sleep)
    monkeypatch.setattr(geocoding, "_sleep", _no_sleep)  # no 1-second waits in tests
    monkeypatch.setattr(config, "USE_DUMMY_DATA", False)
    monkeypatch.setattr(config, "ROUTING_API_KEY", "")  # estimated driving times, even if .env has a key
    # Never read the real database or model in tests.
    monkeypatch.setattr(predict, "DB_PATH", tmp_path / "no-real-data.db")
    monkeypatch.setattr(predict, "MODEL_PATH", tmp_path / "no-model.pkl")
    monkeypatch.setattr(predict, "BASEL_MODEL_PATH", tmp_path / "no-basel-model.pkl")
    if request.node.get_closest_marker("live") is None:
        monkeypatch.setattr(requests.Session, "request", _blocked)


def load_fixture(name: str):
    """Read a JSON file from tests/fixtures."""
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))
