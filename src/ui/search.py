"""Search bar at the top of the page: where from, where to and when.

AI use: the status line of the found places and the scroll to the results were
added with Claude Code (Anthropic) on 2026-12-04, the departure / arrival switch
on 2026-12-09 (marked below). The initial version was created with the help of Claude Code
(Anthropic) to develop the search form, trip input fields and
additional user preferences.

The four trip fields are in a form (``st.form``): the page only recalculates
when the user presses "Find parking" (or Enter). Below the form, a switch says
whether the time is the departure or the wanted arrival at the destination.
The secondary settings (price limit, parking time, walk, free spaces, public
transport) are in an "Options" popover next to it; both apply at once.
"""

from datetime import datetime, timedelta
from typing import TypedDict

import streamlit as st

from src import config
from src.models import Location
from src.ui import backend, cities
from src.ui.language import tr
from src.ui.map_view import PICK_MODE_KEY
from src.ui.theme import start_value

# Session state key of a search field -> name of the URL parameter that brings its text back
# after the light / dark switch reloaded the page (see theme.switch_url).
_URL_NAMES = {"origin_query": "from", "destination_query": "to"}
MAX_PRICE_CHF = 8.0  # top of the price slider and its start value, so at first no garage is hidden
SEARCH_FORM_KEY = "trip_search"
SUBMIT_KEY = "search_submit"  # key of the "Find parking" button
TIME_MODE_KEY = "time_mode"  # key of the switch: "departure" or "arrival"


class TripInputs(TypedDict):
    """Everything the user entered (the keys are explained next to each field)."""

    origin_query: str  # text typed as start point
    destination_query: str  # text typed as destination
    origin: Location | None  # geocoded start point (None = not found / empty)
    destination: Location | None  # geocoded destination (None = not found / empty)
    trip_time: datetime  # departure, or the wanted arrival if arrive_by; timezone-aware, Europe/Zurich
    arrive_by: bool  # True: the user chose "Arrival", so trip_time is when they want to be at the destination
    max_price_chf: float
    max_walk_min: int  # longest acceptable walk from the garage to the destination
    parking_hours: float  # length of stay
    enough_spots: int  # more free spots than this make no difference
    show_transit: bool


def render_search(city: str = cities.DEFAULT_CITY) -> TripInputs:
    """Render the search bar and the options, and look up the two addresses.

    Every input has a ``key``: Streamlit then recognises it by the key and not
    by its label, so switching the language does not reset the values.

    Args:
        city: City key; addresses in this city are preferred.

    Returns:
        All inputs (see ``TripInputs``).
    """
    init_search_state(city)
    with st.container(key="search_card"):
        _render_trip_form()
        # Address search for the last submitted texts (cached, so this is fast after the first time).
        with st.spinner(tr("Suche Adresse …", "Looking up the address …")):
            origin = _lookup("origin_query", city)
            destination = _lookup("destination_query", city)
        _render_place_status(origin, destination, city)
        # Shortcut to "Set on the map" below the map, so users see this option right where they type.
        # AI citation: added with Claude Code (Anthropic) on 2026-12-08.
        st.button(tr("Pin auf der Karte setzen", "Set pin on map"), key="pick_on_map", type="tertiary",
                  icon=":material/map:", on_click=pick_on_map,
                  help=tr("Start oder Ziel durch Tippen auf die Karte setzen",
                          "Set the start or the destination by tapping the map"))
        with st.container(horizontal=True, vertical_alignment="center", gap="small", key="search_options"):
            # AI citation: added with Claude Code (Anthropic) on 2026-12-09.
            # The switch is outside the form, so the label of the time field changes at once.
            st.segmented_control(tr("Abfahrt oder Ankunft", "Departure or arrival"), ["departure", "arrival"],
                                 key=TIME_MODE_KEY, required=True, format_func=time_mode_label,
                                 label_visibility="collapsed")
            st.button(tr("Jetzt losfahren", "Leave now"), key="departure_now", on_click=reset_departure_time,
                      type="tertiary", icon=":material/schedule:",
                      help=tr("Abfahrt auf jetzt setzen", "Set the departure to now"))
            with st.popover(tr("Optionen", "Options"), icon=":material/tune:", type="tertiary"):
                options = _render_options(city)
            st.caption(options_summary(options["max_price_chf"], options["parking_hours"], options["max_walk_min"]))

    # The date and time fields keep their old keys ("departure_..."), also when they mean the arrival.
    trip_time = datetime.combine(
        st.session_state["departure_date"], st.session_state["departure_clock"], tzinfo=backend.TZ
    )
    # origin and destination were already looked up above (_lookup) and shown in the status line.
    inputs = {
        "origin_query": st.session_state["origin_query"],
        "destination_query": st.session_state["destination_query"],
        "origin": origin,
        "destination": destination,
        "trip_time": trip_time,
        "arrive_by": st.session_state[TIME_MODE_KEY] == "arrival",
    }
    inputs.update(options)  # add the keys of the options (max_price_chf, max_walk_min, parking_hours, ...)
    return inputs


def _render_trip_form() -> None:
    """One row: start, destination, date, time and the blue "Find parking" button."""
    with st.form(SEARCH_FORM_KEY, border=False):
        origin_col, destination_col, date_col, time_col, button_col = st.columns(
            [3, 3, 1.6, 1.2, 1.5], vertical_alignment="bottom"
        )
        # Coordinates also work, e.g. "47.3697, 8.5391" (that is what a click on the map fills in).
        # The hint avoids words like "Adresse"/"Address"/"Ort": Safari sees them and offers
        # to fill in your contact card. autocomplete="off" stops the old browser suggestions.
        hint = tr("z. B. Bahnhof oder Koordinaten", "e.g. train station or coordinates")
        origin_col.text_input(tr("Von", "From"), key="origin_query", placeholder=hint, autocomplete="off")
        destination_col.text_input(tr("Nach", "To"), key="destination_query", placeholder=hint,
                                   autocomplete="off")
        date_col.date_input(tr("Datum", "Date"), key="departure_date", format="DD.MM.YYYY")
        # "Departure" or "Arrival", whatever the switch below the form says.
        time_col.time_input(time_mode_label(st.session_state[TIME_MODE_KEY]), key="departure_clock",
                            step=timedelta(minutes=5))
        button_col.form_submit_button(tr("Parkplatz finden", "Find parking"), key=SUBMIT_KEY, type="primary",
                                      width="stretch")


def time_mode_label(mode: str) -> str:
    """Text for "departure" or "arrival": on the switch and as label of the time field.

    Args:
        mode: "departure" or "arrival".

    Returns:
        The text in the chosen language.
    """
    if mode == "arrival":
        return tr("Ankunft", "Arrival")
    return tr("Abfahrt", "Departure")


def _render_options(city: str) -> dict:
    """The sliders and the toggle inside the "Options" popover.

    Args:
        city: City key (to say whether prices are known).

    Returns:
        ``max_price_chf``, ``max_walk_min``, ``enough_spots``, ``parking_hours`` and ``show_transit``.
    """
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
    """Short text with the current options, e.g. "Bis CHF 8.00/h · 2 h parkieren · max. 20 min zu Fuss".

    Args:
        max_price_chf: Price limit.
        parking_hours: Length of stay.
        max_walk_min: Longest acceptable walk.

    Returns:
        The text in the chosen language.
    """
    return tr(f"Bis CHF {max_price_chf:.2f}/h · {parking_hours:g} h parkieren · max. {max_walk_min} min zu Fuss",
              f"Up to CHF {max_price_chf:.2f}/h · {parking_hours:g} h parking · max. {max_walk_min} min walk")


def _lookup(key: str, city: str) -> Location | None:
    """Geocode the text of input ``key``.

    Args:
        key: Session state key of the text field.
        city: Addresses in this city are preferred (e.g. "Bahnhofstrasse 1" in Basel, not in Zurich).

    Returns:
        The place, or ``None`` if the field is empty or the text was not found.
    """
    text = st.session_state[key].strip()
    if not text:
        return None
    return backend.geocode(text, city)


def _render_place_status(origin: Location | None, destination: Location | None, city: str) -> None:
    """One small line under the fields: which places were understood, and which were not.

    A found place gets a green check mark and its short name ("Von: Höschgasse, 8008 Zürich"),
    so the user sees what the app understood. An empty field or a text that was not found
    gets a small red note in the same line instead of a big error box; the tip how to fix it
    is in the line's "?" help.

    Args:
        origin: The found start, or None.
        destination: The found destination, or None.
        city: City key (used in the example of the tip).
    """
    # AI citation: added with Claude Code (Anthropic) on 2026-12-04.
    parts = []
    problem = False
    for key, location, label in [("origin_query", origin, tr("Von", "From")),
                                 ("destination_query", destination, tr("Nach", "To"))]:
        text = st.session_state[key].strip()
        if location is not None:
            parts.append(f":green[:material/check_circle:] {label}: **{location.name}**")
        elif not text:
            parts.append(f":red[:material/error: {label}: {tr('bitte eingeben', 'please enter a place')}]")
            problem = True
        else:
            not_found = tr(f"„{text}“ nicht gefunden", f"“{text}” not found")
            parts.append(f":red[:material/error: {label}: {not_found}]")
            problem = True
    tip = None
    if problem:
        example = f"Bahnhofstrasse 1, {cities.city_name(city)}"
        tip = tr(f"Prüfe die Schreibweise oder ergänze den Ort, z.B. „{example}“.",
                 f"Check the spelling or add the town, e.g. “{example}”.")
    with st.container(key="place_status"):
        st.caption("  ·  ".join(parts), help=tip)


SCROLL_TO_MAP_KEY = "scroll_to_map"  # True right after "Set pin on map": app.py scrolls down to the map


def pick_on_map() -> None:
    """Callback of "Set pin on map": choose the start on the map and scroll down to it.

    It selects "Start" in the toggle "Set on the map" below the map (the user can switch
    to "Destination" there) and asks app.py to scroll down to the map.

    AI citation: written with Claude Code (Anthropic) on 2026-12-08.
    """
    st.session_state[PICK_MODE_KEY] = "origin_query"  # the toggle below the map, set before it is drawn
    st.session_state[SCROLL_TO_MAP_KEY] = True


def scroll_to_results(anchor_id: str) -> None:
    """Scroll the page smoothly down to the heading with id ``anchor_id``.

    Used after "Find parking" and "Set pin on map" (to the results) and after "Details" on a
    card (to the details).
    Without it the new content appears below the visible part of the page and the user does
    not notice that the click worked. Streamlit has no command to scroll, so a small script is
    added with ``st.html``. Only call it in the run right after the button was pressed.

    Args:
        anchor_id: Id of the heading to scroll to.
    """
    # AI citation: added with Claude Code (Anthropic) on 2026-12-04.
    # The heading is drawn after this script, so it waits for it (every 100 ms, at most 5 s).
    # The counter makes every search a new element, so the browser runs the script again.
    st.session_state["scroll_count"] = st.session_state.get("scroll_count", 0) + 1
    st.html(
        f"""<script>
        // search {st.session_state["scroll_count"]}
        (function () {{
            let tries = 0;
            const timer = setInterval(function () {{
                const target = document.getElementById("{anchor_id}");
                tries += 1;
                if (target) {{
                    clearInterval(timer);
                    setTimeout(function () {{ target.scrollIntoView({{behavior: "smooth", block: "start"}}); }}, 300);
                }} else if (tries > 50) {{
                    clearInterval(timer);
                }}
            }}, 100);
        }})();
        </script>""",
        unsafe_allow_javascript=True,
    )


def reset_departure_time() -> None:
    """Set the departure to now, rounded up to the next 5 minutes (callback of "Leave now").

    The switch goes back to "Departure", because "Leave now" is a departure time.
    """
    current = backend.now()
    # Add almost 5 minutes and cut off the seconds, then go back to the last multiple of 5.
    rounded = (current + timedelta(minutes=4, seconds=59)).replace(second=0, microsecond=0)
    rounded = rounded - timedelta(minutes=rounded.minute % 5)
    st.session_state["departure_date"] = rounded.date()
    st.session_state["departure_clock"] = rounded.time().replace(tzinfo=None)
    st.session_state[TIME_MODE_KEY] = "departure"


def init_search_state(city: str = cities.DEFAULT_CITY) -> None:
    """Start values of the search fields, once per session (app.py calls it before anything is drawn).

    They live in session state so callbacks can change widget values. Without values in
    the address, the example trip of the city is used.

    Args:
        city: City key (for its example trip).
    """
    start, destination = cities.default_trip(city)
    defaults = {"origin_query": start, "destination_query": destination}
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = start_value(_URL_NAMES[key], value)
    if "departure_date" not in st.session_state:
        reset_departure_time()
    if TIME_MODE_KEY not in st.session_state:
        st.session_state[TIME_MODE_KEY] = "departure"  # at first, the time is the departure
