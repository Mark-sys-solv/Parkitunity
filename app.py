"""Parkitunity – Streamlit entry point.

AI use: This file was created with the help of Claude Code (Anthropic).
AI was used to structure the user interface, integrate the individual UI components and improve the layout.

Run with:  streamlit run app.py
This file only composes the UI; logic lives in ``src/``, cached data access
and dummy data in ``src/ui/backend.py``. The look is set in
``.streamlit/config.toml`` (light and dark theme), ``src/ui/theme.py`` (the same
colours for Python) and ``src/ui/styles.py`` (CSS).

Page from top to bottom:
    navigation bar (with the city switch) · hero with a photo of the city · search bar
    overview: the city right now (free spaces, car parks, cheapest, occupancy)
    map (left, 60 %)  |  recommended car parks (right, 40 %)
    details in tabs: forecast · car or public transport · all car parks
    footer
Cities without live data show the hero and a "coming soon" panel instead.

Streamlit runs this script from top to bottom again after every click; values
that must survive a rerun are kept in ``st.session_state``.
"""

import pandas as pd
import streamlit as st

from src.ml.predict import model_info
from src.recommendation.candidates import COLUMNS
from src.recommendation.mode_compare import compare_modes
from src.recommendation.parking_score import best_garage, rank_garages
from src.ui import backend
from src.ui.charts import render_mode_comparison
from src.ui.forecast import render_forecast
from src.ui.garage_cards import DETAILS_CLICKS_KEY, SCROLL_TO_DETAILS_KEY, render_garage_cards, render_list_header
from src.ui.cities import current_city, has_forecast, has_live_data, init_city
from src.ui.footer import render_footer
from src.ui.header import DETAILS_ANCHOR, ICON_PATH, RESULTS_ANCHOR, render_hero, render_nav
from src.ui.language import init_language, tr
from src.ui.map_view import (
    clicked_garage,
    render_garage_info,
    render_garage_table,
    render_legend,
    render_map,
    render_pick_hint,
    render_pick_mode,
)
from src.ui.mode_cards import render_mode_cards, verdict_text
from src.ui.overview import render_coming_soon, render_overview, render_section_head
from src.ui.priority import render_priority
from src.ui.search import SCROLL_TO_MAP_KEY, SUBMIT_KEY, init_search_state, render_search, scroll_to_results
from src.ui.styles import inject_styles
from src.ui.text import plain

st.set_page_config(page_title="Parkitunity – Less searching. More arriving.", page_icon=ICON_PATH, layout="wide")
# Start values of this session (language, city and search fields) before anything is drawn: after the
# light / dark switch reloaded the page, they come from the address (see src/ui/theme.py).
init_language()
init_city()
init_search_state(current_city())  # without addresses in the address bar: the example trip of the city
inject_styles()  # the CSS uses the colours of the light or the dark palette

# --- Top: navigation, city hero and search bar -----------------------------------------
# All texts are written with tr("German", "English") (src/ui/language.py), so they follow
# the language switch in the navigation bar.
render_nav()
city = current_city()
render_hero(city)
if not has_live_data(city):
    # No live parking data for this city yet: a short note instead of the search, then the footer.
    render_coming_soon(city)
    render_footer(city)
    st.stop()  # the rest of the page needs live data, so stop drawing here

inputs = render_search(city)
trip_time = inputs["trip_time"]  # the departure, or the wanted arrival if the user chose "Arrival"
arrive_by = inputs["arrive_by"]
origin = inputs["origin"]
destination = inputs["destination"]

model = model_info()
with st.container(key="page_notes"):  # notes as wide as the search bar
    if model and model["data_source"] == "synthetic":
        st.warning(tr("Die Prognosen stammen von einem Modell, das mit **synthetischen** Daten trainiert wurde – "
                      "nur zur Entwicklung.",
                      "The forecasts come from a model trained on **synthetic** data – for development only."),
                   icon=":material/science:")
    if destination is None:
        st.info(tr("Gib oben ein Ziel ein, das gefunden wird, oder setze es auf der Karte – dann erscheint die Empfehlung.",
                   "Enter a destination above that can be found, or set it on the map – "
                   "then the recommendation appears."),
                icon=":material/location_on:")

# After "Find parking" the page scrolls down to the results, so the user sees that the search worked.
if st.session_state.get(SUBMIT_KEY) and destination is not None:
    scroll_to_results(RESULTS_ANCHOR)
# After "Set pin on map" in the search bar: scroll down to the map (once per click, like "Details" below).
# AI citation: added with Claude Code (Anthropic) on 2026-12-08.
if st.session_state.pop(SCROLL_TO_MAP_KEY, False):
    scroll_to_results(RESULTS_ANCHOR)
# After "Details" on a card: scroll down to the details, so the user sees where they opened.
# pop() reads the note and removes it, so the page scrolls only once per click.
# AI citation: added with Claude Code (Anthropic) on 2026-12-07.
if st.session_state.pop(SCROLL_TO_DETAILS_KEY, False):
    scroll_to_results(DETAILS_ANCHOR)

# --- Overview: the city right now --------------------------------------------------------
render_overview(city)

# --- Results: map on the left, the recommended car parks on the right -----------------
with st.container(key="results"):
    # The title is the target of the "Map" link in the navigation bar (anchor id "results").
    render_section_head("results", tr("Empfehlung", "Recommendation"),
                        tr("Karte und beste Parkhäuser", "Map and best car parks"), anchor_id=RESULTS_ANCHOR)
    map_col, list_col = st.columns([3, 2], gap="large")
with list_col:
    list_title = st.container()  # filled below, when the number of car parks is known
    priority = render_priority()

if destination is None:
    candidates = pd.DataFrame(columns=COLUMNS)  # no destination: no garages
else:
    origin_lat = None
    origin_lon = None
    if origin is not None:
        origin_lat = origin.lat
        origin_lon = origin.lon
    # Plain numbers and an ISO text instead of objects, so Streamlit can cache the result (backend.py).
    with list_col, st.spinner(tr("Berechne Prognosen …", "Calculating forecasts …")):
        candidates = backend.candidates(destination.lat, destination.lon, trip_time.isoformat(), origin_lat, origin_lon,
                                        city, arrive_by)
# Garages above the price limit are not ranked; they are only shown in grey.
too_expensive = candidates["price_per_hour"] > inputs["max_price_chf"]  # True/False for every garage
affordable = candidates[~too_expensive]  # "~" means "not": keep the garages that are not too expensive
ranking = rank_garages(affordable, priority, inputs["max_walk_min"], inputs["enough_spots"])
st.session_state["ranking"] = ranking  # garage_cards.py reads the ranking from here
best = best_garage(ranking)
best_id = None
if best:
    best_id = best["garage_id"]
# All garages to show: the ranking first, then the ones above the price limit.
shown = ranking
if too_expensive.any():
    shown = pd.concat([ranking, candidates[too_expensive]], ignore_index=True)
by_id = {}  # garage id -> row of the table
for garage in shown.to_dict("records"):
    by_id[garage["garage_id"]] = garage

comparison = None
if inputs["show_transit"] and destination and origin:
    with list_col, st.spinner(tr("Vergleiche mit dem ÖV …", "Comparing with public transport …")):
        transit = backend.transit(origin, destination, trip_time, arrive_by)
    comparison = compare_modes(best, transit, inputs["parking_hours"])  # the faster option is recommended

# The selected car park: blue ring on the map, blue outline in the list, shown in the forecast.
# It follows the recommendation whenever the trip or the priority changes; a manual choice is kept otherwise.
clicked_id = clicked_garage()  # the map remembers its last click, so we know it before drawing the map
selected_id = None
if by_id:
    ids = list(by_id)
    # Everything that changes the ranking: when one of these values changes, rank 1 is selected again.
    context = (destination.lat, destination.lon, trip_time.isoformat(), arrive_by, inputs["max_price_chf"],
               inputs["origin_query"], priority, inputs["max_walk_min"], inputs["enough_spots"])
    if st.session_state.get("_selection_context") != context or st.session_state.get("selected_garage") not in ids:
        st.session_state["selected_garage"] = best_id or ids[0]
        st.session_state["_selection_context"] = context
    # A newly clicked garage on the map is selected, too.
    if clicked_id in by_id and clicked_id != st.session_state.get("_last_map_click"):
        st.session_state["selected_garage"] = clicked_id
    st.session_state["_last_map_click"] = clicked_id
    selected_id = st.session_state["selected_garage"]

with list_title:
    render_list_header(len(ranking))
with list_col:
    if destination:
        if best and best["walk_min"] > inputs["max_walk_min"]:
            max_walk = inputs["max_walk_min"]
            walk = best["walk_min"]
            st.warning(tr(f"Kein Parkhaus mit genügend freien Plätzen liegt höchstens {max_walk} min zu Fuss vom Ziel – "
                          f"der Vorschlag ist {walk} min entfernt.",
                          f"No car park with enough free spaces is within a {max_walk} min walk of the destination – "
                          f"the suggestion is {walk} min away."), icon=":material/directions_walk:")
        render_garage_cards(selected_id, city)
    verdict = None
    if comparison:
        verdict = verdict_text(comparison)
    if verdict:
        with st.container(key="verdict"):
            # A link to "#details" only scrolls down to the comparison (same tab).
            st.markdown(f"{plain(verdict)} [{plain(tr('Vergleich ansehen', 'See comparison'))}](#{DETAILS_ANCHOR})")

with map_col:
    map_box = st.container()  # the map is drawn here, above the legend, once the pick mode is known
    with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
        render_legend()
        pick_target = render_pick_mode()
    render_pick_hint(pick_target, city)
    # Before a destination is entered, the map shows all car parks with their free spaces right now.
    map_garages = shown
    if destination is None:
        map_garages = backend.live_garages(city)
        map_garages["free_at_arrival"] = map_garages["free_now"]  # the map colours the dots by this column
    with map_box:
        render_map(map_garages, destination, best_id, inputs["max_price_chf"], origin, pick_target, selected_id, city)
    if clicked_id in by_id:
        render_garage_info(by_id[clicked_id], best_id, inputs["max_price_chf"], has_forecast(city))

# --- Details: one tab at a time (progressive disclosure) ------------------------------
if by_id:
    with st.container(key="details"):
        render_section_head("details", "Details", tr("Prognose und Vergleich", "Forecast and comparison"),
                            anchor_id=DETAILS_ANCHOR)
        forecast_tab, compare_tab, table_tab = st.tabs(
            [tr("Belegungsprognose", "Occupancy forecast"), tr("Auto oder ÖV", "Car or public transport"),
             tr("Alle Parkhäuser", "All car parks")],
            # A new key after every "Details" click opens the first tab, the forecast (see select_garage).
            key=f"detail_tabs_{st.session_state.get(DETAILS_CLICKS_KEY, 0)}",
        )
        with forecast_tab:
            render_forecast(by_id, city)
        with compare_tab:
            if comparison:
                arrival = None  # None: the user gave a departure time
                if arrive_by:
                    arrival = trip_time  # the cards then say when to leave
                render_mode_cards(comparison, origin, destination, inputs["origin_query"], inputs["destination_query"],
                                  inputs["parking_hours"], arrival)
                render_mode_comparison(comparison)
            elif not inputs["show_transit"]:
                st.info(tr("Der ÖV-Vergleich ist ausgeschaltet. Du kannst ihn oben unter „Optionen“ einschalten.",
                           "The public transport comparison is turned off. You can turn it on above under “Options”."),
                        icon=":material/train:")
            else:
                st.info(tr("Für den Vergleich mit dem ÖV braucht es einen Startpunkt, der gefunden wird.",
                           "The comparison with public transport needs a start point that can be found."),
                        icon=":material/train:")
        with table_tab:
            render_garage_table(shown, best_id, inputs["max_price_chf"], has_forecast(city))

# --- Footer -----------------------------------------------------------------------------
render_footer(city)
