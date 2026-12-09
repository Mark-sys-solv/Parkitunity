import tomllib
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import numpy as np
import pandas as pd
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from src import config
from src.data import geocoding, transit_api
from src.ml import predict
from src.models import Location
from src.recommendation.mode_compare import NO_TRANSIT, compare_modes
from src.ui import backend
from src.ui import cities, language, theme
from src.ui.charts import comparison_text, mode_chart_data
from src.ui.footer import ml_text
from src.ui.garage_cards import free_markdown, no_forecast_note, share_free
from src.ui.header import (ICON_PATH, LOGO_DARK_MODE, LOGO_LIGHT_MODE, STATIC_DIR, hero_slogan, hero_sub, logo_path,
                           logo_url, nav_links, nav_links_markdown, photo_credit_markdown)
from src.ui.overview import thousands
from src.ui.map_view import (
    MAP_KEY,
    MAX_ZOOM,
    PICK_LAYER,
    PICK_MODE_KEY,
    apply_map_pick,
    destination_marker,
    clicked_garage,
    fit_zoom,
    garage_table,
    hex_to_rgba,
    map_data,
    start_marker,
    make_pick_grid,
)
from src.ui.mode_cards import footnote, savings_items, transfers_text, verdict_text
from src.ui.navigation import google_maps_url
from src.ui.priority import PRIORITY_LABELS, priority_label
from src.ui.search import SUBMIT_KEY, options_summary
from src.ui.styles import build_css

ARRIVAL = datetime(2026, 11, 22, 14, 30, tzinfo=backend.TZ)
DEST = Location(47.3697, 8.5391, "Paradeplatz")


def _ranked(free: int = 45, rate: float = 4.5, garage_id: str = "zuerichparkhausurania", name: str = "Urania",
            drive: float = 12.0) -> dict:
    """A row of the ranking as dict."""
    return {"garage_id": garage_id, "name": name, "lat": 47.3744, "lon": 8.5396, "capacity": 600, "free_now": 50,
            "drive_min": drive, "drive_km": 5.0, "walk_min": 4, "price_per_hour": rate,
            "arrival_time": ARRIVAL, "free_at_arrival": free, "score": 0.7, "rank": 1}


def _table(*rows: dict) -> pd.DataFrame:
    """Several rows as a ranking table."""
    return pd.DataFrame(list(rows), columns=list(_ranked()))


# --- backend helpers --------------------------------------------------------------


def test_geocode_accepts_coordinates() -> None:
    assert backend.geocode(" 47.39, 8.51 ") == Location(47.39, 8.51, "47.39, 8.51")


def test_geocode_unknown_address_offline() -> None:
    assert backend.geocode("Bahnhofstrasse 1, Zürich") is None  # network is blocked in tests


@pytest.mark.parametrize("free, status", [(200, "good"), (50, "good"), (49, "tight"), (10, "tight"), (9, "full"), (0, "full")])
def test_availability(free: int, status: str) -> None:
    assert backend.availability(free) == status


def test_display_name() -> None:
    assert backend.display_name("Urania", "zuerichparkhausurania") == "Parkhaus Urania"
    assert backend.display_name("Theater 11", "zuerichparkplatztheater11") == "Parkplatz Theater 11"
    assert backend.display_name("Parkhaus Urania", "x") == "Parkhaus Urania"


# --- map --------------------------------------------------------------------------------


def test_map_data_colours_sizes_start_and_destination() -> None:
    ranked = _table(
        _ranked(free=200, garage_id="a", name="A"),
        _ranked(free=3, garage_id="b", name="B"),
        _ranked(free=200, rate=7.0, garage_id="c", name="C"),  # over budget
    )
    origin = Location(47.4115, 8.5441, "Bahnhof Oerlikon")
    data = map_data(ranked, DEST, recommended_id="a", max_price_chf=5.0, origin=origin)
    assert list(data.columns) == ["lat", "lon", "color", "size", "name", "info", "garage_id"]
    garages, markers = data.iloc[:3], data.iloc[3:]
    assert list(garages["name"]) == ["Parkhaus A", "Parkhaus B", "Parkhaus C"]  # shown when pointing at a dot
    assert list(garages["info"]) == ["200 free · CHF 4.50/h", "3 free · CHF 4.50/h", "200 free · CHF 7.00/h"]
    assert set(markers["info"]) == {""}
    assert list(garages["garage_id"]) == ["a", "b", "c"]  # returned when a dot is clicked
    assert set(markers["name"]) == {"Start", "Destination"} and set(markers["garage_id"]) == {""}
    assert list(garages["color"]) == [backend.status_color("good"), backend.status_color("full"), theme.DARK["over_budget"]]
    assert garages["size"].iloc[0] > garages["size"].iloc[1]  # the recommendation is bigger
    # Start and destination come last (drawn on top), each as dots from big to small.
    expected = [(origin.lat, c, s) for c, s in start_marker()] + [(DEST.lat, c, s) for c, s in destination_marker()]
    assert list(zip(markers["lat"], markers["color"], markers["size"])) == expected
    start_sizes = list(markers["size"].iloc[:len(start_marker())])
    assert start_sizes == sorted(start_sizes, reverse=True)


def test_map_data_without_destination_or_garages() -> None:
    assert len(map_data(_table(_ranked()), None, None, 8)) == 1  # no start, no destination
    assert len(map_data(_table(), None, None, 8, origin=DEST)) == len(start_marker())  # only the start point
    empty = map_data(_table(), None, None, 8)
    assert len(empty) == 1 and empty["color"].iloc[0] == "#00000000"  # invisible dot centres the map


def test_hex_to_rgba() -> None:
    assert hex_to_rgba("#2563eb") == [37, 99, 235, 255]
    assert hex_to_rgba("#00000000") == [0, 0, 0, 0]  # invisible


def test_fit_zoom_keeps_all_dots_on_the_map() -> None:
    city = pd.DataFrame({"lat": [47.356, 47.415], "lon": [8.510, 8.554]})  # spread of the Zurich garages
    far_start = pd.concat([city, pd.DataFrame({"lat": [47.50], "lon": [8.72]})])  # start in Winterthur
    assert 11 <= fit_zoom(city) <= 12.5
    assert fit_zoom(far_start) < fit_zoom(city) - 1  # zoomed out to show Winterthur as well
    assert fit_zoom(pd.DataFrame({"lat": [47.37], "lon": [8.54]})) == MAX_ZOOM  # one dot: not too close


def test_garage_table() -> None:
    ranked = _table(_ranked(free=200, garage_id="a", name="A"), _ranked(free=50, rate=7.0, garage_id="c", name="C"))
    table = garage_table(ranked, recommended_id="a", max_price_chf=5.0)
    assert list(table["Car park"]) == ["Parkhaus A", "Parkhaus C"]
    assert list(table["Note"]) == ["★ Recommended", "above price limit"]
    assert table["Availability"].iloc[0] == "Plenty of space"
    assert table["Free (forecast)"].iloc[0] == 200


def test_garage_table_of_a_city_without_ml_says_free_now() -> None:
    table = garage_table(_table(_ranked(free=200, garage_id="a", name="A")), recommended_id="a", max_price_chf=5.0,
                         has_forecast=False)
    assert "Free (forecast)" not in table.columns and table["Free now (no ML)"].iloc[0] == 200


# --- charts ---------------------------------------------------------------------------------


def test_mode_chart_data_handles_missing_options() -> None:
    comparison = compare_modes(_ranked(), NO_TRANSIT, 2)
    table = mode_chart_data(comparison)
    assert list(table["option"]) == ["Car", "Public transport"]
    assert table["minutes"].iloc[0] == 16 and np.isnan(table["minutes"].iloc[1])  # NaN = no bar
    assert comparison_text(comparison).endswith("**Public transport:** no connection")


def test_comparison_text_shows_no_transit_price() -> None:
    transit = {"available": True, "total_min": 22, "wait_min": 0, "transfers": 0}
    text = comparison_text(compare_modes(_ranked(), transit, 2))
    assert "Parking costs: CHF" in text.split("|")[0]  # the car costs are shown, named as parking costs
    assert text.endswith("**Public transport:** 22 min")  # public transport: only the time


# --- Google Maps link ---------------------------------------------------------------------


def test_google_maps_url() -> None:
    url = google_maps_url(Location(47.37, 8.54), "transit", origin=Location(47.41, 8.54))
    query = parse_qs(urlparse(url).query)
    assert url.startswith("https://www.google.com/maps/dir/?api=1&")
    assert query == {"api": ["1"], "origin": ["47.41,8.54"], "destination": ["47.37,8.54"], "travelmode": ["transit"]}
    assert "origin" not in parse_qs(urlparse(google_maps_url(DEST, "driving")).query)  # Maps uses the current position


# --- whole app (offline: dummy garages, no transit connection) -----------------------------


KNOWN_PLACES = {
    "bahnhof oerlikon, zürich": (47.4115, 8.5441, "Bahnhof Oerlikon, 8050 Zürich"),
    "paradeplatz, zürich": (47.3697, 8.5391, "Paradeplatz, 8001 Zürich"),
}


@pytest.fixture
def offline_app(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> AppTest:
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "none.db")
    # Fake Nominatim (the area "viewbox" is ignored: the known places are found anywhere).
    monkeypatch.setattr(geocoding, "_lookup", lambda query, viewbox=None: KNOWN_PLACES.get(query))
    st.cache_data.clear()
    return AppTest.from_file(str(Path(__file__).parent.parent / "app.py"), default_timeout=60)


def _search(at: AppTest, **texts: str) -> AppTest:
    """Type into the search fields (e.g. destination_query="Atlantis") and press "Find parking"."""
    for key, text in texts.items():
        at.text_input(key=key).set_value(text)
    return at.button(key=SUBMIT_KEY).click().run()


def _blocks(at: AppTest, key_start: str) -> list:
    """All containers whose key starts with ``key_start`` (e.g. "garage_card_"), in the order of the page."""
    found = []
    for node in at.main:  # every element and container of the page, also the nested ones
        if hasattr(node, "children") and (node.key or "").startswith(key_start):
            found.append(node)
    return found


def _text(block) -> str:
    """All texts inside a container (Markdown, captions, headings, badges) in one string.

    The backslashes that plain() puts before Markdown characters are removed, so the
    string reads like the page: "Select your city. Enter your destination."
    """
    texts = []
    for node in block:
        if node.type in ["markdown", "caption", "title", "header", "subheader"]:
            texts.append(str(node.value))
    return " | ".join(texts).replace("\\", "")


def _hero(at: AppTest) -> str:
    """The key of the city hero ("hero_city_<city>") followed by all its texts."""
    heroes = _blocks(at, "hero_city_")
    assert len(heroes) == 1
    return heroes[0].key + " | " + _text(heroes[0])


def _priority(at: AppTest):
    """The priority control (segmented control with the key "priority")."""
    return next(group for group in at.get("button_group") if group.key == "priority")


def test_app_runs_offline(offline_app: AppTest) -> None:
    at = offline_app.run()
    assert not at.exception
    assert at.session_state[language.LANGUAGE_KEY] == "en"  # English by default
    assert at.session_state[cities.CITY_KEY] == "zurich"  # Zurich by default
    hero = _hero(at)
    assert hero.startswith("hero_city_zurich") and "Select your city. Enter your destination." in hero
    assert "Let intelligence find your parking spot." in hero and "No stress." in hero
    assert at.title[0].value == "Zurich"  # the city name is the h1 of the page
    page = _text(at.main)
    assert "Zurich right now" in page  # the overview cards
    assert "Recommended car parks" in page
    assert [t.label for t in at.tabs] == ["Occupancy forecast", "Car or public transport", "All car parks"]
    assert len(at.get("image")) == 2  # the logo in the navigation bar and in the footer
    assert not at.sidebar.children  # no sidebar any more: everything is on the page


def test_app_price_filter_and_unknown_address(offline_app: AppTest) -> None:
    at = offline_app.run()
    at.slider[0].set_value(1.0).run()  # all dummy garages cost more
    assert "No suitable car park found" in _text(at.main)
    _search(at, destination_query="Atlantis")
    assert any("“Atlantis” not found" in c.value for c in at.caption) and not at.error
    assert not at.exception


def test_search_applies_only_after_find_parking(offline_app: AppTest) -> None:
    at = offline_app.run()
    at.text_input(key="destination_query").set_value("Atlantis").run()  # typed, but not submitted
    assert at.session_state["destination_query"] == "Paradeplatz, Zürich" and not at.error
    _search(at, destination_query="Atlantis")  # type it again and press "Find parking"
    assert at.session_state["destination_query"] == "Atlantis"
    assert any("“Atlantis” not found" in c.value for c in at.caption) and not at.error


def test_app_accepts_coordinates_as_destination(offline_app: AppTest) -> None:
    at = offline_app.run()
    _search(at, destination_query="47.39, 8.515")
    assert not at.exception
    assert at.session_state["destination_query"] == "47.39, 8.515"
    assert not at.error
    assert not at.session_state["ranking"].empty


def test_leave_now_resets_the_departure(offline_app: AppTest) -> None:
    at = offline_app.run()
    at.session_state["departure_date"] = datetime(2020, 1, 1).date()
    at.run()
    at.button(key="departure_now").click().run()
    assert not at.exception
    assert at.session_state["departure_date"] >= backend.now().date()


def test_app_switch_to_an_arrival_time(offline_app: AppTest, monkeypatch: pytest.MonkeyPatch) -> None:
    asked = []

    def fake(origin, destination, when, arrive_by=False):
        asked.append(arrive_by)
        return {"duration_min": 15, "transfers": 0, "departure": when - timedelta(minutes=20),
                "arrival": when - timedelta(minutes=5), "sections": []}

    monkeypatch.setattr(transit_api, "get_transit_options", fake)
    at = offline_app.run()
    assert at.session_state["time_mode"] == "departure"
    assert at.time_input(key="departure_clock").label == "Departure"
    at.segmented_control(key="time_mode").set_value("arrival").run()
    assert not at.exception
    assert at.time_input(key="departure_clock").label == "Arrival"
    assert asked[-1] is True
    # The car parks are forecast for the moment you park: the walk before the wanted arrival.
    arrival = datetime.combine(at.session_state["departure_date"], at.session_state["departure_clock"],
                               tzinfo=backend.TZ)
    best = at.session_state["ranking"].iloc[0]
    assert best["arrival_time"] == arrival - timedelta(minutes=int(best["walk_min"]))
    page = _text(at.main)
    assert page.count("Leave at") == 2  # in the car card and in the public transport card
    assert "15 min ride + 5 min buffer" in page
    # "Leave now" is a departure time, so the switch goes back.
    at.button(key="departure_now").click().run()
    assert at.session_state["time_mode"] == "departure"
    assert at.time_input(key="departure_clock").label == "Departure"


def test_app_priority_control_changes_the_ranking(offline_app: AppTest) -> None:
    at = offline_app.run()
    assert at.session_state["priority"] == "balanced"
    assert len(_priority(at).options) == 4
    winners = {}
    for key in config.PRIORITY_WEIGHTS:
        _priority(at).set_value(key).run()
        assert not at.exception
        assert at.session_state["priority"] == key
        winners[key] = at.session_state["ranking"].iloc[0]
    ranking = at.session_state["ranking"]
    assert winners["cheapest"]["price_per_hour"] == ranking["price_per_hour"].min()
    assert winners["most_spots"]["free_at_arrival"] == ranking["free_at_arrival"].max()


def test_app_walk_slider_changes_the_ranking(offline_app: AppTest) -> None:
    at = offline_app.run()
    walk = next(s for s in at.slider if s.label == "Max. walk to the destination")
    assert walk.value == config.DEFAULT_MAX_WALK_MIN
    walk.set_value(10).run()
    assert not at.exception
    assert at.session_state["ranking"]["walk_min"].iloc[0] <= 10
    next(s for s in at.slider if s.label == "Max. walk to the destination").set_value(5).run()
    assert any("min walk of the destination" in w.value for w in at.warning)  # every dummy garage is further away


def test_app_cards_and_chevron(offline_app: AppTest) -> None:
    at = offline_app.run()
    ranking = at.session_state["ranking"]
    cards = [_text(card) for card in _blocks(at, "garage_card_")]
    assert len(cards) == 3 and "Best overall option" in cards[0]
    assert any("example values" in w.value for w in at.warning)  # live data is down in tests
    at.button(key="chevron_2").click().run()
    assert not at.exception
    assert at.session_state["selected_garage"] == ranking["garage_id"].iloc[1]
    _priority(at).set_value("cheapest").run()  # the cards follow the priority at once
    cards = [_text(card) for card in _blocks(at, "garage_card_")]
    assert "Cheapest option" in cards[0]


def test_app_without_suitable_garage_shows_a_message(offline_app: AppTest) -> None:
    at = offline_app.run()
    at.slider[0].set_value(1.0).run()  # every garage is too expensive
    assert any("no suitable car parks" in i.value for i in at.info)
    assert not at.exception


def test_app_mode_cards_without_transit(offline_app: AppTest) -> None:
    at = offline_app.run()
    page = _text(at.main)
    assert "Bahnhof Oerlikon → Paradeplatz" in page
    assert "No public transport data available" in page  # transit is offline in tests
    assert [card.key for card in _blocks(at, "mode_card_")] == ["mode_card_car", "mode_card_transit"]
    assert "badge[Recommended]" not in page and "What you save" not in page  # no winner
    car, transit = at.get("link_button")
    assert "travelmode=driving" in car.proto.url and "origin=47.4115%2C8.5441" in car.proto.url
    assert "travelmode=transit" in transit.proto.url
    assert {car.proto.type, transit.proto.type} == {"secondary"}


def test_app_mode_cards_highlight_the_winner(offline_app: AppTest, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []

    def fake(origin, destination, departure, arrive_by=False):
        calls.append(departure)
        return {"duration_min": 5, "transfers": 0, "departure": departure, "arrival": departure + timedelta(minutes=5),
                "sections": []}

    monkeypatch.setattr(transit_api, "get_transit_options", fake)
    at = offline_app.run()
    assert not at.exception
    _priority(at).set_value("fastest").run()
    page = _text(at.main)
    assert "What you save with public transport" in page and "Direct" in page
    assert "Public transport gets you there" in page  # the short answer next to the cards
    assert [card.key for card in _blocks(at, "mode_card_")] == ["mode_card_car", "mode_card_transit_best"]
    assert "badge[Recommended]" in _text(_blocks(at, "mode_card_transit_best")[0])  # the blue badge
    car, transit = at.get("link_button")
    assert (car.proto.type, transit.proto.type) == ("secondary", "primary")
    assert len(calls) == 1  # cached
    # Parking for longer costs more.
    before = at.main.markdown
    slider = next(s for s in at.slider if s.label == "Parking time")
    assert slider.value == 2.0
    slider.set_value(8.0).run()
    assert [m.value for m in before] != [m.value for m in at.main.markdown]
    assert any("parking time of 8 hours" in c.value for c in at.caption)


def test_app_shows_the_same_forecast_everywhere(offline_app: AppTest, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(predict, "has_model", lambda city: city == "zurich")  # as if model.pkl was trained
    at = offline_app.run()
    for key in config.PRIORITY_WEIGHTS:
        _priority(at).set_value(key).run()
        assert not at.exception
        free = at.session_state["ranking"]["free_at_arrival"].iloc[0]
        assert at.session_state["selected_garage"] == at.session_state["ranking"]["garage_id"].iloc[0]
        cards = _blocks(at, "card_free_")
        assert f"**{free}**" in _text(cards[0])  # first card of the list
        assert f"**{free}**" in _text(_blocks(at, "number_forecast_arrival")[0])  # forecast
        assert f"{free} free spaces expected" in _text(at.main)  # car card
    # Example garages have no live measurement.
    now = _text(_blocks(at, "number_forecast_now")[0])
    assert "–" in now and "Free spaces now" in now
    assert "Measured now" not in _text(at.main)


def test_css_has_no_tag_like_text() -> None:
    """st.html deletes the whole style block if its text contains "<" + letter (e.g. "<key>" in a comment)."""
    for palette in [theme.DARK, theme.LIGHT]:
        inner = build_css(palette).strip().removeprefix("<style>").removesuffix("</style>")
        assert "<" not in inner


def test_css_works_on_iphones() -> None:
    """Touch screens: 16 px text fields (Safari does not zoom), 44 px buttons, hover effects only with a mouse."""
    css = build_css(theme.DARK)
    touch_part = css.split("@media (pointer: coarse)")[1]
    assert "font-size: 16px" in touch_part
    assert "min-height: 44px" in touch_part
    # Each hover rule has its own "@media (hover: hover)" around it, so no colour sticks after a tap.
    assert css.count(":hover") == css.count("@media (hover: hover)")


def test_pick_grid_covers_zurich_evenly() -> None:
    grid = make_pick_grid((47.36, 47.38, 8.52, 8.55), 150)
    lat_min, lat_max = grid["lat"].min(), grid["lat"].max()
    assert lat_min == 47.36 and lat_max < 47.38
    # Neighbouring dots are about 150 m apart in both directions.
    lat_gap = np.diff(np.sort(grid["lat"].unique())).mean() * 111_320
    lon_gap = np.diff(np.sort(grid["lon"].unique())).mean() * 111_320 * np.cos(np.radians(47.37))
    assert 140 < lat_gap < 160 and 140 < lon_gap < 160
    assert geocoding.parse_coordinates("47.37012, 8.53910") == (47.37012, 8.5391)


def _clicked(objects: dict) -> dict:
    """Session state as the map leaves it after a click."""
    return {MAP_KEY: {"selection": {"indices": {}, "objects": objects}}}


def test_map_click_sets_destination_and_ends_pick_mode() -> None:
    state = _clicked({PICK_LAYER: [{"lat": 47.37012, "lon": 8.5391}]})
    state |= {PICK_MODE_KEY: "destination_query", "destination_query": "Paradeplatz, Zürich"}
    apply_map_pick(state)
    assert state["destination_query"] == "47.37012, 8.53910"
    assert state[PICK_MODE_KEY] is None


def test_clicked_garage_is_known_before_the_map_is_drawn() -> None:
    assert clicked_garage(_clicked({"garages": [{"garage_id": "a"}]})) == "a"
    assert clicked_garage(_clicked({PICK_LAYER: [{"lat": 47.0, "lon": 8.0}]})) is None  # a point, not a garage
    assert clicked_garage({}) is None  # the map was never drawn


def test_verdict_names_the_faster_mode() -> None:
    transit = {"available": True, "total_min": 10, "wait_min": 0, "transfers": 0}
    assert verdict_text(compare_modes(_ranked(), transit, 2)) == "Public transport gets you there 6 min faster."
    assert verdict_text(compare_modes(_ranked(), NO_TRANSIT, 2)) is None  # no winner, no sentence


def test_map_click_without_pick_mode_or_on_garage_changes_nothing() -> None:
    garage_click = _clicked({"garages": [{"garage_id": "a"}]}) | {PICK_MODE_KEY: "origin_query", "origin_query": "x"}
    apply_map_pick(garage_click)
    assert garage_click["origin_query"] == "x" and garage_click[PICK_MODE_KEY] == "origin_query"
    no_mode = _clicked({PICK_LAYER: [{"lat": 47.0, "lon": 8.0}]}) | {PICK_MODE_KEY: None, "origin_query": "x"}
    apply_map_pick(no_mode)
    assert no_mode["origin_query"] == "x"


def test_app_runs_in_pick_mode(offline_app: AppTest) -> None:
    at = offline_app.run()
    at.session_state[PICK_MODE_KEY] = "origin_query"
    at.run()
    assert not at.exception
    assert any("Tap the map to set the start" in c.value for c in at.main.caption)


# --- language switch --------------------------------------------------------------------


def test_texts_follow_the_language(monkeypatch: pytest.MonkeyPatch) -> None:
    assert language.DEFAULT_LANGUAGE == "en"
    assert language.tr("Ziel", "Destination") == "Destination"  # English by default
    assert backend.status_label("good") == "Plenty of space"
    assert transfers_text(2) == "2 changes"
    assert savings_items({"minutes": 6, "percent": 30})[0] == ("6 min", "Time saved")
    assert [priority_label(key) for key in PRIORITY_LABELS] == ["Balanced", "Fastest", "Cheapest", "Most spaces"]
    assert [text for text, _ in nav_links()] == ["Map", "Forecast", "About"]
    assert options_summary(8.0, 2.5, 20) == "Up to CHF 8.00/h · 2.5 h parking · max. 20 min walk"
    monkeypatch.setattr(language, "current_language", lambda: "de")  # the user clicked "DE"
    assert language.tr("Ziel", "Destination") == "Ziel"
    assert backend.status_label("good") == "Gut verfügbar"
    assert transfers_text(2) == "2 Umstiege"
    assert savings_items({"minutes": 6, "percent": 30})[0] == ("6 Min.", "Zeitersparnis")
    assert "Parkdauer von 2.5 Stunden" in footnote(2.5)
    table = garage_table(_table(_ranked(garage_id="a", name="A")), recommended_id="a", max_price_chf=5.0)
    assert list(table.columns)[:2] == ["Parkhaus", "Verfügbarkeit"] and table["Hinweis"].iloc[0] == "★ Empfehlung"
    assert [priority_label(key) for key in PRIORITY_LABELS] == ["Ausgewogen", "Schnellste", "Günstigste", "Meiste Plätze"]
    assert [text for text, _ in nav_links()] == ["Karte", "Prognose", "Über"]
    assert options_summary(8.0, 2, 20) == "Bis CHF 8.00/h · 2 h parkieren · max. 20 min zu Fuss"


def test_app_switches_to_german_and_keeps_the_inputs(offline_app: AppTest) -> None:
    at = offline_app.run()
    next(s for s in at.slider if s.label == "Max. walk to the destination").set_value(10).run()
    _priority(at).set_value("cheapest").run()
    next(g for g in at.get("button_group") if g.key == language.LANGUAGE_KEY).set_value("de").run()  # click "DE"
    assert not at.exception
    assert at.session_state[language.LANGUAGE_KEY] == "de"
    assert at.session_state["priority"] == "cheapest"  # the control keeps its choice although its labels changed
    assert "Wähle deine Stadt. Gib dein Ziel ein." in _hero(at)
    assert "Lass künstliche Intelligenz deinen Parkplatz finden." in _hero(at)
    assert [t.label for t in at.tabs] == ["Belegungsprognose", "Auto oder ÖV", "Alle Parkhäuser"]
    assert at.button(key=SUBMIT_KEY).label == "Parkplatz finden"
    # The slider is recognised by its key, so the new label does not reset its value.
    assert next(s for s in at.slider if s.label == "Max. Fussweg zum Ziel").value == 10
    assert at.session_state["ranking"]["walk_min"].iloc[0] <= 10


def test_app_shows_no_price_for_public_transport(offline_app: AppTest, monkeypatch: pytest.MonkeyPatch) -> None:
    def fake(origin, destination, departure, arrive_by=False):
        return {"duration_min": 25, "transfers": 1, "departure": departure, "arrival": departure + timedelta(minutes=25),
                "sections": []}

    monkeypatch.setattr(transit_api, "get_transit_options", fake)
    at = offline_app.run()
    assert not at.exception
    # The car card shows its parking costs, the public transport card shows no price at all.
    assert "Parking costs" in _text(_blocks(at, "mode_card_car")[0])
    transit_card = _text(_blocks(at, "mode_card_transit")[0])
    assert "Parking costs" not in transit_card and "CHF" not in transit_card


# --- light and dark theme ----------------------------------------------------------------


def test_both_palettes_have_the_same_colours_as_the_config() -> None:
    """theme.py and .streamlit/config.toml must describe the same two palettes."""
    with open(Path(__file__).parent.parent / ".streamlit" / "config.toml", "rb") as file:
        config_theme = tomllib.load(file)["theme"]
    assert "base" not in config_theme  # otherwise Streamlit cannot switch between light and dark
    assert set(theme.DARK) == set(theme.LIGHT)
    for name, palette in [("dark", theme.DARK), ("light", theme.LIGHT)]:
        section = config_theme[name]
        assert section["backgroundColor"] == palette["background"]
        assert section["secondaryBackgroundColor"] == palette["surface"]
        assert section["primaryColor"] == palette["accent"]
        assert section["textColor"] == palette["text"]
        assert section["borderColor"] == palette["border"]
        assert section["greenColor"] == palette["available"]


def test_light_mode_uses_the_light_palette(monkeypatch: pytest.MonkeyPatch) -> None:
    assert theme.colors() == theme.DARK  # no browser in the tests: dark
    monkeypatch.setattr(theme, "is_light_mode", lambda: True)
    assert theme.colors() == theme.LIGHT
    assert backend.status_color("good") == theme.LIGHT["available"]
    assert start_marker()[0] == (theme.LIGHT["marker"], 8)  # black ring on the light map
    data = map_data(_table(_ranked(free=200, garage_id="a")), DEST, None, 8)
    assert data["color"].iloc[0] == theme.LIGHT["available"]
    assert theme.LIGHT["text_muted"] in build_css(theme.LIGHT) and theme.DARK["text_muted"] not in build_css(theme.LIGHT)


def test_switch_url_goes_to_the_other_theme_and_keeps_the_trip(monkeypatch: pytest.MonkeyPatch) -> None:
    to_light = parse_qs(urlparse(theme.switch_url("en", "Bahnhof Oerlikon, Zürich", "")).query)
    assert to_light == {"embed_options": ["light_theme"], "lang": ["en"], "from": ["Bahnhof Oerlikon, Zürich"]}
    assert "city=basel" in theme.switch_url("en", "", "", "basel")  # the chosen city goes along, too
    monkeypatch.setattr(theme, "is_light_mode", lambda: True)
    assert "embed_options=dark_theme" in theme.switch_url("de", "a", "b")


def test_app_takes_language_and_addresses_from_the_address(offline_app: AppTest) -> None:
    """After the light / dark switch reloaded the page, the trip is still there."""
    offline_app.query_params["lang"] = "de"
    offline_app.query_params["to"] = "47.39, 8.515"
    at = offline_app.run()
    assert not at.exception
    assert at.session_state[language.LANGUAGE_KEY] == "de"
    assert at.session_state["destination_query"] == "47.39, 8.515"
    assert at.session_state["origin_query"] == "Bahnhof Oerlikon, Zürich"  # not in the address: the default
    assert "Lass künstliche Intelligenz deinen Parkplatz finden." in _hero(at)  # German from the first drawing on
    switch = [m.value for m in at.main.markdown if "pk-theme-switch" in m.value]
    assert len(switch) == 1 and "embed_options=light_theme" in switch[0] and "lang=de" in switch[0]


# --- logo ----------------------------------------------------------------------------------


def test_logo_follows_the_theme(monkeypatch: pytest.MonkeyPatch) -> None:
    assert logo_path() == STATIC_DIR / LOGO_DARK_MODE  # no browser in the tests: dark theme, light letters
    monkeypatch.setattr(theme, "is_light_mode", lambda: True)
    assert logo_path() == STATIC_DIR / LOGO_LIGHT_MODE  # dark letters on the white page
    for path in [STATIC_DIR / LOGO_LIGHT_MODE, STATIC_DIR / LOGO_DARK_MODE, ICON_PATH]:
        assert path.read_bytes().startswith(b"\x89PNG")  # the file is there and is a picture
    # Streamlit only serves the folder "static" when this setting is on.
    with open(Path(__file__).parent.parent / ".streamlit" / "config.toml", "rb") as file:
        assert tomllib.load(file)["server"]["enableStaticServing"] is True


def test_logo_is_sent_as_an_address(monkeypatch: pytest.MonkeyPatch) -> None:
    # As an address, Streamlit does not shrink the picture, so it stays sharp on retina screens.
    assert logo_url() == "/app/static/" + LOGO_DARK_MODE
    monkeypatch.setattr(theme, "is_light_mode", lambda: True)
    assert logo_url() == "/app/static/" + LOGO_LIGHT_MODE


# --- city switch, hero and overview (redesign) ------------------------------------------------


def test_every_city_has_a_photo_with_a_credit() -> None:
    for city, details in cities.CITIES.items():
        photo = cities.PHOTO_DIR / (city + ".jpg")
        assert photo.read_bytes().startswith(b"\xff\xd8")  # the file is there and is a JPEG picture
        assert photo.stat().st_size < 400_000  # small enough for a fast page
        assert details["author"] and details["licence"].startswith(("CC BY", "CC0", "Public domain"))
        assert details["source"].startswith("https://commons.wikimedia.org/wiki/File:")
        assert cities.photo_url(city) == "app/static/cities/" + city + ".jpg"
    assert cities.has_live_data("zurich") and cities.has_live_data("basel") and not cities.has_live_data("bern")
    assert not cities.has_forecast("zurich") and not cities.has_forecast("basel")  # no model files in the tests
    sources = (cities.PHOTO_DIR / "SOURCES.md").read_text(encoding="utf-8")
    for details in cities.CITIES.values():
        assert details["source"] in sources  # every photo is documented


def test_hero_shows_the_photo_of_the_city_and_falls_back_without_it(monkeypatch: pytest.MonkeyPatch) -> None:
    css = build_css(theme.DARK)
    # The CSS puts the photo behind the hero with the key "hero_city_bern".
    assert ".st-key-hero_city_bern::before { background-image: url('app/static/cities/bern.jpg')" in css
    credit = photo_credit_markdown("bern")
    assert "Daniel Kraft" in credit and "CC BY\\-SA 3\\.0" in credit  # the photo credit (Markdown link)
    assert "(<https://commons.wikimedia.org/wiki/File:" in credit
    # Every city has its own animation name in the CSS, so the photo fades in again after a switch.
    for city in cities.CITIES:
        assert f"@keyframes pk-photo-{city}" in css and f"@keyframes pk-rise-{city}" in css
    # Missing photo file: no photo and no credit, the plain dark background of the hero is shown.
    monkeypatch.setattr(cities, "PHOTO_DIR", Path("/nonexistent"))
    assert "hero_city_bern::before" not in build_css(theme.DARK) and photo_credit_markdown("bern") == ""


def test_app_city_switch_changes_the_hero(offline_app: AppTest) -> None:
    at = offline_app.run()
    assert _hero(at).startswith("hero_city_zurich") and at.tabs  # Zurich: hero, search and results
    at.selectbox(key=cities.CITY_KEY).set_value("bern").run()
    assert not at.exception
    assert _hero(at).startswith("hero_city_bern") and at.title[0].value == "Bern"
    # No live data for Bern: a "coming soon" note instead of garages of another city.
    page = _text(at.main)
    assert "Parkitunity is coming to Bern" in page
    assert not at.tabs and "Recommended car parks" not in page
    assert len(at.get("image")) == 2  # the footer is still there
    at.button(key="show_default_city").click().run()  # back to Zurich
    assert at.session_state[cities.CITY_KEY] == "zurich" and _hero(at).startswith("hero_city_zurich") and at.tabs


def test_app_switch_to_a_live_city_uses_its_trip(offline_app: AppTest) -> None:
    """Basel has live data: the search is filled with a trip in Basel, and there is no Zurich forecast promise."""
    at = offline_app.run()
    at.selectbox(key=cities.CITY_KEY).set_value("basel").run()
    assert not at.exception
    assert _hero(at).startswith("hero_city_basel") and "ML forecasts" not in _hero(at)
    assert at.session_state["origin_query"] == "Bahnhof SBB, Basel"
    assert at.session_state["destination_query"] == "Marktplatz, Basel"
    assert "Basel right now" in _text(at.main)  # overview of Basel (offline: no garages)


def test_city_switch_text_is_the_same_in_both_languages(monkeypatch: pytest.MonkeyPatch) -> None:
    """Streamlit remembers the chosen city by its text, so the text must not change with the language."""
    english = [cities.city_option(city) for city in cities.CITIES]
    monkeypatch.setattr(language, "current_language", lambda: "de")
    german = [cities.city_option(city) for city in cities.CITIES]
    assert german == english == ["Zürich", "Basel", "Bern", "Genève", "St. Gallen", "Winterthur"]
    assert len(set(english)) == len(english)  # no two cities with the same text
    assert cities.city_name("geneva") == "Genf"  # the rest of the page still uses the German name


def test_app_language_switch_keeps_the_city(offline_app: AppTest) -> None:
    """Switching DE -> EN -> DE used to end in KeyError: 'Zurich' (the city switch had other texts in German)."""
    at = offline_app.run()
    at.selectbox(key=cities.CITY_KEY).set_value("geneva").run()
    for code, city_title in [("de", "Genf"), ("en", "Geneva"), ("de", "Genf")]:
        next(g for g in at.get("button_group") if g.key == language.LANGUAGE_KEY).set_value(code).run()
        assert not at.exception
        assert at.session_state[cities.CITY_KEY] == "geneva" and at.title[0].value == city_title
        # The language switch is no city switch: the trip in Geneva is kept.
        assert at.session_state["origin_query"] == "Gare Cornavin, Genève"


def test_city_key_repairs_old_texts_of_the_city_switch() -> None:
    assert cities.city_key("basel") == "basel"
    assert cities.city_key("Zurich") == "zurich"  # the old English text of the switch
    assert cities.city_key("Zürich") == cities.city_key("ZÜRICH ") == "zurich"
    assert cities.city_key("Genf") == cities.city_key("Genève") == "geneva"
    assert cities.city_key("Atlantis") == cities.city_key(None) == cities.DEFAULT_CITY


def test_app_repairs_an_old_city_text_in_the_session(offline_app: AppTest) -> None:
    """A tab opened before the fix still sent "Zurich": the page crashed with KeyError: 'Zurich' before the overview."""
    offline_app.session_state[cities.CITY_KEY] = "Zurich"
    at = offline_app.run()
    assert not at.exception
    assert at.session_state[cities.CITY_KEY] == "zurich" and _hero(at).startswith("hero_city_zurich")
    assert "Zurich right now" in _text(at.main)  # the overview is drawn


def test_app_takes_the_city_from_the_address(offline_app: AppTest) -> None:
    """After the light / dark switch reloaded the page, the city is still the chosen one."""
    offline_app.query_params["city"] = "st-gallen"
    at = offline_app.run()
    assert not at.exception
    assert at.session_state[cities.CITY_KEY] == "st-gallen" and _hero(at).startswith("hero_city_st-gallen")
    switch = [m.value for m in at.main.markdown if "pk-theme-switch" in m.value]
    assert "city=st-gallen" in switch[0]


def test_summarize_garages() -> None:
    garages = pd.DataFrame({
        "garage_id": ["a", "b", "c"], "name": ["A", "B", "Parkhaus C"], "lat": [47.37] * 3, "lon": [8.54] * 3,
        "capacity": [100, 300, 200], "free_now": [0, 120, 30], "price_per_hour": [1.0, 3.0, 3.0],
        "updated_at": [pd.Timestamp("2026-12-03 13:05", tz="UTC"), None, pd.Timestamp("2026-12-03 13:10", tz="UTC")],
    })
    summary = backend.summarize_garages(garages)
    assert summary["count"] == 3 and summary["free"] == 150 and summary["capacity"] == 600
    assert summary["occupied_percent"] == 75  # 450 of 600 spaces are taken
    # "A" is cheaper but full; of the two at CHF 3.00, B has more free spaces.
    assert summary["cheapest"] == {"name": "Parkhaus B", "price": 3.0}
    assert f"{summary['updated_at']:%H:%M}" == "14:10"  # newest measurement, Zurich time
    assert summary["example_data"] is False


def _overview_page(summary: dict) -> None:
    """A small test page with only the overview cards and the live note (for AppTest.from_function)."""
    from src.ui.overview import render_live_badge, render_stats

    render_live_badge(summary)
    render_stats(summary)


def test_overview_cards_show_the_key_figures() -> None:
    summary = {"count": 34, "free": 5210, "capacity": 9800, "occupied_percent": 47,
               "cheapest": {"name": "Parkhaus Accu", "price": 2.0}, "updated_at": None, "example_data": False}
    at = AppTest.from_function(_overview_page, args=(summary,), default_timeout=30).run()
    assert not at.exception
    assert [card.key for card in _blocks(at, "stat_")] == ["stat_free", "stat_garages", "stat_price", "stat_occupancy"]
    page = _text(at.main)
    assert "5’210" in page and "9’800" in page and "CHF 2.00" in page and "Parkhaus Accu" in page
    assert "34" in _text(_blocks(at, "stat_garages")[0]) and "47 :small[%]" in _text(_blocks(at, "stat_occupancy")[0])
    assert at.get("progress")[0].value == 47  # the occupancy bar
    assert _blocks(at, "live_badge") and "Live" in page
    assert thousands(1234567) == "1’234’567"
    example = AppTest.from_function(_overview_page, args=(summary | {"example_data": True},), default_timeout=30).run()
    assert "Example values" in _text(example.main) and _blocks(example, "live_badge_off")  # orange dot


def test_garage_card_shows_free_spaces_of_all_spaces() -> None:
    assert free_markdown(230, 600) == ":green[**230**] / 600 free on arrival"
    assert free_markdown(5, 600).startswith(":red[**5**]")  # the colour follows the free spaces
    assert share_free(230, 600) == 38 and share_free(10, float("nan")) == 0 and share_free(700, 600) == 100
    assert "free now" in free_markdown(230, 600, has_forecast=False)  # a city without ML forecast
    assert "No ML forecast for Geneva" in no_forecast_note("geneva")
    assert " / " not in free_markdown(5, float("nan"))  # unknown capacity: only the free spaces


# --- which cities have an ML forecast ----------------------------------------------------------


def test_has_forecast_follows_the_model_files(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(predict, "has_model", lambda city: city in ["zurich", "basel"])
    assert cities.has_forecast("zurich") and cities.has_forecast("basel") and not cities.has_forecast("geneva")
    assert cities.forecast_cities() == ["zurich", "basel"]  # Bern has no live data, so it is in neither list
    assert cities.cities_without_forecast() == ["geneva", "st-gallen", "winterthur"]
    assert cities.join_names(["zurich"]) == "Zurich" and cities.join_names([]) == ""


def test_footer_names_the_cities_with_and_without_ml(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(predict, "has_model", lambda city: city in ["zurich", "basel"])
    text = ml_text()
    assert "For Zurich and Basel, a machine learning model predicts" in text
    assert "Geneva, St. Gallen and Winterthur have no ML model yet" in text
    monkeypatch.setattr(predict, "has_model", lambda city: city != "winterthur")
    assert "Winterthur has no ML model yet" in ml_text()  # one city: "has"
    monkeypatch.setattr(predict, "has_model", lambda city: False)  # no model trained at all
    assert ml_text() == "There is no machine learning model yet: all numbers show the current occupancy."


def test_hero_says_when_a_city_has_no_ml_forecast(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(predict, "has_model", lambda city: city in ["zurich", "basel"])
    assert "ML forecasts for the next hours" in hero_sub("basel")
    assert "There is no ML forecast here yet" in hero_sub("geneva")
    assert "There is no ML forecast here yet" not in hero_sub("basel")
