"""Parkitunity – Streamlit entry point.

Run with:  streamlit run app.py
This file only composes the UI; logic lives in ``src/``, cached data access
and dummy data in ``src/ui/backend.py``. The look is set in
``.streamlit/config.toml`` (light and dark theme), ``src/ui/theme.py`` (the same
colours for Python) and ``src/ui/styles.py`` (CSS).

Page from top to bottom:
    navigation bar · hero · search bar
    map (left, 60 %)  |  recommended car parks (right, 40 %)
    details in tabs: forecast · car or public transport · all car parks
    footer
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
from src.ui.garage_cards import render_garage_cards, render_list_header
from src.ui.header import (
    ABOUT_ANCHOR,
    DETAILS_ANCHOR,
    ICON_PATH,
    RESULTS_ANCHOR,
    anchor,
    logo_html,
    render_hero,
    render_nav,
)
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
from src.ui.priority import render_priority
from src.ui.search import init_search_state, render_search
from src.ui.styles import inject_styles

st.set_page_config(page_title="Parkitunity – Less searching. More arriving.", page_icon=ICON_PATH, layout="wide")
# Start values of this session (language and search fields) before anything is drawn: after the
# light / dark switch reloaded the page, they come from the address (see src/ui/theme.py).
init_language()
init_search_state()
inject_styles()  # the CSS uses the colours of the light or the dark palette

# --- Top: navigation, hero and search bar --------------------------------------------
# All texts are written with tr("German", "English") (src/ui/language.py), so they follow
# the language switch in the navigation bar.
render_nav()
render_hero()
inputs = render_search()
departure = inputs["departure_time"]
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

# --- Results: map on the left, the recommended car parks on the right -----------------
anchor(RESULTS_ANCHOR)
with st.container(key="results"):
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
    with list_col, st.spinner(tr("Berechne Prognosen …", "Calculating forecasts …")):
        candidates = backend.candidates(destination.lat, destination.lon, departure.isoformat(), origin_lat, origin_lon)
# Garages above the price limit are not ranked; they are only shown in grey.
too_expensive = candidates["price_per_hour"] > inputs["max_price_chf"]
ranking = rank_garages(candidates[~too_expensive], priority, inputs["max_walk_min"], inputs["enough_spots"])
st.session_state["ranking"] = ranking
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
        transit = backend.transit(origin, destination, departure)
    comparison = compare_modes(best, transit, inputs["parking_hours"])  # the faster option is recommended

# The selected car park: blue ring on the map, blue outline in the list, shown in the forecast.
# It follows the recommendation whenever the trip or the priority changes; a manual choice is kept otherwise.
clicked_id = clicked_garage()  # the map remembers its last click, so we know it before drawing the map
selected_id = None
if by_id:
    ids = list(by_id)
    context = (destination.lat, destination.lon, departure.isoformat(), inputs["max_price_chf"],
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
        render_garage_cards(selected_id)
    verdict = None
    if comparison:
        verdict = verdict_text(comparison)
    if verdict:
        with st.container(key="verdict"):
            st.markdown(f'<div class="pk-verdict">{verdict} '
                        f'<a href="#{DETAILS_ANCHOR}" target="_self">{tr("Vergleich ansehen", "See comparison")}</a></div>',
                        unsafe_allow_html=True)

with map_col:
    map_box = st.container()  # the map is drawn here, above the legend, once the pick mode is known
    with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
        render_legend()
        pick_target = render_pick_mode()
    render_pick_hint(pick_target)
    with map_box:
        render_map(shown, destination, best_id, inputs["max_price_chf"], origin, pick_target, selected_id)
    if clicked_id in by_id:
        render_garage_info(by_id[clicked_id], best_id, inputs["max_price_chf"])

# --- Details: one tab at a time (progressive disclosure) ------------------------------
anchor(DETAILS_ANCHOR)
if by_id:
    with st.container(key="details"):
        forecast_tab, compare_tab, table_tab = st.tabs(
            [tr("Belegungsprognose", "Occupancy forecast"), tr("Auto oder ÖV", "Car or public transport"),
             tr("Alle Parkhäuser", "All car parks")],
            key="detail_tabs",
        )
        with forecast_tab:
            render_forecast(by_id)
        with compare_tab:
            if comparison:
                render_mode_cards(comparison, origin, destination, inputs["origin_query"], inputs["destination_query"],
                                  inputs["parking_hours"])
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
            render_garage_table(shown, best_id, inputs["max_price_chf"])

# --- Footer -----------------------------------------------------------------------------
anchor(ABOUT_ANCHOR)
notes = [tr("Belegung: PLS Zürich via ParkenDD (CC-0)", "Occupancy: PLS Zürich via ParkenDD (CC-0)"),
         tr("ÖV: transport.opendata.ch", "Public transport: transport.opendata.ch")]
if backend.prices_are_placeholders():
    notes.append(tr("Preise: Platzhalter", "Prices: placeholders"))
notes.append(tr("Adresssuche: © OpenStreetMap-Mitwirkende (Nominatim)",
                "Address search: © OpenStreetMap contributors (Nominatim)"))
if backend.uses_synthetic_db():
    notes.append(tr("Messverlauf: synthetische Daten", "Measurement history: synthetic data"))
with st.container(key="footer"):
    st.markdown(logo_html(), unsafe_allow_html=True)
    st.markdown(
        '<div class="pk-footer-text">'
        + tr("Parkitunity vergleicht die Parkhäuser der Stadt Zürich mit dem Weg zu deinem Ziel. Wie viele Plätze bei "
             "deiner Ankunft frei sind, sagt ein Machine-Learning-Modell aus dem bisherigen Belegungsverlauf jedes "
             "Parkhauses voraus.",
             "Parkitunity compares the car parks of the city of Zurich with the way to your destination. A machine "
             "learning model predicts from the occupancy history of each car park how many spaces will be free "
             "when you arrive.")
        + "</div>",
        unsafe_allow_html=True,
    )
    st.caption(" · ".join(notes))
