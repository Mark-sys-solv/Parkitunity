# AI citation: this file was written with Claude (Anthropic).
"""Component "Empfohlene Parkhäuser": the top garages as cards next to the map.

Only shows ``st.session_state["ranking"]``; nothing is calculated again.
"""

import html

import pandas as pd
import streamlit as st

from src import config
from src.data import parking_api
from src.ui import backend
from src.ui.language import tr
from src.ui.styles import free_color_class

# Priority -> (German, English) subtitle of the garage on rank 1.
PRIORITY_TITLES = {
    "fastest": ("Schnellste Option", "Fastest option"),
    "cheapest": ("Günstigste Option", "Cheapest option"),
    "most_spots": ("Meiste freie Plätze", "Most free spaces"),
    "balanced": ("Beste Gesamtoption", "Best overall option"),
}


def priority_title(key: str) -> str:
    """Subtitle for a priority in the chosen language, e.g. "fastest" -> "Schnellste Option"."""
    german, english = PRIORITY_TITLES[key]
    return tr(german, english)


def other_title() -> str:
    """Subtitle of a garage that is not the best in any category."""
    return tr("Weitere Alternative", "Another alternative")


def card_labels(top: pd.DataFrame, priority: str) -> list[str]:
    """Subtitles of the cards, in the order of ``top`` (the best rows of the ranking).

    Rank 1 gets the title of the chosen priority. Another garage gets a title
    if it alone is the best of the shown garages in that category and the title
    is still free.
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


def select_garage(garage_id: str) -> None:
    """Show this garage on the map and in the details (callback of the "Details" button)."""
    st.session_state["selected_garage"] = garage_id


def render_number(text: str, label: str, css_class: str = "") -> None:
    """A number with a small grey label below (used in the forecast and the comparison)."""
    st.markdown(
        f'<div class="pk-number {css_class}">{html.escape(text)}</div><div class="pk-muted">{html.escape(label)}</div>',
        unsafe_allow_html=True,
    )


def price_text(price_per_hour: float) -> str:
    """"CHF 4.50", or "–" if the price is unknown (NaN)."""
    if pd.isna(price_per_hour):
        return "–"
    return f"CHF {price_per_hour:.2f}"


def walk_text(walk_min: int) -> str:
    """"4 Min. zu Fuss" / "4 min walk"."""
    return tr(f"{walk_min} Min. zu Fuss", f"{walk_min} min walk")


def availability_html(free: int) -> str:
    """Small coloured dot, the status in words and the forecast number, e.g. "● Gut verfügbar · 230 frei"."""
    status = backend.status_label(backend.availability(free))
    return (
        f'<span class="pk-status"><span class="pk-dot {free_color_class(free)}"></span>{html.escape(status)}</span>'
        f'<span class="pk-muted"><span class="pk-strong">{free}</span> '
        f'{html.escape(tr("frei bei Ankunft", "free on arrival"))}</span>'
    )


def render_list_header(count: int) -> None:
    """Title of the list and how many car parks were compared."""
    st.markdown(
        f'<div class="pk-section-head"><div class="pk-section-title" role="heading" aria-level="2">'
        f'{html.escape(tr("Empfohlene Parkhäuser", "Recommended car parks"))}</div>'
        f'<span class="pk-muted">{html.escape(tr(f"{count} verglichen", f"{count} compared"))}</span></div>',
        unsafe_allow_html=True,
    )


def render_garage_card(row: dict, label: str, selected: bool) -> None:
    """One card: rank, name, subtitle, price, availability, walk and a "Details" button.

    Args:
        row: A row of the ranking as dict.
        label: Subtitle, see ``card_labels``.
        selected: True for the garage shown on the map and in the details (blue outline).
    """
    rank = row["rank"]
    name = backend.display_name(row["name"], row["garage_id"])
    key = f"garage_card_{rank}"
    if selected:
        key = key + "_selected"  # the CSS draws a blue outline around this card
    free = int(row["free_at_arrival"])
    with st.container(border=True, key=key):
        st.markdown(
            f'<div class="pk-card-head"><div class="pk-rank">{rank}</div>'
            f'<div class="pk-card-title"><div class="pk-name">{html.escape(name)}</div>'
            f'<div class="pk-label">{html.escape(label)}</div></div>'
            f'<div class="pk-price"><div class="pk-strong">{html.escape(price_text(row["price_per_hour"]))}</div>'
            f'<div class="pk-muted">{html.escape(tr("pro Stunde", "per hour"))}</div></div></div>',
            unsafe_allow_html=True,
        )
        # wrap=False: on narrow screens the facts get a second line, but the button stays on the right.
        with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center",
                          wrap=False):
            st.markdown(
                f'<div class="pk-facts">{availability_html(free)}'
                f'<span class="pk-muted">{html.escape(walk_text(int(row["walk_min"])))}</span></div>',
                unsafe_allow_html=True,
                width="stretch",
            )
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


def render_garage_cards(selected_id: str | None = None) -> None:
    """Show the best garages of ``st.session_state["ranking"]``.

    Args:
        selected_id: Garage shown on the map and in the details (its card gets a blue outline).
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
        if parking_api.is_dummy(garage_id):
            uses_dummy_data = True
    if uses_dummy_data:
        st.warning(tr("Die Live-Daten der Parkhäuser sind gerade nicht erreichbar. Du siehst Beispielwerte, keine echten Zahlen.",
                      "The live data of the car parks is not available right now. You see example values, not real numbers."),
                   icon=":material/cloud_off:")
    rows = top.to_dict("records")  # a list with one dict per garage
    labels = card_labels(top, st.session_state["priority"])
    for i in range(len(rows)):
        render_garage_card(rows[i], labels[i], rows[i]["garage_id"] == selected_id)
