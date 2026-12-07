"""Component "Empfohlene Parkhäuser": the top garages as cards next to the map.

AI use: written with Claude (Anthropic); HTML replaced by Streamlit elements with
Claude Code (Anthropic) on 2026-12-03.

Only shows ``st.session_state["ranking"]``; nothing is calculated again. The cards are
made of Streamlit elements in containers with keys; styles.py gives them their look.
"""

import pandas as pd
import streamlit as st

from src import config
from src.data.cities import zurich
from src.ui import backend, cities
from src.ui.language import tr
from src.ui.text import plain

# Priority -> (German, English) subtitle of the garage on rank 1.
PRIORITY_TITLES = {
    "fastest": ("Schnellste Option", "Fastest option"),
    "cheapest": ("Günstigste Option", "Cheapest option"),
    "most_spots": ("Meiste freie Plätze", "Most free spaces"),
    "balanced": ("Beste Gesamtoption", "Best overall option"),
}


def priority_title(key: str) -> str:
    """Subtitle for a priority in the chosen language, e.g. "fastest" -> "Schnellste Option".

    Args:
        key: Priority key, e.g. "fastest".

    Returns:
        The subtitle.
    """
    german, english = PRIORITY_TITLES[key]
    return tr(german, english)


def other_title() -> str:
    """Subtitle of a garage that is not the best in any category.

    Returns:
        "Weitere Alternative" / "Another alternative".
    """
    return tr("Weitere Alternative", "Another alternative")


def card_labels(top: pd.DataFrame, priority: str) -> list[str]:
    """Subtitles of the cards, in the order of ``top`` (the best rows of the ranking).

    Rank 1 gets the title of the chosen priority. Another garage gets a title
    if it alone is the best of the shown garages in that category and the title
    is still free.

    Args:
        top: The first rows of the ranking.
        priority: The chosen priority key.

    Returns:
        One subtitle per row.
    """
    # For every category: a number per garage, smaller = better.
    categories = {
        "fastest": top["drive_min"] + top["walk_min"],
        "cheapest": top["price_per_hour"],
        "most_spots": -top["free_at_arrival"],
    }
    labels = []
    for position in range(len(top)):
        if position == 0:
            labels.append(priority_title(priority))
            continue
        label = other_title()
        for key, values in categories.items():
            # A tie (e.g. two garages with the same price) has no winner.
            is_best = values.iloc[position] == values.min() and (values == values.min()).sum() == 1
            if is_best and priority_title(key) not in labels:
                label = priority_title(key)
                break
        labels.append(label)
    return labels


# Session state keys that the "Details" button sets for app.py.
SCROLL_TO_DETAILS_KEY = "scroll_to_details"  # True right after a click: app.py scrolls down to the details
DETAILS_CLICKS_KEY = "details_clicks"  # number of clicks: part of the key of the detail tabs in app.py


def select_garage(garage_id: str) -> None:
    """Show this garage on the map and in the details (callback of the "Details" button).

    Also asks app.py to scroll down to the details and to open the tab "Occupancy
    forecast", so the user sees what the button did.

    AI citation: scrolling and opening the forecast tab added with Claude Code (Anthropic) on 2026-12-07.

    Args:
        garage_id: Id of the garage.
    """
    st.session_state["selected_garage"] = garage_id
    st.session_state[SCROLL_TO_DETAILS_KEY] = True
    # A new key makes the tabs a new element, and a new tabs element always opens on its
    # first tab, the forecast (even if another tab was open before).
    st.session_state[DETAILS_CLICKS_KEY] = st.session_state.get(DETAILS_CLICKS_KEY, 0) + 1


def render_number(text: str, label: str, key: str, color: str = "") -> None:
    """A big number with a small grey label below (used in the forecast and the comparison).

    Args:
        text: The number as text, e.g. "230" or "16 min".
        label: The small text below it.
        key: Unique name; the container gets the key "number_<key>" (the CSS makes the number big).
        color: "green", "orange" or "red" (``backend.free_color``), or "" for the normal text colour.
    """
    number = f"**{plain(text)}**"
    if color:
        number = f":{color}[{number}]"
    with st.container(key=f"number_{key}", gap=None):
        st.markdown(number)
        st.caption(plain(label))


def price_text(price_per_hour: float) -> str:
    """Price as text, e.g. "CHF 4.50".

    Args:
        price_per_hour: Price in CHF, NaN if unknown.

    Returns:
        The price, or "–" if it is unknown.
    """
    if pd.isna(price_per_hour):
        return "–"
    return f"CHF {price_per_hour:.2f}"


def walk_text(walk_min: int) -> str:
    """Walking time as text: "4 Min. zu Fuss" / "4 min walk".

    Args:
        walk_min: Minutes.

    Returns:
        The text in the chosen language.
    """
    return tr(f"{walk_min} Min. zu Fuss", f"{walk_min} min walk")


def total_text(total_min: int) -> str:
    """Total travel time (drive + walk) as text: "16 Min. gesamt" / "16 min in total".

    Args:
        total_min: Minutes.

    Returns:
        The text in the chosen language.
    """
    return tr(f"{total_min} Min. gesamt", f"{total_min} min in total")


def share_free(free: int, capacity: float) -> int:
    """Free spaces as a percentage of all spaces (0 to 100): the length of the bar on a card.

    Args:
        free: Free spaces.
        capacity: All spaces (NaN if unknown).

    Returns:
        The percentage; 0 if the capacity is unknown (NaN) or 0.
    """
    if pd.isna(capacity) or capacity <= 0:
        return 0
    return min(100, round(free / capacity * 100))


def free_markdown(free: int, capacity: float, has_forecast: bool = True) -> str:
    """Free spaces (big and coloured) of all spaces as Markdown, e.g. ":green[**230**] / 600 free on arrival".

    Without an ML forecast for the city, the number is the current value: "free now".

    Args:
        free: Free spaces (forecast at arrival, or the current value).
        capacity: All spaces (NaN if unknown).
        has_forecast: False for a city without an ML model.

    Returns:
        One line of Markdown.
    """
    when = tr("frei bei Ankunft", "free on arrival")
    if not has_forecast:
        when = tr("jetzt frei", "free now")
    of_total = ""
    if not pd.isna(capacity):
        of_total = f" / {int(capacity)}"
    return f":{backend.free_color(free)}[**{free}**]{plain(of_total)} {plain(when)}"


def render_availability(rank: int, free: int, capacity: float, has_forecast: bool = True) -> None:
    """Free spaces of all spaces, the status as a coloured pill, and a bar in the same colour.

    E.g. "230 / 600 free on arrival   ● Plenty of space", with a bar filled to 38 %.
    The colour is part of the key ("card_free_1_green"), so the CSS colours the bar.

    Args:
        rank: Rank of the garage (part of the container key).
        free: Free spaces.
        capacity: All spaces (NaN if unknown).
        has_forecast: False for a city without an ML model.
    """
    color = backend.free_color(free)
    with st.container(key=f"card_free_{rank}_{color}"):
        with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
            st.markdown(free_markdown(free, capacity, has_forecast), width="content")
            st.badge("● " + backend.status_label(backend.availability(free)), color=color)  # a dot before the text
        st.progress(share_free(free, capacity) / 100)


def no_forecast_note(city: str) -> str:
    """Note above the cards of a city without an ML model (the numbers are the current values).

    Args:
        city: City key.

    Returns:
        The note as Markdown with an info icon.
    """
    name = cities.city_name(city)
    return ":material/info: " + tr(
        f"Keine ML-Prognose für {name}: Die Zahlen zeigen die aktuelle Belegung, nicht die bei deiner Ankunft.",
        f"No ML forecast for {name}: the numbers show the current occupancy, not the one when you arrive.")


def render_list_header(count: int) -> None:
    """Title of the list and how many car parks were compared.

    Args:
        count: Number of ranked car parks.
    """
    with st.container(key="list_head", horizontal=True, horizontal_alignment="distribute",
                      vertical_alignment="center"):
        st.subheader(plain(tr("Empfohlene Parkhäuser", "Recommended car parks")), anchor=False)
        st.caption(plain(tr(f"{count} verglichen", f"{count} compared")), width="content")


def render_garage_card(row: dict, label: str, selected: bool, has_forecast: bool = True) -> None:
    """One card: rank, name, subtitle, price, free spaces of all spaces, walk and a "Details" button.

    Args:
        row: A row of the ranking as dict.
        label: Subtitle, see ``card_labels``.
        selected: True for the garage shown on the map and in the details (blue outline).
        has_forecast: False for a city without an ML model (the number is then the current value).
    """
    rank = row["rank"]
    name = backend.display_name(row["name"], row["garage_id"])
    key = f"garage_card_{rank}"
    if selected:
        key = key + "_selected"  # the CSS draws a blue outline around this card
    free = int(row["free_at_arrival"])
    price_label = tr("pro Stunde", "per hour")
    if pd.isna(row["price_per_hour"]):
        price_label = tr("kein Preis", "no price")  # the other cities publish no prices
    with st.container(border=True, key=key):
        # Head: rank, name with subtitle, price on the right (rank 1 is blue, see styles.py).
        with st.container(key=f"card_head_{rank}", horizontal=True, vertical_alignment="top"):
            with st.container(key=f"card_rank_{rank}", width="content"):
                st.markdown(str(rank))
            with st.container(key=f"card_title_{rank}"):
                st.markdown(plain(name))
                st.caption(plain(label))
            with st.container(key=f"card_price_{rank}", width="content"):
                st.markdown(plain(price_text(row["price_per_hour"])))
                st.caption(plain(price_label))
        render_availability(rank, free, row["capacity"], has_forecast)
        # wrap=False: on narrow screens the facts get a second line, but the button stays on the right.
        with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center",
                          wrap=False):
            total_min = round(row["drive_min"] + row["walk_min"])
            with st.container(key=f"card_facts_{rank}", horizontal=True):
                st.caption(plain(walk_text(int(row["walk_min"]))), width="content")
                st.caption(plain(total_text(total_min)), width="content")
            st.button(
                tr("Details", "Details"),
                key=f"chevron_{rank}",
                type="tertiary",
                icon=":material/chevron_right:",
                icon_position="right",
                help=tr(f"{name} auf der Karte und in der Prognose zeigen",
                        f"Show {name} on the map and in the forecast"),
                on_click=select_garage,
                args=(row["garage_id"],),
            )


def render_garage_cards(selected_id: str | None = None, city: str = cities.DEFAULT_CITY) -> None:
    """Show the best garages of ``st.session_state["ranking"]`` (``CARDS_SHOWN`` cards).

    Args:
        selected_id: Garage shown on the map and in the details (its card gets a blue outline).
        city: City key (to say if the numbers are forecasts or current values).
    """
    ranking = st.session_state.get("ranking")
    if ranking is None or ranking.empty:
        st.info(tr("Im Moment gibt es keine passenden Parkhäuser. Erhöhe das Preislimit oder versuche es später noch einmal.",
                   "There are no suitable car parks right now. Raise the price limit or try again later."),
                icon=":material/info:")
        return
    top = ranking.head(config.CARDS_SHOWN)
    uses_dummy_data = False
    for garage_id in top["garage_id"]:
        if zurich.is_dummy(garage_id):
            uses_dummy_data = True
    if uses_dummy_data:
        st.warning(tr("Die Live-Daten der Parkhäuser sind gerade nicht erreichbar. Du siehst Beispielwerte, keine echten Zahlen.",
                      "The live data of the car parks is not available right now. You see example values, not real numbers."),
                   icon=":material/cloud_off:")
    has_forecast = cities.has_forecast(city)
    if not has_forecast:
        st.caption(no_forecast_note(city))
    rows = top.to_dict("records")  # a list with one dict per garage
    labels = card_labels(top, st.session_state["priority"])
    for i in range(len(rows)):
        render_garage_card(rows[i], labels[i], rows[i]["garage_id"] == selected_id, has_forecast)
