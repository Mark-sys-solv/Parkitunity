"""Footer at the bottom of the page: logo, what Parkitunity does, and the data sources.

AI use: HTML replaced by Streamlit elements with Claude Code (Anthropic) on 2026-12-03;
``ml_text`` written with Claude Code on 2026-12-03 (marked below). AI use: The initial version was created with the help of Claude Code
(Anthropic) to structure and design the footer, including the logo,
project description and data sources.
HTML replaced by Streamlit elements with Claude Code (Anthropic) on
2026-12-03; ``ml_text`` written with Claude Code on 2026-12-03
(marked below).
"""

import streamlit as st

from src.ui import backend, cities
from src.ui.header import ABOUT_ANCHOR, render_logo
from src.ui.language import tr
from src.ui.text import plain


def footer_notes(city: str) -> list[str]:
    """The data sources of the chosen city (and which values are synthetic).

    Args:
        city: City key.

    Returns:
        One short text per source, in the chosen language.
    """
    notes = []
    if cities.has_live_data(city):  # a city without live data shows no occupancy, so it needs no source
        notes.append(tr("Belegung: ", "Occupancy: ") + backend.occupancy_source(city))
    notes.append(tr("ÖV: transport.opendata.ch", "Public transport: transport.opendata.ch"))
    if backend.prices_known(city):
        checked = backend.prices_checked_on()
        notes.append(tr(f"Preise: Websites der Parkleitsysteme, Stand {checked}",
                        f"Prices: parking guidance websites, as of {checked}"))
    notes.append(tr("Adresssuche: © OpenStreetMap-Mitwirkende (Nominatim)",
                    "Address search: © OpenStreetMap contributors (Nominatim)"))
    notes.append(tr("Stadtfotos: Wikimedia Commons (Urheber und Lizenz auf jedem Foto)",
                    "City photos: Wikimedia Commons (author and licence on each photo)"))
    if backend.uses_synthetic_db():
        notes.append(tr("Messverlauf: synthetische Daten", "Measurement history: synthetic data"))
    return notes


def ml_text() -> str:
    """Which cities have an ML forecast and which show only the current occupancy.

    AI citation: written with Claude Code (Anthropic) on 2026-12-03.

    Returns:
        One or two sentences in the chosen language.
    """
    with_model = cities.join_names(cities.forecast_cities())
    without_keys = cities.cities_without_forecast()
    without_model = cities.join_names(without_keys)
    if not with_model:
        return tr("Noch gibt es kein Machine-Learning-Modell: Alle Zahlen zeigen die aktuelle Belegung.",
                  "There is no machine learning model yet: all numbers show the current occupancy.")
    text = tr(f"Für {with_model} sagt ein Machine-Learning-Modell aus dem bisherigen Belegungsverlauf jedes "
              "Parkhauses voraus, wie viele Plätze bei deiner Ankunft frei sind.",
              f"For {with_model}, a machine learning model predicts from the occupancy history of each car park how "
              "many spaces will be free when you arrive.")
    if without_keys:
        verb = "have"
        if len(without_keys) == 1:
            verb = "has"
        text += tr(f" Für {without_model} gibt es noch kein ML-Modell: Dort siehst du die aktuelle Belegung.",
                   f" {without_model} {verb} no ML model yet: there you see the current occupancy.")
    return text


def footer_text() -> str:
    """The short description of Parkitunity in the footer.

    Returns:
        What the app does, in the chosen language, followed by ``ml_text``.
    """
    live = cities.live_city_names()
    return tr(f"Parkitunity vergleicht die Parkhäuser von {live} mit dem Weg zu deinem Ziel. ",
              f"Parkitunity compares the car parks of {live} with the way to your destination. ") + ml_text()


def render_footer(city: str = cities.DEFAULT_CITY) -> None:
    """Show the logo, a short description and the data sources.

    The hidden heading "About Parkitunity" is the target of the "About" link in the navigation bar.

    Args:
        city: City key (for the occupancy source and the prices).
    """
    with st.container(key="footer"):
        st.header(plain(tr("Über Parkitunity", "About Parkitunity")), anchor=ABOUT_ANCHOR)
        render_logo("footer_logo", 28)
        with st.container(key="footer_text"):
            st.markdown(plain(footer_text()))
        st.caption(" · ".join(footer_notes(city)))
