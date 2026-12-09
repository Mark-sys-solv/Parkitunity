"""Component "Wie kommst du am besten ans Ziel?": car and public transport side by side.

AI use: written with Claude (Anthropic); HTML replaced by Streamlit elements with
Claude Code (Anthropic) on 2026-12-03; ``car_time_text`` written with an AI coding
assistant on 2026-12-02; the texts for an arrival time added with Claude Code
(Anthropic) on 2026-12-09 (marked below).

The faster option is recommended. The public transport card shows no price
(the app has no reliable ticket prices).
"""

from datetime import datetime, timedelta

import streamlit as st

from src import config
from src.data import routing
from src.data.geocoding import parse_coordinates
from src.models import CarOption, Location, ModeComparison, TransitOption
from src.recommendation.mode_compare import savings
from src.ui import backend
from src.ui.garage_cards import render_number
from src.ui.language import tr
from src.ui.navigation import google_maps_url
from src.ui.text import plain


def short_place(text: str) -> str:
    """Shorten a place for the route line: "Bahnhof Oerlikon, Zürich" -> "Bahnhof Oerlikon".

    Args:
        text: The text the user typed (coordinates stay as they are).

    Returns:
        The part before the first comma.
    """
    if parse_coordinates(text):
        return text.strip()
    return text.split(",")[0].strip()  # the part before the first comma


def minutes_text(minutes: int) -> str:
    """Minutes as text: "12 Min." in German, "12 min" in English.

    Args:
        minutes: Whole minutes.

    Returns:
        The text in the chosen language.
    """
    return tr(f"{minutes} Min.", f"{minutes} min")


def transfers_text(transfers: int) -> str:
    """Number of changes as text: "Direkt", "1 Umstieg", "2 Umstiege".

    Args:
        transfers: Number of changes.

    Returns:
        The text in the chosen language.
    """
    if transfers == 0:
        return tr("Direkt", "Direct")
    if transfers == 1:
        return tr("1 Umstieg", "1 change")
    return tr(f"{transfers} Umstiege", f"{transfers} changes")


def savings_items(saved: dict[str, int]) -> list[tuple[str, str]]:
    """(number, label) for the two values of the savings row.

    Args:
        saved: Output of ``mode_compare.savings``.

    Returns:
        Time saved and the shorter travel time in percent.
    """
    return [
        (minutes_text(saved["minutes"]), tr("Zeitersparnis", "Time saved")),
        (f"{saved['percent']} %", tr("Kürzere Reisezeit", "Shorter travel time")),
    ]


def car_time_text(car: CarOption, estimated: bool) -> str:
    """What the car time is made of, e.g. "16 Min. Fahrt + 4 Min. zu Fuss · ohne Live-Verkehr".

    AI citation: written with Claude Opus 5.5 on 2026-12-02.

    Args:
        car: The car option (must be available).
        estimated: True if the driving time is only estimated (no routing API key).

    Returns:
        The text in the chosen language.
    """
    walk = int(car["garage"]["walk_min"])
    drive = car["total_min"] - walk  # so the two parts add up exactly to the big number
    if estimated:
        note = tr("geschätzt, ohne Verkehr", "estimated, without traffic")
    else:
        note = tr("ohne Live-Verkehr", "without live traffic")
    return tr(f"{drive} Min. Fahrt + {walk} Min. zu Fuss · {note}", f"{drive} min drive + {walk} min walk · {note}")


def transit_time_text(transit: TransitOption, arrive_by: bool = False) -> str:
    """What the public transport time is made of, e.g. "18 Min. Fahrt + 4 Min. Warten".

    Args:
        transit: The transit option (must be available).
        arrive_by: True if the user gave an arrival time: the waiting is then a
            buffer at the destination ("18 Min. Fahrt + 4 Min. Puffer").

    Returns:
        The text in the chosen language ("Leaves right away" without waiting).
    """
    wait = transit["wait_min"]
    ride = transit["total_min"] - wait
    if arrive_by:
        # AI citation: added with Claude Code (Anthropic) on 2026-12-09.
        if not wait:
            return tr("Ankunft genau rechtzeitig", "Arrives just in time")
        return tr(f"{ride} Min. Fahrt + {wait} Min. Puffer", f"{ride} min ride + {wait} min buffer")
    if not wait:
        return tr("Abfahrt sofort", "Leaves right away")
    return tr(f"{ride} Min. Fahrt + {wait} Min. Warten", f"{ride} min ride + {wait} min wait")


def leave_text(arrival: datetime, total_min: int) -> str:
    """When to leave to be at the destination on time, e.g. "Losfahren um 13:42".

    AI citation: written with Claude Code (Anthropic) on 2026-12-09.

    Args:
        arrival: When the user wants to be at the destination.
        total_min: Travel time one way (waiting and buffer included).

    Returns:
        The text in the chosen language.
    """
    leave = arrival - timedelta(minutes=total_min)
    return tr(f"Losfahren um {leave:%H:%M}", f"Leave at {leave:%H:%M}")


def _note(text: str) -> None:
    """A small grey line of text."""
    st.caption(plain(text))


def _name(text: str) -> None:
    """A name in bold, e.g. the recommended car park."""
    st.markdown(f"**{plain(text)}**")


def _coloured(text: str, color: str) -> None:
    """A line of text in "green", "orange" or "red" (the colours of the theme)."""
    st.markdown(f":{color}[{plain(text)}]")


def _header(icon: str, title: str, recommended: bool) -> None:
    """Icon and title, with a small blue "Recommended" badge on the right if recommended."""
    with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
        st.markdown(f"{icon} **{plain(title)}**", width="content")
        if recommended:
            st.badge(tr("Empfohlen", "Recommended"))


def _big_numbers(mode: str, option: CarOption | TransitOption, show_cost: bool) -> None:
    """The key numbers of a card: travel time and, if ``show_cost``, the parking costs."""
    time_col, cost_col = st.columns(2)
    with time_col:
        render_number(minutes_text(option["total_min"]), tr("Reisezeit", "Travel time"), f"{mode}_time")
    if show_cost:
        with cost_col:
            render_number(f"CHF {option['cost_chf']:.2f}", tr("Parkkosten", "Parking costs"), f"{mode}_cost")


def _card(mode: str, recommended: bool):
    """Empty card container; the key tells the CSS which card is recommended.

    Returns:
        The container, to be used with ``with``.
    """
    key = f"mode_card_{mode}"
    if recommended:
        key = key + "_best"
    return st.container(border=True, height="stretch", key=key)


def _route_button(label: str, url: str, recommended: bool) -> None:
    """Link to Google Maps: blue if recommended, otherwise only an outline."""
    if recommended:
        st.link_button(label, url, type="primary", width="stretch")
    else:
        st.link_button(label, url, type="secondary", width="stretch")


def _car_card(car: CarOption, origin: Location, recommended: bool, arrival: datetime | None = None) -> None:
    """Card for driving to the recommended garage (``arrival``: wanted arrival, None = a departure was given)."""
    with _card("car", recommended):
        _header(":material/directions_car:", tr("Auto", "Car"), recommended)
        if not car["available"]:
            _note(tr("Kein passendes Parkhaus gefunden", "No suitable car park found"))
            return
        _big_numbers("car", car, show_cost=True)
        _note(car_time_text(car, routing.is_estimate()))
        if arrival is not None:
            _note(leave_text(arrival, car["total_min"]))
        st.divider()
        garage = car["garage"]
        free = int(garage["free_at_arrival"])
        _note(tr("Empfohlenes Parkhaus", "Recommended car park"))
        _name(backend.display_name(garage["name"], garage["garage_id"]))
        # Green, but orange or red if only few spots are expected (same colours as in the garage cards).
        if free == 1:
            _coloured(tr("1 freier Platz erwartet", "1 free space expected"), backend.free_color(free))
        else:
            _coloured(tr(f"{free} freie Plätze erwartet", f"{free} free spaces expected"), backend.free_color(free))
        place = Location(garage["lat"], garage["lon"])
        _route_button(tr("Autoroute öffnen", "Open car route"), google_maps_url(place, "driving", origin), recommended)


def _transit_card(transit: TransitOption, origin: Location, destination: Location, recommended: bool,
                  arrival: datetime | None = None) -> None:
    """Card for public transport (without price, see the module docstring).

    ``arrival``: the wanted arrival, None if the user gave a departure time.
    """
    with _card("transit", recommended):
        _header(":material/train:", tr("ÖV", "Public transport"), recommended)
        if not transit["available"]:
            _note(tr("Keine ÖV-Daten verfügbar", "No public transport data available"))
        else:
            _big_numbers("transit", transit, show_cost=False)
            _note(transit_time_text(transit, arrival is not None))
            if arrival is not None:
                _note(leave_text(arrival, transit["total_min"]))
            st.divider()
            _note(tr("Verbindung", "Connection"))
            _name(transfers_text(transit["transfers"]))
            _coloured(tr("Kein Parkplatz erforderlich", "No parking space needed"), "green")
        _route_button(tr("ÖV-Route öffnen", "Open public transport route"),
                      google_maps_url(destination, "transit", origin), recommended)


def _savings_row(comparison: ModeComparison) -> None:
    """How much time the recommended mode saves (nothing without a recommendation)."""
    saved = savings(comparison)
    if saved is None:
        return
    st.divider()
    if comparison["recommendation"] == "transit":
        title = tr("Deine Ersparnis mit dem ÖV", "What you save with public transport")
    else:
        title = tr("Deine Ersparnis mit dem Auto", "What you save by car")
    with st.container(key="mode_savings"):
        _name(title)
        items = savings_items(saved)
        columns = st.columns(len(items))
        for i in range(len(items)):
            number, label = items[i]
            with columns[i]:
                render_number(number, label, f"saving_{i}")


def verdict_text(comparison: ModeComparison) -> str | None:
    """One sentence with the answer, e.g. "Mit dem ÖV bist du 6 Min. schneller am Ziel.".

    Args:
        comparison: Output of ``compare_modes``.

    Returns:
        The sentence in the chosen language, or None if there is no winner.
    """
    saved = savings(comparison)
    if saved is None:
        return None
    faster = minutes_text(saved["minutes"])
    if comparison["recommendation"] == "transit":
        return tr(f"Mit dem ÖV bist du {faster} schneller am Ziel.", f"Public transport gets you there {faster} faster.")
    return tr(f"Mit dem Auto bist du {faster} schneller am Ziel.", f"Driving gets you there {faster} faster.")


def footnote(parking_hours: float, arrive_by: bool = False) -> str:
    """Small print below the comparison: how times and costs are calculated.

    Args:
        parking_hours: The assumed length of stay.
        arrive_by: True if the user gave an arrival time instead of a departure time.

    Returns:
        The text in the chosen language.
    """
    # AI citation: the arrival time version added with Claude Code (Anthropic) on 2026-12-09.
    if arrive_by:
        waiting = tr("ÖV-Reisezeit inklusive Puffer bis zu deiner Ankunftszeit.",
                     "Public transport time includes the buffer until your arrival time.")
    else:
        waiting = tr("ÖV-Reisezeit inklusive Wartezeit ab deiner Abfahrtszeit.",
                     "Public transport time includes waiting from your departure time.")
    text = tr(
        f"Reisezeit pro Weg. {waiting} Empfohlen wird die schnellere Option. "
        "Google Maps rechnet ab jetzt und mit Live-Verkehr; die Autoroute dort führt nur bis zum Parkhaus.",
        f"Travel time one way. {waiting} The faster option is recommended. "
        "Google Maps calculates from now and with live traffic; its car route only goes to the car park.",
    )
    rate = config.ASSUMED_RATE_IF_UNKNOWN_CHF_PER_H
    text += tr(f" Parkkosten = Preis der 1. Stunde (werktags) × Parkdauer von {parking_hours:g} Stunden; "
               f"ohne bekannten Preis CHF {rate:.2f}/h. Benzinkosten sind nicht eingerechnet.",
               f" Parking costs = first-hour price (weekdays) × parking time of {parking_hours:g} hours; "
               f"CHF {rate:.2f}/h if no price is known. Fuel costs are not included.")
    return text


def render_mode_cards(
    comparison: ModeComparison,
    origin: Location,
    destination: Location,
    origin_text: str,
    destination_text: str,
    parking_hours: float,
    arrival: datetime | None = None,
) -> None:
    """Show the whole component: route line, car card, public transport card, savings and small print.

    Args:
        comparison: Output of ``compare_modes``.
        origin: Start of the trip (for the Google Maps links).
        destination: Destination of the trip.
        origin_text: What the user typed as start (shown in the route line).
        destination_text: What the user typed as destination.
        parking_hours: The assumed length of stay (for the small print).
        arrival: When the user wants to be at the destination; the cards then say when to leave.
            None if the user gave a departure time.
    """
    with st.container(key="mode_route"):
        _note(f"{short_place(origin_text)} → {short_place(destination_text)}")
    winner = comparison["recommendation"]
    car_col, transit_col = st.columns(2, gap="medium")
    with car_col:
        _car_card(comparison["car"], origin, winner == "car", arrival)
    with transit_col:
        _transit_card(comparison["transit"], origin, destination, winner == "transit", arrival)
    _savings_row(comparison)
    st.caption(footnote(parking_hours, arrival is not None))
