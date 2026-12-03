"""Language switch: the page can be shown in German or English.

AI citation: written with an AI coding assistant on 2026-12-02.

Every text on the page is written in both languages, right where it is used:

    st.header(tr("Deine Fahrt", "Your trip"))

``tr`` returns the German or the English text, depending on the switch at the
top of the page. English is the default.
"""

import streamlit as st

from src.ui.theme import start_value

LANGUAGE_KEY = "language"  # widget key of the switch; the choice is in st.session_state["language"]
DEFAULT_LANGUAGE = "en"
LANGUAGE_NAMES = {"de": "DE", "en": "EN"}  # short, so the switch fits next to the title on phones


def current_language() -> str:
    """"de" or "en": what the user chose (English until the switch is drawn the first time)."""
    return st.session_state.get(LANGUAGE_KEY, DEFAULT_LANGUAGE)


def tr(german: str, english: str) -> str:
    """Return the German or the English text, depending on the chosen language."""
    if current_language() == "en":
        return english
    return german


def language_name(code: str) -> str:
    """Text of a switch option, e.g. "en" -> "EN"."""
    return LANGUAGE_NAMES[code]


def init_language() -> None:
    """Choose the start language once per session (app.py calls it before anything is drawn)."""
    if LANGUAGE_KEY in st.session_state:
        return
    # After the light / dark switch reloaded the page, the language comes from the address (?lang=en).
    language = start_value("lang", DEFAULT_LANGUAGE)
    if language not in LANGUAGE_NAMES:
        language = DEFAULT_LANGUAGE
    st.session_state[LANGUAGE_KEY] = language


def render_language_switch() -> str:
    """Show the switch DE | EN and return the chosen language code."""
    init_language()
    return st.segmented_control(
        "Sprache / Language",
        options=list(LANGUAGE_NAMES),
        format_func=language_name,  # Streamlit calls this function to get the text of each option
        key=LANGUAGE_KEY,
        required=True,  # clicking the chosen language again does not unselect it
        label_visibility="collapsed",
    )
