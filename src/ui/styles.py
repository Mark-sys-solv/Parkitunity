# AI citation: this file was written with Claude (Anthropic).
"""All custom CSS of the app in one place (layout, typography, colours and spacing).

Most of the look comes from Streamlit's own theme (``.streamlit/config.toml``);
this CSS only adds what the theme cannot do. Its colours come from the light or
the dark palette in ``theme.py``. Elements are found by

- ``.st-key-<key>``: Streamlit adds this class to every container and widget with a ``key``,
- ``data-testid``: Streamlit's own names of its elements (e.g. ``stMainBlockContainer``),
- ``pk-…`` classes: our own HTML snippets in ``st.markdown``.
"""

import streamlit as st

from src.ui import backend, theme
from src.ui.map_view import MAP_HEIGHT_PHONE_PX, MAP_KEY


def build_css(palette: dict[str, str]) -> str:
    """The whole stylesheet, with the colours of one palette (``theme.DARK`` or ``theme.LIGHT``).

    Careful: never write "<" followed by a letter inside the CSS (not even in a comment). st.html
    runs the HTML through a safety filter (DOMPurify) that then deletes the whole style block.
    """
    p = palette  # short name, because it is used very often below
    return f"""
<style>
/* ---------- Page ---------- */
/* Streamlit's top bar (menu, "Running ...") is replaced by our own navigation bar. */
[data-testid="stHeader"] {{ display: none; }}
/* Centred page, not wider than a large laptop screen. */
[data-testid="stMainBlockContainer"] {{ max-width: 1400px; padding: 1rem 2.5rem 3rem; }}
/* Streamlit pulls every text block up by 1rem to make up for the space below a paragraph. Our own
   HTML snippets (classes starting with "pk-") have no such space, so they must not be pulled up. */
[data-testid="stMarkdownContainer"]:has(> [class^="pk-"]) {{ margin-bottom: 0; }}
.pk-muted {{ color: {p['text_muted']}; font-size: 0.85rem; line-height: 1.4; }}
.pk-strong {{ color: {p['text']}; font-weight: 600; }}
.pk-green {{ color: {p['available']}; }}
.pk-orange {{ color: {p['limited']}; }}
.pk-red {{ color: {p['unavailable']}; }}
.pk-blue {{ color: {p['accent']}; font-weight: 700; }}
/* Notes and warnings: quieter and more compact than Streamlit's default boxes. */
[data-testid="stAlertContainer"] {{ padding: 0.65rem 0.9rem; font-size: 0.875rem; }}

/* ---------- Navigation bar ---------- */
.st-key-nav {{ padding: 0.35rem 0 0.85rem; border-bottom: 1px solid {p['border']}; }}
/* Logo (header.logo_html): the picture is scaled to a fixed height; the width follows. */
.pk-logo img {{ display: block; height: 30px; width: auto; }}
.pk-nav-links {{ display: flex; gap: 1.75rem; }}
.pk-nav-links a.pk-nav-link {{
    color: {p['text_muted']}; text-decoration: none; font-size: 0.9rem; font-weight: 500; transition: color 0.15s;
}}
.pk-nav-links a.pk-nav-link:hover {{ color: {p['text']}; }}

/* Sun / moon button: switches between the light and the dark theme (it stays visible on phones). */
.pk-theme-switch {{
    display: inline-flex; align-items: center; justify-content: center; width: 2.1rem; height: 2.1rem;
    border: 1px solid {p['border']}; border-radius: 50%; color: {p['text_muted']};
    transition: color 0.15s, border-color 0.15s;
}}
.pk-theme-switch:hover {{ color: {p['text']}; border-color: {p['border_hover']}; }}
.pk-theme-switch svg {{ width: 1.05rem; height: 1.05rem; }}

/* ---------- Hero ---------- */
.st-key-hero {{ padding: 1.75rem 0 1.25rem; gap: 0.5rem; }}
/* The bottom padding makes up for the 1rem that Streamlit pulls every text block up. */
.st-key-hero h1 {{ font-size: 2.75rem; line-height: 1.1; letter-spacing: -0.035em; padding: 0 0 1.1rem; }}
.pk-hero-sub {{ color: {p['text_muted']}; font-size: 1.1rem; }}

/* ---------- Search bar ---------- */
.st-key-search_card {{
    max-width: 1120px; margin: 0 auto; padding: 1rem 1.25rem 0.4rem; gap: 0.25rem;
    background: {p['surface']}; border: 1px solid {p['border']}; border-radius: 16px;
    box-shadow: 0 10px 30px {p['shadow']};
}}
.st-key-search_card [data-testid="stWidgetLabel"] p {{ font-size: 0.8rem; font-weight: 500; color: {p['text_muted']}; }}
.st-key-search_options [data-testid="stCaptionContainer"] {{ margin-left: 0.5rem; }}
/* Address problems and other notes right below the search bar, just as wide. */
.st-key-search_messages, .st-key-page_notes {{ max-width: 1120px; width: 100%; margin: 0 auto; }}

/* ---------- Section titles ---------- */
.pk-anchor {{ position: relative; top: -1rem; }}
.pk-section-head {{ display: flex; align-items: baseline; justify-content: space-between; gap: 1rem; }}
.pk-section-title {{ font-size: 1.2rem; font-weight: 650; letter-spacing: -0.015em; color: {p['text']}; }}
.st-key-results {{ margin-top: 1.25rem; }}
.st-key-details {{ margin-top: 2.5rem; }}

/* ---------- Car park cards (key garage_card_1, garage_card_2_selected, ...) ---------- */
[class*="st-key-garage_card_"] {{ padding: 0.95rem 1.1rem 0.6rem; gap: 0.5rem; transition: border-color 0.15s; }}
[class*="st-key-garage_card_"]:hover {{ border-color: {p['border_hover']}; }}
[class*="st-key-garage_card_"][class*="_selected"] {{ border-color: {p['accent']}; }}
.pk-card-head {{ display: flex; align-items: flex-start; gap: 0.75rem; }}
.pk-rank {{
    flex: none; width: 1.6rem; height: 1.6rem; margin-top: 0.05rem; border-radius: 50%;
    display: flex; align-items: center; justify-content: center;
    background: {p['border']}; color: {p['text_muted']}; font-size: 0.8rem; font-weight: 600;
}}
/* Rank 1 is the recommendation: a blue number and a blue subtitle. */
[class*="st-key-garage_card_1"] .pk-rank {{ background: {p['accent']}; color: #ffffff; }}
[class*="st-key-garage_card_1"] .pk-label {{ color: {p['accent_text']}; }}
.pk-card-title {{ flex: 1; min-width: 0; }}
.pk-name {{ font-weight: 600; font-size: 1rem; line-height: 1.35; }}
.pk-label {{ font-size: 0.82rem; color: {p['text_muted']}; }}
.pk-price {{ flex: none; text-align: right; font-size: 0.95rem; line-height: 1.35; }}
.pk-price .pk-muted {{ font-size: 0.78rem; }}
.pk-facts {{ display: flex; flex-wrap: wrap; align-items: center; gap: 0.25rem 1rem; font-size: 0.85rem; padding-left: 2.35rem; }}
.pk-status {{ display: inline-flex; align-items: center; gap: 0.45rem; color: {p['text']}; font-weight: 500; }}
.pk-dot {{ display: inline-block; width: 0.5rem; height: 0.5rem; border-radius: 50%; background: currentColor; }}
[class*="st-key-chevron_"] button p {{ font-size: 0.85rem; font-weight: 500; }}
/* The answer "car or public transport?" below the cards. */
.st-key-verdict {{ padding: 0.75rem 1rem; border: 1px solid {p['border']}; border-radius: 12px; }}
.pk-verdict {{ font-size: 0.9rem; color: {p['text']}; }}

/* ---------- Map ---------- */
.st-key-{MAP_KEY} {{ border: 1px solid {p['border']}; border-radius: 16px; overflow: hidden; }}
.pk-map-legend {{ display: flex; flex-wrap: wrap; gap: 0.3rem 1rem; font-size: 0.78rem; color: {p['text_muted']}; }}
.pk-swatch {{
    display: inline-block; width: 0.65rem; height: 0.65rem; border-radius: 50%; margin-right: 0.4rem; vertical-align: -0.05rem;
}}

/* ---------- Details: forecast ---------- */
.pk-forecast-head {{ display: flex; align-items: center; justify-content: space-between; gap: 0.75rem; flex-wrap: wrap; }}
.pk-pill {{ border-radius: 999px; padding: 0.2rem 0.75rem; font-size: 0.8rem; font-weight: 600; white-space: nowrap; }}
.pk-pill.pk-green {{ background: {p['available']}1f; }}
.pk-pill.pk-orange {{ background: {p['limited']}1f; }}
.pk-pill.pk-red {{ background: {p['unavailable']}1f; }}
.pk-number {{ font-weight: 600; font-size: 1.3rem; line-height: 1.3; white-space: nowrap; color: {p['text']}; }}
.pk-number.pk-green {{ color: {p['available']}; }}
.pk-number.pk-orange {{ color: {p['limited']}; }}
.pk-number.pk-red {{ color: {p['unavailable']}; }}
.st-key-forecast_numbers [data-testid="stHorizontalBlock"] {{ flex-wrap: nowrap; }}
.st-key-forecast_numbers [data-testid="stColumn"] {{ min-width: 0; }}
.pk-fact-list {{ border-top: 1px solid {p['border']}; font-size: 0.875rem; }}
.pk-fact {{ display: flex; justify-content: space-between; gap: 1rem; padding: 0.55rem 0; border-bottom: 1px solid {p['border']}; }}
.pk-legend {{ display: flex; flex-wrap: wrap; justify-content: center; gap: 0.25rem 1.5rem; font-size: 0.8rem; color: {p['text_muted']}; }}

/* ---------- Details: car or public transport (the recommended card has a key ending in "_best") ---------- */
[class*="st-key-mode_card_"] {{ padding: 1.25rem 1.4rem; }}
[class*="st-key-mode_card_"][class*="_best"] {{ border-color: {p['accent']}; }}
[class*="st-key-mode_card_"] hr {{ margin: 0.35rem 0; }}
.pk-check {{
    font-size: 0.75rem; font-weight: 600; color: #ffffff; background: {p['accent']};
    padding: 0.15rem 0.65rem; border-radius: 999px; white-space: nowrap;
}}
.pk-name {{ color: {p['text']}; }}
.pk-title {{ font-weight: 600; font-size: 1rem; }}
.pk-route {{ margin-bottom: 0.75rem; }}
/* Rows of key numbers stay side by side on phones (Streamlit stacks columns below 640 px). */
[class*="st-key-mode_card_"] [data-testid="stHorizontalBlock"],
.st-key-mode_savings [data-testid="stHorizontalBlock"] {{ flex-wrap: nowrap; }}
[class*="st-key-mode_card_"] [data-testid="stColumn"],
.st-key-mode_savings [data-testid="stColumn"] {{ min-width: 0; }}

/* ---------- Footer ---------- */
.st-key-footer {{ margin-top: 3rem; padding-top: 1.5rem; border-top: 1px solid {p['border']}; gap: 0.5rem; }}
.pk-footer-text {{ color: {p['text_muted']}; font-size: 0.85rem; max-width: 46rem; line-height: 1.55; }}
.st-key-footer .pk-logo img {{ height: 24px; }}

/* ---------- Smaller screens ---------- */
/* Tablets and small laptops: the search fields get less space, so a bit less padding. */
@media (max-width: 1024px) {{
    [data-testid="stMainBlockContainer"] {{ padding: 1rem 1.5rem 2.5rem; }}
    .st-key-hero h1 {{ font-size: 2.3rem; }}
}}
/* Phones: Streamlit stacks the columns; less empty space and a shorter map.
   AI citation: phone layout written with an AI coding assistant on 2026-12-01, adapted 2026-12-02. */
@media (max-width: 640px) {{
    [data-testid="stMainBlockContainer"] {{ padding: 0.75rem 0.9rem 2rem; }}
    /* Navigation bar: only the logo, the light / dark switch and DE | EN, so that they fit on one line.
       The links are hidden together with their box, otherwise the empty box still takes a gap. */
    [data-testid="stElementContainer"]:has(> [data-testid="stMarkdown"] .pk-nav-links) {{ display: none; }}
    .st-key-nav_actions {{ gap: 0.6rem; }}
    .st-key-nav .pk-logo img {{ height: 26px; }}
    .st-key-hero {{ padding: 1.25rem 0 0.75rem; }}
    .st-key-hero h1 {{ font-size: 1.9rem; }}
    .pk-hero-sub {{ font-size: 1rem; }}
    .st-key-search_card {{ padding: 0.9rem 0.9rem 0.4rem; }}
    [class*="st-key-garage_card_"], [class*="st-key-mode_card_"] {{ padding: 0.9rem 1rem; }}
    .pk-facts {{ padding-left: 0; }}
    /* The four priority options must fit next to each other on a narrow screen. */
    .st-key-priority button {{ padding-left: 0.4rem; padding-right: 0.4rem; }}
    .st-key-priority button p {{ font-size: 0.78rem; }}
    .pk-number {{ font-size: 1.15rem; }}
    /* The map fills its outer box (Streamlit gives that box the class "st-key-" + widget key and the fixed
       height of st.pydeck_chart), so making the box shorter makes the map shorter. */
    .st-key-{MAP_KEY} {{ height: {MAP_HEIGHT_PHONE_PX}px !important; }}
}}
</style>
"""


def inject_styles() -> None:
    """Add the CSS to the page (once per run, at the top of app.py), in the colours of the current theme."""
    st.html(build_css(theme.colors()))


def free_color_class(free: int) -> str:
    """CSS class for a number of free spots (thresholds: config)."""
    return {"good": "pk-green", "tight": "pk-orange", "full": "pk-red"}[backend.availability(free)]
