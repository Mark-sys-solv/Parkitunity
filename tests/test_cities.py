"""Tests for the parking data of the Swiss cities (src/data/cities/, src/data/garages.py).

AI citation: written with Claude Code (Anthropic) on 2026-12-03.

The answers of the APIs are trimmed copies of real answers from 2026-12-03
(tests/fixtures/cities/); special cases are built by hand below. No test needs
the internet, except the ones marked ``live`` (RUN_LIVE_TESTS=1).
"""

import math
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import pytest
import requests

from src import config
from src.data import garages, geocoding, http_utils, parking_api
from src.data.cities import base, basel, bern, geneva, normalizer, registry, st_gallen, winterthur, zurich
from src.data.cities.swiss_coords import lv95_to_wgs84
from src.models import Location
from src.recommendation.candidates import build_candidates
from tests.conftest import FIXTURES, load_fixture

# The recorded answers are from about 18:20-18:30 UTC on 2026-12-03.
NOW = "2026-12-03 18:30"


@pytest.fixture(autouse=True)
def _fixed_time(monkeypatch: pytest.MonkeyPatch) -> None:
    """The normalizer compares the times of the data with this "now"."""
    set_now(monkeypatch, NOW)


def set_now(monkeypatch: pytest.MonkeyPatch, text: str) -> None:
    """Pretend that it is ``text`` (UTC) now."""
    monkeypatch.setattr(normalizer, "_now", lambda: pd.Timestamp(text, tz="UTC"))


def winterthur_xml() -> str:
    return (FIXTURES / "cities" / "winterthur.xml").read_text(encoding="utf-8")


def answer(monkeypatch: pytest.MonkeyPatch, module, data) -> None:
    """Let the adapter ``module`` receive ``data`` instead of asking its API."""
    if module is winterthur:
        monkeypatch.setattr(winterthur, "get_text", lambda *args, **kwargs: data)
    else:
        monkeypatch.setattr(module, "get_json", lambda *args, **kwargs: data)


TEST_SOURCE = base.CitySource(
    key="test", name="Test", status=base.LIVE, url="https://example.org", data_format="", licence="",
    attribution="", update_frequency="", center=(47.0, 8.0), bounds=(46.5, 47.5, 7.5, 8.5),
)


def one_garage(**fields) -> dict:
    """A valid garage in Zurich; ``fields`` change single values."""
    record = {"garage_id": "g1", "garage_name": "Garage 1", "latitude": 47.37, "longitude": 8.54,
              "available_spaces": 40, "total_spaces": 100, "last_updated": "2026-12-03T18:25:00+00:00"}
    record.update(fields)
    return record


def normalize_one(**fields) -> pd.Series:
    """Normalize one garage and return its row."""
    table = normalizer.normalize([one_garage(**fields)], TEST_SOURCE)
    assert len(table) == 1
    return table.iloc[0]


# --- normalizer --------------------------------------------------------------------------


def test_standard_columns_types_and_city() -> None:
    table = normalizer.normalize([one_garage(available_spaces="40", total_spaces="100")], TEST_SOURCE)
    assert list(table.columns) == base.COLUMNS
    row = table.iloc[0]
    assert (row["city"], row["source"]) == ("test", "https://example.org")
    assert row["available_spaces"] == 40.0 and row["total_spaces"] == 100.0  # text became numbers
    assert row["occupied_spaces"] == 60.0 and row["occupancy_rate"] == pytest.approx(0.6)
    for column in base.NUMBER_COLUMNS:
        assert table[column].dtype == float
    assert row["last_updated"] == pd.Timestamp("2026-12-03 18:25", tz="UTC")


def test_empty_input_gives_an_empty_standard_table() -> None:
    table = normalizer.normalize([], TEST_SOURCE)
    assert table.empty and list(table.columns) == base.COLUMNS


def test_missing_data_stays_missing_and_is_never_zero() -> None:
    row = normalize_one(available_spaces=None, total_spaces=0)  # capacity 0 = unknown in the feeds
    assert math.isnan(row["available_spaces"]) and math.isnan(row["total_spaces"])
    assert math.isnan(row["occupancy_rate"]) and math.isnan(row["price"])
    row = normalize_one(available_spaces=12, total_spaces=None)
    assert row["available_spaces"] == 12 and math.isnan(row["occupancy_rate"])  # rate needs the capacity


@pytest.mark.parametrize("bad", ["many", "", "12 Plätze", [1, 2], {"free": 3}])
def test_wrong_types_become_nan(bad) -> None:
    assert math.isnan(normalize_one(available_spaces=bad)["available_spaces"])


def test_counts_are_completed_and_checked() -> None:
    row = normalize_one(available_spaces=30, total_spaces=None, occupied_spaces=70)
    assert row["total_spaces"] == 100  # free + occupied
    row = normalize_one(available_spaces=None, total_spaces=100, occupied_spaces=75)
    assert row["available_spaces"] == 25  # total - occupied
    row = normalize_one(available_spaces=560, total_spaces=550)  # real Geneva case (Sous-Moulin)
    assert (row["available_spaces"], row["occupied_spaces"], row["occupancy_rate"]) == (550, 0, 0)
    row = normalize_one(available_spaces=-3)
    assert math.isnan(row["available_spaces"])
    row = normalize_one(available_spaces=None, total_spaces=100, occupied_spaces=130)
    assert math.isnan(row["available_spaces"])  # 100 - 130 would be negative


def test_coordinates_are_checked() -> None:
    row = normalize_one(latitude=8.54, longitude=47.37)  # swapped
    assert (row["latitude"], row["longitude"]) == (47.37, 8.54)
    row = normalize_one(latitude=52.52, longitude=13.40)  # Berlin: not in Switzerland
    assert math.isnan(row["latitude"]) and math.isnan(row["longitude"])
    row = normalize_one(latitude=None, longitude=None)
    assert math.isnan(row["latitude"])
    assert row["available_spaces"] == 40  # a garage without position keeps its numbers


def test_outdated_garages_keep_place_but_lose_their_counts() -> None:
    row = normalize_one(last_updated="2026-12-03T16:00:00+00:00")  # 2.5 hours before NOW
    assert math.isnan(row["available_spaces"]) and math.isnan(row["occupancy_rate"])
    assert row["total_spaces"] == 100 and row["latitude"] == 47.37 and row["garage_name"] == "Garage 1"
    row = normalize_one(last_updated=None)  # no time: we cannot know that it is current
    assert math.isnan(row["available_spaces"]) and pd.isna(row["last_updated"])
    row = normalize_one(last_updated="garbage")
    assert pd.isna(row["last_updated"]) and math.isnan(row["available_spaces"])


def test_duplicates_keep_the_newest_row() -> None:
    older = one_garage(available_spaces=10, last_updated="2026-12-03T18:00:00+00:00")
    newer = one_garage(available_spaces=20, last_updated="2026-12-03T18:20:00+00:00")
    other = one_garage(garage_id="g2", garage_name="Garage 2")
    table = normalizer.normalize([newer, other, older], TEST_SOURCE)
    assert sorted(table["garage_id"]) == ["g1", "g2"]
    assert table.set_index("garage_id").loc["g1", "available_spaces"] == 20


def test_rows_without_id_are_skipped_and_names_fall_back_to_the_id() -> None:
    table = normalizer.normalize([one_garage(garage_id=None), one_garage(garage_id=" g7 ", garage_name="")],
                                 TEST_SOURCE)
    assert list(table["garage_id"]) == ["g7"] and list(table["garage_name"]) == ["g7"]


def test_unknown_status_words_become_none() -> None:
    assert normalize_one(status="closed")["status"] == "closed"
    assert pd.isna(normalize_one(status="maybe")["status"])


# --- adapters with recorded answers ----------------------------------------------------------


def test_st_gallen(monkeypatch: pytest.MonkeyPatch) -> None:
    data = load_fixture("cities/st_gallen.json")
    answer(monkeypatch, st_gallen, data)
    table = st_gallen.fetch().set_index("garage_id")
    assert list(table.columns) == [c for c in base.COLUMNS if c != "garage_id"]
    first = data["results"][0]  # Parkhaus Kreuzbleiche: 281 free, 90 occupied, 371 spaces
    row = table.loc[f"stgallen-{first['ph_id']}"]
    assert row["garage_name"] == first["ph_name"] and row["status"] == "open"
    assert (row["available_spaces"], row["occupied_spaces"], row["total_spaces"]) == (
        first["frei"], first["besetzt"], first["anzahl_parkplatze"])
    assert (row["latitude"], row["longitude"]) == (first["koordinaten"]["lat"], first["koordinaten"]["lon"])
    assert row["occupancy_rate"] == pytest.approx(first["besetzt"] / first["anzahl_parkplatze"])
    assert set(table["city"]) == {"st-gallen"} and len(table) == len(data["results"])


def test_basel(monkeypatch: pytest.MonkeyPatch) -> None:
    answer(monkeypatch, basel, load_fixture("cities/basel.json"))
    table = basel.fetch().set_index("garage_id")
    city = table.loc["baselparkhauscity"]
    assert city["garage_name"] == "Parkhaus City" and city["status"] == "open"
    assert (city["available_spaces"], city["total_spaces"]) == (666, 1114)
    messe = table.loc["baselparkhausmesse"]  # closed, last update on 2026-11-18
    assert messe["status"] == "closed" and math.isnan(messe["available_spaces"]) and messe["total_spaces"] == 727
    post = table.loc["baselparkhauspostbasel"]  # current, but without capacity
    assert math.isnan(post["total_spaces"]) and math.isnan(post["occupancy_rate"]) and post["available_spaces"] >= 0
    junk = table.loc["baselparkhaus"]  # a row of the source without name, place or data
    assert math.isnan(junk["latitude"]) and math.isnan(junk["available_spaces"])


def test_winterthur(monkeypatch: pytest.MonkeyPatch) -> None:
    answer(monkeypatch, winterthur, winterthur_xml())
    table = winterthur.fetch()
    assert len(table) == 3 and set(table["city"]) == {"winterthur"}
    row = table[table["garage_name"] == "Archhöfe"].iloc[0]  # 7 free, 184 occupied, 191 spaces
    assert (row["available_spaces"], row["occupied_spaces"], row["total_spaces"]) == (7, 184, 191)
    assert row["latitude"] == pytest.approx(47.498109921) and row["longitude"] == pytest.approx(8.724753049)
    assert row["last_updated"] == pd.Timestamp("2026-12-03 18:26:23.665983", tz="UTC")
    assert row["garage_id"] == "winterthur-6fcb1b6e-3289-47ca-afc8-bde918b2cce8"


def test_winterthur_converts_swiss_coordinates_if_needed() -> None:
    """Without the Latitude/Longitude attributes, the LV95 point is converted."""
    text = winterthur_xml()
    without = text.replace("<ms:Latitude>", "<ms:Ignored>").replace("</ms:Latitude>", "</ms:Ignored>")
    with_attributes = winterthur.parse(text)
    converted = winterthur.parse(without)
    for a, b in zip(with_attributes, converted):
        assert b["latitude"] == pytest.approx(a["latitude"], abs=2e-5)  # about 2 m
        assert b["longitude"] == pytest.approx(a["longitude"], abs=2e-5)


def test_geneva(monkeypatch: pytest.MonkeyPatch) -> None:
    answer(monkeypatch, geneva, load_fixture("cities/geneva.json"))
    table = geneva.fetch().set_index("garage_id")
    assert sorted(table.index) == ["geneva-60", "geneva-75", "geneva-80", "geneva-mont-blanc"]  # 2x Mont-Blanc -> 1
    alpes = table.loc["geneva-80"]
    assert alpes["garage_name"] == "Alpes" and alpes["total_spaces"] == 350 and alpes["available_spaces"] == 48
    assert alpes["latitude"] == pytest.approx(46.2097345) and alpes["longitude"] == pytest.approx(6.1468838)
    assert table.loc["geneva-60", "available_spaces"] == 550  # 560 free of 550: cut
    assert math.isnan(table.loc["geneva-75", "available_spaces"])  # Grenus: last update in September
    mont_blanc = table.loc["geneva-mont-blanc"]
    assert math.isnan(mont_blanc["latitude"]) and math.isnan(mont_blanc["total_spaces"])  # no place, capacity 0
    assert mont_blanc["available_spaces"] == 489  # the newer of the two rows


def test_zurich_uses_the_existing_parkendd_integration(monkeypatch: pytest.MonkeyPatch) -> None:
    data = load_fixture("parkendd_zuerich.json")
    monkeypatch.setattr(parking_api, "get_json", lambda *args, **kwargs: data)
    set_now(monkeypatch, "2026-11-20 12:50")  # the recorded Zurich answer is from 12:41 UTC
    table = zurich.fetch()
    records = parking_api.fetch_occupancy()
    assert sorted(table["garage_id"]) == sorted(r["garage_id"] for r in records)  # the same garages and ids
    assert table["available_spaces"].notna().all() and set(table["city"]) == {"zurich"}


def test_bern_needs_permission_and_asks_no_api(monkeypatch: pytest.MonkeyPatch) -> None:
    def no_requests(*args, **kwargs):
        raise AssertionError("Bern must not request any data")

    monkeypatch.setattr(http_utils.requests, "get", no_requests)
    assert bern.SOURCE.status == base.PERMISSION_REQUIRED and bern.SOURCE.url == ""
    table = bern.fetch()
    assert table.empty and list(table.columns) == base.COLUMNS
    assert registry.get_source("bern").status != base.LIVE


# --- failures ------------------------------------------------------------------------------------


@pytest.mark.parametrize("module", [basel, st_gallen, geneva, winterthur])
@pytest.mark.parametrize("data", [None, [], {}, {"results": None, "features": "x"}])
def test_api_failures_give_an_empty_table(monkeypatch: pytest.MonkeyPatch, module, data) -> None:
    if module is winterthur and data is not None:
        data = "<not-xml"  # the WFS answers with text
    answer(monkeypatch, module, data)
    table = module.fetch()
    assert table.empty and list(table.columns) == base.COLUMNS


def test_arcgis_error_answer_gives_an_empty_table(monkeypatch: pytest.MonkeyPatch) -> None:
    answer(monkeypatch, geneva, {"error": {"code": 400, "message": "Failed to execute query."}})
    assert geneva.fetch().empty


def test_empty_answers_give_empty_tables(monkeypatch: pytest.MonkeyPatch) -> None:
    answer(monkeypatch, basel, {"total_count": 0, "results": []})
    answer(monkeypatch, geneva, {"features": []})
    answer(monkeypatch, winterthur, '<wfs:FeatureCollection xmlns:wfs="http://www.opengis.net/wfs/2.0"/>')
    for module in [basel, geneva, winterthur]:
        assert module.fetch().empty


def test_real_network_failure_is_handled() -> None:
    """The network is blocked in the tests (conftest): every adapter gives an empty table, no crash."""
    for city in registry.ADAPTERS:
        assert registry.load_city(city).empty


def test_get_text_treats_an_empty_answer_as_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    class Answer:
        text = "   "
        headers = {}

        def raise_for_status(self) -> None:
            pass

    monkeypatch.setattr(http_utils.requests, "get", lambda *args, **kwargs: Answer())
    assert http_utils.get_text("https://example.org", retries=1) is None


def test_get_text_reads_umlauts_without_charset(monkeypatch: pytest.MonkeyPatch) -> None:
    """Winterthur sends UTF-8 with the Content-Type "text/xml" (no charset): "Archhöfe" must stay intact."""
    def answer_with(content_type: str, body: bytes) -> requests.Response:
        response = requests.Response()
        response.status_code = 200
        response.headers["Content-Type"] = content_type
        response._content = body  # the raw bytes, as they come from the server
        return response

    utf8 = answer_with("text/xml", "<Name>Archhöfe</Name>".encode("utf-8"))
    monkeypatch.setattr(http_utils.requests, "get", lambda *args, **kwargs: utf8)
    assert http_utils.get_text("https://example.org") == "<Name>Archhöfe</Name>"
    # A charset named by the server is still used.
    latin = answer_with("text/xml; charset=ISO-8859-1", "<Name>Schützenwiese</Name>".encode("latin-1"))
    monkeypatch.setattr(http_utils.requests, "get", lambda *args, **kwargs: latin)
    assert http_utils.get_text("https://example.org") == "<Name>Schützenwiese</Name>"


# --- registry: cache and isolation of failures ------------------------------------------------------


def test_one_broken_city_does_not_stop_the_others(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken():
        raise RuntimeError("bug in the adapter")

    monkeypatch.setattr(basel, "fetch", broken)
    answer(monkeypatch, st_gallen, load_fixture("cities/st_gallen.json"))
    answer(monkeypatch, geneva, load_fixture("cities/geneva.json"))
    broken_table = registry.load_city("basel")
    assert broken_table.empty and list(broken_table.columns) == base.COLUMNS  # no crash, just no rows
    assert set(registry.load_city("st-gallen")["city"]) == {"st-gallen"}
    assert set(registry.load_city("geneva")["city"]) == {"geneva"}


def test_each_city_is_asked_once_per_cache_time(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []
    data = load_fixture("cities/st_gallen.json")

    def counting_get_json(*args, **kwargs):
        calls.append(1)
        return data

    monkeypatch.setattr(st_gallen, "get_json", counting_get_json)
    first = registry.load_city("st-gallen")
    first.loc[0, "garage_name"] = "changed by the caller"
    second = registry.load_city("st-gallen")
    assert len(calls) == 1
    assert "changed by the caller" not in set(second["garage_name"])  # the cache gives out copies


def test_unknown_city_gives_an_empty_table() -> None:
    assert registry.load_city("atlantis").empty


def test_sources_are_complete() -> None:
    keys = list(registry.ADAPTERS)
    assert keys == ["zurich", "basel", "bern", "geneva", "st-gallen", "winterthur"]  # keys of the city selector
    for key in keys:
        source = registry.get_source(key)
        assert source.key == key
        lat_min, lat_max, lon_min, lon_max = source.bounds
        assert lat_min < source.center[0] < lat_max and lon_min < source.center[1] < lon_max
        assert source.licence and source.attribution
        if source.status == base.LIVE:
            assert source.url.startswith("https://")
    assert registry.get_source("basel").nominatim_viewbox() == "7.55,47.6,7.66,47.52"


@pytest.mark.parametrize("module, fixture", [
    (st_gallen, "cities/st_gallen.json"), (basel, "cities/basel.json"),
    (geneva, "cities/geneva.json"), (winterthur, None),
])
def test_city_areas_contain_their_garages(monkeypatch: pytest.MonkeyPatch, module, fixture) -> None:
    """The map area of a city (used for map clicks and address search) covers its garages."""
    data = winterthur_xml() if fixture is None else load_fixture(fixture)
    answer(monkeypatch, module, data)
    table = module.fetch().dropna(subset=["latitude"])
    lat_min, lat_max, lon_min, lon_max = module.SOURCE.bounds
    assert table["latitude"].between(lat_min, lat_max).all()
    assert table["longitude"].between(lon_min, lon_max).all()


def test_address_search_prefers_the_chosen_city(monkeypatch: pytest.MonkeyPatch) -> None:
    sent = []

    class Answer:
        def raise_for_status(self) -> None:
            pass

        def json(self) -> list:
            return [{"lat": "47.5476", "lon": "7.5897"}]

    def fake_get(url, params=None, **kwargs):
        sent.append(params["viewbox"])
        return Answer()

    monkeypatch.setattr(geocoding.requests, "get", fake_get)
    basel_area = registry.get_source("basel").nominatim_viewbox()
    assert geocoding.geocode("Bahnhofstrasse 1", viewbox=basel_area) == (47.5476, 7.5897)
    geocoding.geocode("Bahnhofstrasse 2")  # without a city: Zurich, as before
    assert sent == [basel_area, config.NOMINATIM_VIEWBOX]


# --- Swiss coordinates -----------------------------------------------------------------------------


def test_lv95_to_wgs84() -> None:
    # Origin of LV95: the old observatory in Bern. In WGS84 it lies at 46°57'03.9" N, 7°26'19.1" E.
    # (46°57'08.66" / 7°26'22.50" are its coordinates on the old Swiss ellipsoid, not WGS84.)
    lat, lon = lv95_to_wgs84(2_600_000, 1_200_000)
    assert lat == pytest.approx(46 + 57 / 60 + 3.9 / 3600, abs=3e-5)
    assert lon == pytest.approx(7 + 26 / 60 + 19.1 / 3600, abs=3e-5)
    # Independent check with real data: test_winterthur_converts_swiss_coordinates_if_needed.


# --- the app: garages, recommendation and forecasts for other cities -------------------------------


def test_to_garages_keeps_only_usable_garages() -> None:
    records = [
        one_garage(garage_id="ok"),
        one_garage(garage_id="closed", status="closed"),
        one_garage(garage_id="no-place", latitude=None, longitude=None),
        one_garage(garage_id="no-capacity", total_spaces=None),
        one_garage(garage_id="outdated", last_updated="2026-12-01T10:00:00+00:00"),
    ]
    result = {g.id: g for g in garages.to_garages(normalizer.normalize(records, TEST_SOURCE))}
    assert sorted(result) == ["closed", "ok"]
    assert result["ok"].free_spots == 40 and result["ok"].capacity == 100
    assert result["ok"].hourly_rate_chf is None  # "ok" is not in data/garage_prices.csv: no price is invented
    assert result["ok"].updated_at == datetime(2026, 12, 3, 18, 25, tzinfo=timezone.utc)
    assert result["closed"].free_spots == 0  # closed: no space, as in the Zurich data


def test_garages_of_another_city_and_lookup_by_id(monkeypatch: pytest.MonkeyPatch) -> None:
    answer(monkeypatch, basel, load_fixture("cities/basel.json"))
    basel_garages = garages.fetch_garages("basel")
    assert [g.id for g in basel_garages] == ["baselparkhauscity"]  # the others lack place, capacity or data
    assert garages.get_garage("baselparkhauscity").free_spots == 666
    assert garages.get_garage("baselparkhauscity").hourly_rate_chf == 3.0  # from data/garage_prices.csv
    assert garages.fetch_garages("bern") == []


def test_zurich_is_unchanged_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "USE_DUMMY_DATA", True)
    assert [g.id for g in garages.fetch_garages()] == [g.id for g in parking_api.fetch_garages()]
    assert garages.get_garage("urania").name == "Parkhaus Urania"  # unknown ids are looked up in Zurich


def test_recommendation_and_forecast_work_for_another_city(monkeypatch: pytest.MonkeyPatch) -> None:
    answer(monkeypatch, winterthur, winterthur_xml())
    destination = Location(47.4997, 8.7241)  # Winterthur centre
    departure = datetime(2026, 12, 3, 19, 30)
    table = build_candidates(None, destination, departure, city="winterthur")
    assert len(table) == 3 and table["garage_id"].str.startswith("winterthur-").all()
    assert table["price_per_hour"].isna().all()  # Winterthur has no prices: the ranking uses ASSUMED_RATE_IF_UNKNOWN
    # The model only knows Zurich garages: for Winterthur the forecast is the live value, unchanged.
    assert list(table["free_at_arrival"]) == list(table["free_now"])


def test_zurich_candidates_still_use_parking_api(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "USE_DUMMY_DATA", True)
    table = build_candidates(None, Location(47.37, 8.54))
    assert set(table["garage_id"]) == {g.id for g in parking_api._DUMMY_GARAGES}


# --- live APIs (only with RUN_LIVE_TESTS=1) -------------------------------------------------------------


@pytest.mark.live
@pytest.mark.parametrize("city", ["zurich", "basel", "st-gallen", "winterthur", "geneva"])
def test_live_city_delivers_current_data(monkeypatch: pytest.MonkeyPatch, city: str) -> None:
    monkeypatch.setattr(normalizer, "_now", lambda: pd.Timestamp.now(tz="UTC"))
    table = registry.load_city(city)
    assert not table.empty, f"{city}: no data"
    current = table.dropna(subset=["available_spaces", "latitude"])
    assert len(current) >= 3, f"{city}: fewer than 3 garages with current data and position"
    assert (current["available_spaces"] >= 0).all()
    assert np.isfinite(current["latitude"]).all()
