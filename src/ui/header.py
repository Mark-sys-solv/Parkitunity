"""Top of the page: navigation bar (logo, links, light / dark switch, language switch) and the hero.

The links jump to anchors further down the page (``anchor`` below), so they
need no extra pages and no JavaScript.
"""

import html
from pathlib import Path

import streamlit as st

from src.ui import theme
from src.ui.language import current_language, render_language_switch, tr

# Anchor ids of the page sections (the targets of the navigation links).
RESULTS_ANCHOR = "results"
DETAILS_ANCHOR = "details"
ABOUT_ANCHOR = "about"

# The logo is in the folder "static". Streamlit serves the files of this folder at the address
# "app/static/<file name>" ([server] enableStaticServing in .streamlit/config.toml).
STATIC_DIR = Path(__file__).parent.parent.parent / "static"
STATIC_URL = "app/static/"
LOGO_LIGHT_MODE = "logo-light-mode.png"  # navy and blue letters, for the white page
LOGO_DARK_MODE = "logo-dark-mode.png"  # white and light blue letters, for the dark page
ICON_PATH = STATIC_DIR / "icon.png"  # the blue "P" alone, shown in the browser tab (app.py)

# Icons of the light / dark switch (simple line drawings; "currentColor" = the colour of the text).
SUN_ICON = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">'
            '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4'
            'M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>')
MOON_ICON = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round">'
             '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>')


def anchor(anchor_id: str) -> None:
    """An invisible jump target for the navigation links."""
    st.markdown(f'<div id="{anchor_id}" class="pk-anchor"></div>', unsafe_allow_html=True)


def nav_links() -> list[tuple[str, str]]:
    """(text, anchor id) of the links on the right of the navigation bar."""
    return [
        (tr("Karte", "Map"), RESULTS_ANCHOR),
        (tr("Prognose", "Forecast"), DETAILS_ANCHOR),
        (tr("Über", "About"), ABOUT_ANCHOR),
    ]


def logo_html() -> str:
    """The parkitunity logo as HTML, in the colours that suit the current theme.

    The ``width`` and ``height`` are the size of the picture file. The CSS makes it
    smaller (class ``pk-logo``), but the browser already knows the shape before the
    picture has loaded, so the navigation bar does not jump.
    """
    if theme.is_light_mode():
        file_name = LOGO_LIGHT_MODE
    else:
        file_name = LOGO_DARK_MODE
    return f'<div class="pk-logo"><img src="{STATIC_URL}{file_name}" alt="parkitunity" width="805" height="137"></div>'


def render_theme_switch() -> None:
    """Sun or moon button: reloads the page in the light or the dark theme (see theme.switch_url).

    In the dark theme it shows a sun (= switch to light), in the light theme a moon.
    """
    if theme.is_light_mode():
        icon = MOON_ICON
        text = tr("Dunkler Modus", "Dark mode")
    else:
        icon = SUN_ICON
        text = tr("Heller Modus", "Light mode")
    # The addresses go along, so the search is still filled in after the reload.
    url = theme.switch_url(current_language(), st.session_state.get("origin_query", ""),
                           st.session_state.get("destination_query", ""))
    st.markdown(
        f'<a class="pk-theme-switch" href="{html.escape(url)}" target="_self" title="{html.escape(text)}" '
        f'aria-label="{html.escape(text)}">{icon}</a>',
        unsafe_allow_html=True,
    )


def render_nav() -> None:
    """Logo on the left; links, the light / dark switch and the language switch DE | EN on the right."""
    with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center", key="nav"):
        st.markdown(logo_html(), unsafe_allow_html=True)
        with st.container(horizontal=True, horizontal_alignment="right", vertical_alignment="center",
                          gap="medium", width="content", key="nav_actions"):
            links = ""
            for text, target in nav_links():
                links += f'<a class="pk-nav-link" href="#{target}" target="_self">{html.escape(text)}</a>'
            st.markdown(f'<nav class="pk-nav-links">{links}</nav>', unsafe_allow_html=True)
            render_theme_switch()
            render_language_switch()


def render_hero() -> None:
    """Headline and subtitle, centred."""
    with st.container(key="hero"):
        st.title(tr("Weniger suchen. Mehr ankommen.", "Less searching. More arriving."), anchor=False,
                 text_alignment="center")
        st.markdown(
            '<div class="pk-hero-sub">'
            + html.escape(tr("Finde den richtigen Parkplatz, bevor du losfährst.",
                             "Find the right parking spot before you leave."))
            + "</div>",
            unsafe_allow_html=True,
            text_alignment="center",
        )
