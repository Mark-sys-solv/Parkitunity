"""Search bar at the top of the page: where from, where to and when.

The four trip fields are in a form (``st.form``): the page only recalculates
when the user presses "Find parking" (or Enter). The secondary settings
(price limit, parking time, walk, free spaces, public transport) are in an
"Options" popover below; they apply at once.
"""

from datetime import datetime, timedelta
from typing import TypedDict

import streamlit as st

from src import config
from src.models import Location
from src.ui import backend, cities
from src.ui.language import tr
from src.ui.theme import start_value

# Session state key of a search field -> name of the URL parameter that brings its text back
# after the light / dark switch reloaded the page (see theme.switch_url).
_URL_NAMES = {"origin_query": "from", "destination_query": "to"}
MAX_PRICE_CHF = 8.0
SEARCH_FORM_KEY = "trip_search"
SUBMIT_KEY = "search_submit"  # key of the "Find parking" button


class TripInputs(TypedDict):
    """Everything the user entered."""

    origin_query: str  # text typed as start point
    destination_query: str  # text typed as destination
    origin: Location | None  # geocoded start point (None = not found / empty)
    destination: Location | None  # geocoded destination (None = not found / empty)
    departure_time: datetime  # when the trip starts; timezone-aware, Europe/Zurich
    max_price_chf: float
    max_walk_min: int  # longest acceptable walk from the garage to the destination
    parking_hours: float  # length of stay
    enough_spots: int  # more free spots than this make no difference
    show_transit: bool


def render_search(city: str = cities.DEFAULT_CITY) -> TripInputs:
    """Render the search bar and the options; return all inputs.

    Every input has a ``key``: Streamlit then recognises it by the key and not
    by its label, so switching the language does not reset the values.
    """
    init_search_state(city)
    with st.container(key="search_card"):
        _render_trip_form()
        with st.container(horizontal=True, vertical_alignment="center", gap="small", key="search_options"):
            st.button(tr("Jetzt losfahren", "Leave now"), key="departure_now", on_click=reset_departure_time,
                      type="tertiary", icon=":material/schedule:",
                      help=tr("Abfahrt auf jetzt setzen", "Set the departure to now"))
            with st.popover(tr("Optionen", "Options"), icon=":material/tune:", type="tertiary"):
                options = _render_options(city)
            st.caption(options_summary(options["max_price_chf"], options["parking_hours"], options["max_walk_min"]))

    departure = datetime.combine(
        st.session_state["departure_date"], st.session_state["departure_clock"], tzinfo=backend.TZ
    )
    # Address search for the last submitted texts; problems are shown right below the search bar.
    with st.container(key="search_messages"):
        origin = _find("origin_query", tr("Bitte gib einen Startpunkt ein.", "Please enter a start point."), city)
        destination = _find("destination_query", tr("Bitte gib ein Ziel ein.", "Please enter a destination."), city)
    return {
        "origin_query": st.session_state["origin_query"],
        "destination_query": st.session_state["destination_query"],
        "origin": origin,
        "destination": destination,
        "departure_time": departure,
        **options,
    }


def _render_trip_form() -> None:
    """One row: start, destination, date, time and the blue "Find parking" button."""
    with st.form(SEARCH_FORM_KEY, border=False):
        origin_col, destination_col, date_col, time_col, button_col = st.columns(
            [3, 3, 1.6, 1.2, 1.5], vertical_alignment="bottom"
        )
        # Coordinates also work, e.g. "47.3697, 8.5391" (that is what a click on the map fills in).
        hint = tr("Adresse, Ort oder Koordinaten", "Address, place or coordinates")
        origin_col.text_input(tr("Von", "From"), key="origin_query", placeholder=hint)
        destination_col.text_input(tr("Nach", "To"), key="destination_query", placeholder=hint)
        date_col.date_input(tr("Datum", "Date"), key="departure_date", format="DD.MM.YYYY")
        time_col.time_input(tr("Abfahrt", "Departure"), key="departure_clock", step=timedelta(minutes=5))
        button_col.form_submit_button(tr("Parkplatz finden", "Find parking"), key=SUBMIT_KEY, type="primary",
                                      width="stretch")


def _render_options(city: str) -> dict:
    """The sliders and the toggle inside the "Options" popover."""
    max_price = st.slider(
        tr("Max. Preis pro Stunde", "Max. price per hour"),
        min_value=1.0,
        max_value=MAX_PRICE_CHF,
        value=MAX_PRICE_CHF,
        step=0.5,
        format="CHF %.2f",
        key="max_price",
    )
    if backend.prices_known(city):
        checked = backend.prices_checked_on()
        st.caption(tr(f"Preis der 1. Stunde werktags, Stand {checked}.",
                      f"Price of the first hour on weekdays, as of {checked}."))
    else:
        st.caption(tr("Für diese Stadt sind keine Preise bekannt.", "No prices are known for this city."))

    low, high, step = config.PARKING_HOURS_RANGE
    parking_hours = st.slider(
        tr("Parkdauer", "Parking time"),
        min_value=low,
        max_value=high,
        value=config.DEFAULT_PARKING_HOURS,
        step=step,
        format="%.1f h",
        key="parking_hours",
    )
    low, high, step = config.MAX_WALK_RANGE
    max_walk = st.slider(
        tr("Max. Fussweg zum Ziel", "Max. walk to the destination"),
        min_value=low,
        max_value=high,
        value=config.DEFAULT_MAX_WALK_MIN,
        step=step,
        format="%d min",
        help=tr("Parkhäuser mit längerem Fussweg kommen ans Ende der Rangliste.",
                "Car parks with a longer walk go to the end of the ranking."),
        key="max_walk",
    )
    low, high, step = config.ENOUGH_SPOTS_RANGE
    enough_spots = st.slider(
        tr("So viele freie Plätze reichen mir", "This many free spaces are enough for me"),
        min_value=low,
        max_value=high,
        value=config.DEFAULT_ENOUGH_SPOTS,
        step=step,
        help=tr("Noch mehr freie Plätze verbessern die Bewertung eines Parkhauses nicht.",
                "Even more free spaces do not improve the score of a car park."),
        key="enough_spots",
    )
    show_transit = st.toggle(tr("Mit dem ÖV vergleichen", "Compare with public transport"), value=True,
                             key="show_transit")
    return {
        "max_price_chf": max_price,
        "max_walk_min": max_walk,
        "enough_spots": enough_spots,
        "parking_hours": parking_hours,
        "show_transit": show_transit,
    }


def options_summary(max_price_chf: float, parking_hours: float, max_walk_min: int) -> str:
    """Short text with the current options, e.g. "Bis CHF 8.00/h · 2 h parkieren · max. 20 min zu Fuss"."""
    return tr(f"Bis CHF {max_price_chf:.2f}/h · {parking_hours:g} h parkieren · max. {max_walk_min} min zu Fuss",
              f"Up to CHF {max_price_chf:.2f}/h · {parking_hours:g} h parking · max. {max_walk_min} min walk")


def _find(key: str, empty_message: str, city: str) -> Location | None:
    """Geocode the text of input ``key``; show a clear message if that fails.

    Args:
        key: Session state key of the text field.
        empty_message: Shown if the field is empty.
        city: Addresses in this city are preferred (e.g. "Bahnhofstrasse 1" in Basel, not in Zurich).
    """
    text = st.session_state[key].strip()
    if not text:
        st.warning(empty_message, icon=":material/location_on:")
        return None
    with st.spinner(tr("Suche Adresse …", "Looking up the address …")):
        location = backend.geocode(text, city)
    if location is None:
        st.error(
            tr(f"„{text}“ wurde nicht gefunden. Prüfe die Schreibweise oder ergänze den Ort, "
               f"z.B. „Bahnhofstrasse 1, {cities.city_name(city)}“.",
               f"“{text}” was not found. Check the spelling or add the town, "
               f"e.g. “Bahnhofstrasse 1, {cities.city_name(city)}”."),
            icon=":material/location_off:",
        )
    return location


def reset_departure_time() -> None:
    """Set the departure to now, rounded up to the next 5 minutes."""
    current = backend.now()
    # Add almost 5 minutes and cut off the seconds, then go back to the last multiple of 5.
    rounded = (current + timedelta(minutes=4, seconds=59)).replace(second=0, microsecond=0)
    rounded = rounded - timedelta(minutes=rounded.minute % 5)
    st.session_state["departure_date"] = rounded.date()
    st.session_state["departure_clock"] = rounded.time().replace(tzinfo=None)


def init_search_state(city: str = cities.DEFAULT_CITY) -> None:
    """Start values of the search fields, once per session (app.py calls it before anything is drawn).

    They live in session state so callbacks can change widget values. Without values in
    the address, the example trip of the city is used.
    """
    start, destination = cities.default_trip(city)
    defaults = {"origin_query": start, "destination_query": destination}
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = start_value(_URL_NAMES[key], value)
    if "departure_date" not in st.session_state:
        reset_departure_time()
