# AI citation: this file was written with Claude (Anthropic).
"""Component "Wie kommst du am besten ans Ziel?": car and public transport side by side."""

import html

import streamlit as st

from src import config
from src.data import routing
from src.data.geocoding import parse_coordinates
from src.models import CarOption, Location, ModeComparison, TransitOption
from src.recommendation.mode_compare import savings
from src.ui import backend
from src.ui.garage_cards import render_number
from src.ui.navigation import google_maps_url
from src.ui.styles import free_color_class


def short_place(text: str) -> str:
    """"Bahnhof Oerlikon, Zürich" -> "Bahnhof Oerlikon" (coordinates stay as they are)."""
    if parse_coordinates(text):
        return text.strip()
    return text.split(",")[0].strip()  # the part before the first comma


def transfers_text(transfers: int) -> str:
    """"Direkt", "1 Umstieg", "2 Umstiege"."""
    if transfers == 0:
        return "Direkt"
    if transfers == 1:
        return "1 Umstieg"
    return f"{transfers} Umstiege"


def savings_items(saved: dict[str, float]) -> list[tuple[str, str, bool]]:
    """(number, label, is it an advantage?) for the three values of the savings row."""
    minutes = saved["minutes"]
    chf = saved["chf"]
    percent = saved["percent"]
    if minutes >= 0:
        time_label = "Zeitersparnis"
        percent_label = "Kürzere Reisezeit"
    else:
        time_label = "Längere Reisezeit"
        percent_label = "Längere Reisezeit"
    if chf >= 0:
        cost_label = "Kosteneinsparung"
    else:
        cost_label = "Mehrkosten"
    return [
        (f"{abs(minutes)} Min.", time_label, minutes > 0),
        (f"CHF {abs(chf):.2f}", cost_label, chf > 0),
        (f"{abs(percent)} %", percent_label, minutes > 0),
    ]


def car_time_text(car: CarOption, estimated: bool) -> str:
    """What the car time is made of, e.g. "16 Min. Fahrt + 4 Min. zu Fuss · ohne Live-Verkehr".

    AI citation: written with an AI coding assistant on 2026-12-02.
    """
    walk = int(car["garage"]["walk_min"])
    drive = car["total_min"] - walk  # so the two parts add up exactly to the big number
    if estimated:
        note = "geschätzt, ohne Verkehr"
    else:
        note = "ohne Live-Verkehr"
    return f"{drive} Min. Fahrt + {walk} Min. zu Fuss · {note}"


def transit_time_text(transit: TransitOption) -> str:
    """What the public transport time is made of, e.g. "18 Min. Fahrt + 4 Min. Warten"."""
    wait = transit["wait_min"]
    if not wait:
        return "Abfahrt sofort"
    return f"{transit['total_min'] - wait} Min. Fahrt + {wait} Min. Warten"


def _text(text: str, css_class: str) -> None:
    """One line of escaped text with a CSS class."""
    st.markdown(f'<div class="{css_class}">{html.escape(text)}</div>', unsafe_allow_html=True)


def _header(icon: str, title: str, recommended: bool) -> None:
    """Icon and title, with a green check mark on the right if recommended."""
    with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
        st.markdown(f"{icon} **{title}**")
        if recommended:
            st.markdown('<div class="pk-check" title="Empfohlen">✓</div>', unsafe_allow_html=True)


def _time_and_cost(option: CarOption | TransitOption, recommended: bool) -> None:
    """The two large numbers of a card (green if recommended)."""
    color = ""
    if recommended:
        color = "pk-green"
    time_col, cost_col = st.columns(2)
    with time_col:
        render_number(f"{option['total_min']} Min.", "Reisezeit", color)
    with cost_col:
        render_number(f"CHF {option['cost_chf']:.2f}", "Gesamtkosten", color)


def _card(mode: str, recommended: bool):
    """Empty card container; the key tells the CSS which card is recommended."""
    key = f"mode_card_{mode}"
    if recommended:
        key = key + "_best"
    return st.container(border=True, height="stretch", key=key)


def _route_button(label: str, url: str, recommended: bool) -> None:
    """Link to Google Maps: black if recommended, otherwise only an outline."""
    if recommended:
        st.link_button(label, url, type="primary", width="stretch")
    else:
        st.link_button(label, url, type="secondary", width="stretch")


def _car_card(car: CarOption, origin: Location, recommended: bool) -> None:
    """Card for driving to the recommended garage."""
    with _card("car", recommended):
        _header(":material/directions_car:", "Auto", recommended)
        if not car["available"]:
            _text("Kein passendes Parkhaus gefunden", "pk-muted")
            return
        _time_and_cost(car, recommended)
        _text(car_time_text(car, routing.is_estimate()), "pk-muted")
        st.divider()
        garage = car["garage"]
        free = int(garage["free_at_arrival"])
        _text("Empfohlenes Parkhaus", "pk-muted")
        _text(backend.display_name(garage["name"], garage["garage_id"]), "pk-name")
        # Green, but orange or red if only few spots are expected (same colours as in the garage cards).
        if free == 1:
            _text("1 freier Platz erwartet", free_color_class(free))
        else:
            _text(f"{free} freie Plätze erwartet", free_color_class(free))
        place = Location(garage["lat"], garage["lon"])
        _route_button("Autoroute öffnen", google_maps_url(place, "driving", origin), recommended)


def _transit_card(transit: TransitOption, origin: Location, destination: Location, recommended: bool) -> None:
    """Card for public transport."""
    with _card("transit", recommended):
        _header(":material/train:", "ÖV", recommended)
        if not transit["available"]:
            _text("Keine ÖV-Daten verfügbar", "pk-muted")
        else:
            _time_and_cost(transit, recommended)
            _text(transit_time_text(transit), "pk-muted")
            st.divider()
            _text("Verbindung", "pk-muted")
            _text(transfers_text(transit["transfers"]), "pk-name")
            _text("Kein Parkplatz erforderlich", "pk-green")
        _route_button("ÖV-Route öffnen", google_maps_url(destination, "transit", origin), recommended)


def _savings_row(comparison: ModeComparison) -> None:
    """What the recommended mode saves (nothing without a recommendation)."""
    saved = savings(comparison)
    if saved is None:
        return
    st.divider()
    if comparison["recommendation"] == "transit":
        mode = "ÖV"
    else:
        mode = "Auto"
    with st.container(key="mode_savings"):
        _text(f"Deine Ersparnis mit dem {mode}", "pk-title")
        columns = st.columns(3)
        items = savings_items(saved)
        for i in range(3):
            number, label, good = items[i]
            with columns[i]:
                if good:
                    render_number(number, label, "pk-green")
                else:
                    render_number(number, label, "pk-muted-number")


def footnote(parking_hours: float) -> str:
    """Small print below the comparison."""
    text = (f"Reisezeit pro Weg; Kosten hin und zurück inklusive angenommener Parkdauer von {parking_hours:g} Stunden. "
            "ÖV-Reisezeit inklusive Wartezeit ab deiner Abfahrtszeit. "
            "Google Maps rechnet ab jetzt und mit Live-Verkehr; die Autoroute dort führt nur bis zum Parkhaus.")
    if config.USE_PLACEHOLDER_PRICES:
        text += " Preise sind vorläufige Platzhalter."
    return text


def render_mode_cards(
    comparison: ModeComparison,
    origin: Location,
    destination: Location,
    origin_text: str,
    destination_text: str,
    parking_hours: float,
) -> None:
    """Show the whole component."""
    st.subheader("Wie kommst du am besten ans Ziel?")
    _text(f"{short_place(origin_text)} → {short_place(destination_text)}", "pk-muted pk-route")
    winner = comparison["recommendation"]
    car_col, transit_col = st.columns(2)
    with car_col:
        _car_card(comparison["car"], origin, winner == "car")
    with transit_col:
        _transit_card(comparison["transit"], origin, destination, winner == "transit")
    _savings_row(comparison)
    st.caption(footnote(parking_hours))
