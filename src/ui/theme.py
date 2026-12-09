"""Colours of the app: a dark palette and a light palette ("white mode").

AI use: the light mode was written with Claude Opus 5.5 on 2026-12-03.
The initial version was created with the help of Claude Code
(Anthropic) to define the colour palette and ensure consistent styling
across the user interface.

Streamlit draws its own widgets (buttons, inputs, tabs, ...) with the colours in
``.streamlit/config.toml`` ([theme.dark] and [theme.light]). Our own parts (CSS,
map, charts) take their colours from the two dictionaries below. If you change a
colour, change it in both files (a test checks that they match).

Which palette is shown:
- Without a choice, Streamlit follows the setting of the device (light or dark).
- The sun / moon button in the navigation bar reloads the page with
  ``?embed_options=light_theme`` (or ``dark_theme``) in the address. Streamlit
  reads this URL parameter itself and shows its light (or dark) theme. This is a
  workaround: Streamlit has no Python command to change the theme while the page
  is open.
"""

from urllib.parse import urlencode

import streamlit as st

DARK = {
    "background": "#080D18",  # page: deep navy
    "surface": "#111A2B",  # cards and inputs
    "accent": "#287BFF",  # electric blue: buttons, the selected and the recommended car park
    "accent_text": "#6FA8FF",  # the accent as text colour: easier to read on the dark page
    "text": "#F5F7FF",  # main text
    "text_muted": "#8B9BB4",  # secondary text
    "border": "#1D2940",  # thin lines around cards
    "border_hover": "#2C3B58",  # a card border when the mouse is over it
    "shadow": "rgba(0, 0, 0, 0.45)",  # below the search bar and the cards
    "nav": "rgba(8, 13, 24, 0.78)",  # see-through background of the navigation bar
    # Parking availability (traffic light), always shown together with a text label.
    "available": "#22C58B",  # green: plenty of free spaces
    "limited": "#F5B54A",  # amber: getting tight
    "unavailable": "#FF6B6B",  # red: almost full
    "over_budget": "#4A5670",  # grey: more expensive than the user's price limit
    "on_status": "#080D18",  # text on a traffic-light colour (the dark colours are light, so dark text)
    "marker": "#F5F7FF",  # start and destination on the map: white on the dark map
}

LIGHT = {
    "background": "#F6F8FC",
    "surface": "#FFFFFF",
    "accent": "#1A6BF0",
    "accent_text": "#1557D0",
    "text": "#0A1222",
    "text_muted": "#5A6A85",
    "border": "#E3E8F1",
    "border_hover": "#C9D2E1",
    "shadow": "rgba(15, 23, 42, 0.08)",
    "nav": "rgba(246, 248, 252, 0.82)",
    # Darker greens, ambers and reds than in the dark palette, so they are readable on white.
    "available": "#0B8457",
    "limited": "#B45309",
    "unavailable": "#D92D20",
    "over_budget": "#A3AEC2",
    "on_status": "#FFFFFF",
    "marker": "#0A1222",  # start and destination: black on the light map
}

# The URL parameter Streamlit reads to choose its theme, and its two values.
THEME_PARAM = "embed_options"
LIGHT_OPTION = "light_theme"
DARK_OPTION = "dark_theme"


def is_light_mode() -> bool:
    """Check whether the page is shown in the light theme right now.

    The browser tells Streamlit which theme it shows (``st.context.theme.type``).
    Python cannot read ``embed_options`` itself: Streamlit keeps that parameter for the browser.
    In the tests there is no browser, so the type is None and the dark palette is used.

    Returns:
        True for the light theme, False for the dark theme (and in the tests).
    """
    return st.context.theme.type == "light"


def colors() -> dict[str, str]:
    """The palette of the theme that is shown right now.

    Returns:
        ``LIGHT`` or ``DARK``.
    """
    if is_light_mode():
        return LIGHT
    return DARK


def switch_url(language: str, origin_text: str, destination_text: str, city: str = "") -> str:
    """Address that reloads the page in the other theme, e.g. ``?embed_options=light_theme&lang=en``.

    Reloading the page starts a new session, which would forget everything. So the
    language, the chosen city and the two addresses go along in the address and are
    read again at the start (see ``start_value``). Empty values are left out.

    Args:
        language: "de" or "en".
        origin_text: Text of the start field.
        destination_text: Text of the destination field.
        city: City key ("" = leave it out).

    Returns:
        The query string, starting with "?".
    """
    if is_light_mode():
        params = {THEME_PARAM: DARK_OPTION}
    else:
        params = {THEME_PARAM: LIGHT_OPTION}
    params["lang"] = language
    if city:
        params["city"] = city
    if origin_text:
        params["from"] = origin_text
    if destination_text:
        params["to"] = destination_text
    return "?" + urlencode(params)  # urlencode writes e.g. "Zürich" so that it is safe in an address


def start_value(name: str, default: str) -> str:
    """Value of a URL parameter that ``switch_url`` sent along, or ``default``.

    The parameter is removed from the address after reading, so a later reload
    of the page does not bring back old values. ``embed_options`` stays.

    Args:
        name: Name of the parameter, e.g. "lang".
        default: Used if the parameter is not in the address.

    Returns:
        The value from the address, or ``default``.
    """
    value = st.query_params.get(name)
    if value is None:
        return default
    del st.query_params[name]
    return value
