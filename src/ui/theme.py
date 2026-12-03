"""Colours of the app: a dark palette and a light palette ("white mode").

AI citation: the light mode was written with an AI coding assistant on 2026-12-03.

Streamlit draws its own widgets (buttons, inputs, tabs, ...) with the colours in
``.streamlit/config.toml`` ([theme.dark] and [theme.light]). Our own parts (CSS,
map, charts) take their colours from the two dictionaries below. If you change a
colour, change it in both files.

Which palette is shown:
- Without a choice, Streamlit follows the setting of the device (light or dark).
- The sun / moon button in the navigation bar reloads the page with
  ``?embed_options=light_theme`` (or ``dark_theme``) in the address. Streamlit
  reads this URL parameter itself and shows its light (or dark) theme.
"""

from urllib.parse import urlencode

import streamlit as st

DARK = {
    "background": "#111318",  # page
    "surface": "#1C1F26",  # cards and inputs
    "accent": "#3678F5",  # primary blue: buttons, the selected and the recommended car park
    "accent_text": "#8FB3FA",  # the accent as text colour: easier to read on the dark page
    "text": "#F5F5F5",  # main text
    "text_muted": "#9CA3AF",  # secondary text
    "border": "#2D313A",  # thin lines around cards
    "border_hover": "#3A3F4A",  # a card border when the mouse is over it
    "shadow": "rgba(0, 0, 0, 0.25)",  # below the search bar
    # Parking availability (traffic light), always shown together with a text label.
    "available": "#6CD3A5",  # green: plenty of free spaces
    "limited": "#EAB56A",  # amber: getting tight
    "unavailable": "#E57373",  # red: almost full
    "over_budget": "#5B616E",  # grey: more expensive than the user's price limit
    "on_status": "#111318",  # text on a traffic-light colour (the dark colours are light, so dark text)
    "marker": "#F5F5F5",  # start and destination on the map: white on the dark map
}

LIGHT = {
    "background": "#FFFFFF",
    "surface": "#F5F6F8",
    "accent": "#2563EB",
    "accent_text": "#1D4ED8",
    "text": "#111318",
    "text_muted": "#5B6270",
    "border": "#E3E6EB",
    "border_hover": "#C8CDD5",
    "shadow": "rgba(17, 19, 24, 0.08)",
    # Darker greens, ambers and reds than in the dark palette, so they are readable on white.
    "available": "#15803D",
    "limited": "#B45309",
    "unavailable": "#DC2626",
    "over_budget": "#A1A7B3",
    "on_status": "#FFFFFF",
    "marker": "#111318",  # start and destination: black on the light map
}

# The URL parameter Streamlit reads to choose its theme, and its two values.
THEME_PARAM = "embed_options"
LIGHT_OPTION = "light_theme"
DARK_OPTION = "dark_theme"


def is_light_mode() -> bool:
    """True if the page is shown in the light theme right now.

    The browser tells Streamlit which theme it shows (``st.context.theme.type``).
    Python cannot read ``embed_options`` itself: Streamlit keeps that parameter for the browser.
    In the tests there is no browser, so the type is None and the dark palette is used.
    """
    return st.context.theme.type == "light"


def colors() -> dict[str, str]:
    """The palette of the theme that is shown right now."""
    if is_light_mode():
        return LIGHT
    return DARK


def switch_url(language: str, origin_text: str, destination_text: str) -> str:
    """Address that reloads the page in the other theme, e.g. ``?embed_options=light_theme&lang=en``.

    Reloading the page starts a new session, which would forget everything. So the
    language and the two addresses go along in the address and are read again at
    the start (see ``start_value``). Empty addresses are left out.
    """
    if is_light_mode():
        params = {THEME_PARAM: DARK_OPTION}
    else:
        params = {THEME_PARAM: LIGHT_OPTION}
    params["lang"] = language
    if origin_text:
        params["from"] = origin_text
    if destination_text:
        params["to"] = destination_text
    return "?" + urlencode(params)  # urlencode writes e.g. "Zürich" so that it is safe in an address


def start_value(name: str, default: str) -> str:
    """Value of a URL parameter that ``switch_url`` sent along, or ``default``.

    The parameter is removed from the address after reading, so a later reload
    of the page does not bring back old values. ``embed_options`` stays.
    """
    value = st.query_params.get(name)
    if value is None:
        return default
    del st.query_params[name]
    return value
