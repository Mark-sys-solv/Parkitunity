"""Top of the page: navigation bar (logo, city, links, light / dark switch, language) and the city hero.

AI use: The initial version was created with the help of Claude Code
(Anthropic) to design and structure the navigation bar and city hero,
including city selection, language options and theme switching.
HTML replaced by Streamlit elements with Claude Code (Anthropic)
on 2026-12-03.

The links jump to the section titles further down the page (``st.header(anchor=...)``), so
they need no extra pages and no JavaScript. The hero shows a photo of the chosen city
(``src/ui/cities.py``) behind its text: the photo and a dark shade come from the CSS
(styles.py), the text is made of normal Streamlit elements.
"""

import html
from pathlib import Path

import streamlit as st

from src.ui import cities, theme
from src.ui.language import current_language, render_language_switch, tr
from src.ui.text import plain

# Anchor ids of the page sections (the targets of the navigation links).
RESULTS_ANCHOR = "results"
DETAILS_ANCHOR = "details"
ABOUT_ANCHOR = "about"

# The logo and the city photos are in the folder "static". Streamlit serves the files of this folder at
# the address "app/static/<file name>" ([server] enableStaticServing in .streamlit/config.toml).
STATIC_DIR = Path(__file__).parent.parent.parent / "static"
STATIC_URL = "/app/static/"  # the same folder as an address for the browser
LOGO_LIGHT_MODE = "logo-light-mode.png"  # navy and blue letters, for the white page
LOGO_DARK_MODE = "logo-dark-mode.png"  # white and light blue letters, for the dark page
LOGO_SIZE_PX = (805, 137)  # width and height of the logo files
ICON_PATH = STATIC_DIR / "icon.png"  # the blue "P" alone, shown in the browser tab (app.py)

# Icons of the light / dark switch (simple line drawings; "currentColor" = the colour of the text).
SUN_ICON = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">'
            '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4'
            'M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>')
MOON_ICON = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round">'
             '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>')


def nav_links() -> list[tuple[str, str]]:
    """The links on the right of the navigation bar.

    Returns:
        (text, anchor id) per link: Map, Forecast, About.
    """
    return [
        (tr("Karte", "Map"), RESULTS_ANCHOR),
        (tr("Prognose", "Forecast"), DETAILS_ANCHOR),
        (tr("Über", "About"), ABOUT_ANCHOR),
    ]


def nav_links_markdown() -> str:
    """The navigation links as Markdown, e.g. "[Map](#results) [Forecast](#details) [About](#about)".

    Streamlit opens a link that starts with "#" in the same tab: it only scrolls down the page.

    Returns:
        The links, separated by spaces.
    """
    links = []
    for text, target in nav_links():
        links.append(f"[{plain(text)}](#{target})")
    return " ".join(links)


def logo_path() -> Path:
    """The logo file in the colours that suit the current theme.

    Returns:
        The light-mode or the dark-mode logo in ``static/``.
    """
    if theme.is_light_mode():
        return STATIC_DIR / LOGO_LIGHT_MODE
    return STATIC_DIR / LOGO_DARK_MODE


def logo_url() -> str:
    """The address of the logo file for the browser.

    Returns:
        e.g. "/app/static/logo-dark-mode.png".
    """
    return STATIC_URL + logo_path().name


def render_logo(key: str, height_px: int) -> None:
    """Show the Parkitunity logo (st.image) in a container with ``key``.

    The width is calculated from the size of the file, so the picture keeps its shape.
    The logo is given as an address, not as a file: with a file, Streamlit would shrink the
    picture to the small width first, and it would look blurry on sharp (retina) screens.
    With the address, the browser gets the large file and shrinks it itself, so it stays sharp.

    Args:
        key: Container key (the CSS styles the logo by it).
        height_px: Height of the logo in pixels.
    """
    width, height = LOGO_SIZE_PX
    with st.container(key=key, width="content"):
        st.image(logo_url(), width=round(height_px * width / height))


def render_theme_switch() -> None:
    """Sun or moon button: reloads the page in the light or the dark theme (see theme.switch_url).

    In the dark theme it shows a sun (= switch to light), in the light theme a moon.
    This is the only visible HTML snippet of the page: the theme can only be chosen when the
    page loads (Streamlit does not allow Python to set it), and every Streamlit link
    (st.link_button, Markdown links) opens such an address in a new tab instead of reloading
    this one.
    """
    if theme.is_light_mode():
        icon = MOON_ICON
        text = tr("Dunkler Modus", "Dark mode")
    else:
        icon = SUN_ICON
        text = tr("Heller Modus", "Light mode")
    # The addresses go along, so the search is still filled in after the reload.
    url = theme.switch_url(current_language(), st.session_state.get("origin_query", ""),
                           st.session_state.get("destination_query", ""), cities.current_city())
    st.markdown(
        f'<a class="pk-theme-switch" href="{html.escape(url)}" target="_self" title="{html.escape(text)}" '
        f'aria-label="{html.escape(text)}">{icon}</a>',
        unsafe_allow_html=True,
    )


def render_nav() -> None:
    """Logo and city on the left; links, the light / dark switch and DE | EN on the right.

    On phones the city dropdown moves to its own line below (CSS in styles.py).
    """
    with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center", key="nav"):
        render_logo("logo", 32)
        with st.container(width="content", key="nav_city"):
            cities.render_city_switch()
        with st.container(horizontal=True, horizontal_alignment="right", vertical_alignment="center",
                          gap="medium", width="content", key="nav_actions"):
            with st.container(width="content", key="nav_links"):
                st.markdown(nav_links_markdown())
            render_theme_switch()
            render_language_switch()


def hero_slogan() -> tuple[str, str, list[str]]:
    """The slogan below the city name.

    Returns:
        ``(how, promise, benefits)``: how it works, the promise, and three short benefits.
    """
    how = tr("Wähle deine Stadt. Gib dein Ziel ein.", "Select your city. Enter your destination.")
    promise = tr("Lass künstliche Intelligenz deinen Parkplatz finden.", "Let intelligence find your parking spot.")
    benefits = [tr("Kein Herumkurven.", "No circling."), tr("Kein Stress.", "No stress."),
                tr("Weniger CO₂.", "Less CO₂.")]
    return how, promise, benefits


def hero_badge(city: str) -> tuple[str, bool]:
    """The small pill above the city name.

    Args:
        city: City key.

    Returns:
        ``(text, live)``: the text, and True if it gets the green "live" dot.
    """
    if cities.has_live_data(city):
        return tr("Live-Parkdaten", "Live parking data"), True
    return tr("Demnächst", "Coming soon"), False


def hero_sub(city: str) -> str:
    """What the app offers in this city (with or without an ML forecast, or "coming soon").

    Args:
        city: City key.

    Returns:
        One or two sentences in the chosen language.
    """
    if cities.has_forecast(city):
        return tr("Freie Plätze live, ML-Prognosen für die nächsten Stunden und der schnellste Weg ans Ziel.",
                  "Live free spaces, ML forecasts for the next hours and the fastest way to your destination.")
    if cities.has_live_data(city):
        return tr("Freie Plätze aller Parkhäuser live und der schnellste Weg ans Ziel. Eine ML-Prognose gibt es "
                  "hier noch nicht: Alle Zahlen zeigen die aktuelle Belegung.",
                  "Live free spaces of every car park and the fastest way to your destination. There is no ML "
                  "forecast here yet: all numbers show the current occupancy.")
    return tr(f"Parkitunity kommt bald nach {cities.city_name(city)}.",
              f"Parkitunity is coming to {cities.city_name(city)} soon.")


def photo_credit_markdown(city: str) -> str:
    """Link to the photo on Wikimedia Commons with author and licence.

    The address is written in <...>, so brackets in a file name do not end the link.

    Args:
        city: City key.

    Returns:
        The link as Markdown; "" without a photo file.
    """
    if not cities.photo_url(city):
        return ""
    return f"[{plain(cities.photo_credit(city))}](<{cities.CITIES[city]['source']}>)"


def render_hero(city: str) -> None:
    """Show the big photo of the chosen city with its name, the slogan and what the app offers there.

    The key "hero_city_<city>" gives the CSS the photo of the city (styles.hero_photos). A new key
    is a new element, so after a city switch the photo fades in again. Order of the text:
    badge, city name, slogan (how it works, the promise, three benefits), the city's sub text.

    Args:
        city: City key.
    """
    badge, live = hero_badge(city)
    how, promise, benefits = hero_slogan()
    badge_key = "hero_badge"
    if live:
        badge_key = "hero_badge_live"  # the CSS adds the pulsing green dot
    with st.container(key=f"hero_city_{city}", gap=None):
        with st.container(key="hero_text", gap=None):
            with st.container(key=badge_key, width="content"):
                st.markdown(plain(badge))
            st.title(plain(cities.city_name(city)), anchor=False)  # the h1 of the page
            st.caption(plain(how))
            st.subheader(plain(promise), anchor=False)
            with st.container(key="hero_benefits", horizontal=True, gap="xsmall"):
                for benefit in benefits:
                    st.badge(benefit, icon=":material/check:", color="green")
            with st.container(key="hero_sub"):
                st.markdown(plain(hero_sub(city)))
        credit = photo_credit_markdown(city)
        if credit:
            with st.container(key="hero_credit", width="content"):
                st.markdown(credit)
            with st.container(key="hero_photo_text"):  # only for screen readers (see styles.py)
                st.caption(plain(cities.photo_description(city)))
