"""All custom CSS of the app in one place (layout, typography, colours, spacing and motion).

AI use: written with Claude (Anthropic); redesign written with Claude Opus 5.5
on 2026-12-03; moved from our own HTML snippets to native Streamlit elements with
Claude Code (Anthropic) on 2026-12-03. The phone and touch rules are marked in the CSS.

Most of the look comes from Streamlit's own theme (``.streamlit/config.toml``);
this CSS adds what the theme cannot do. Its colours come from the light or the
dark palette in ``theme.py``. The page is built only from Streamlit elements
(st.markdown, st.caption, st.badge, st.progress, ...). The CSS finds them by

- ``.st-key-<key>``: Streamlit adds this class to every container and widget with a ``key``,
  e.g. ``st.container(key="overview")`` -> ``.st-key-overview``. This is how we style
  single parts of the page without writing our own HTML,
- ``data-testid``: Streamlit's own names of its elements, e.g. ``stCaptionContainer`` for
  st.caption, ``stMarkdownContainer`` for st.markdown, ``stProgressBarTrack`` for st.progress.

These class names and test ids are not an official interface of Streamlit: a
Streamlit update can rename them, and then single rules stop working.

The only visible HTML left is the light / dark switch (``.pk-theme-switch``, see
header.py); ``search.scroll_to_results`` adds a small script without visible HTML.

Design: a calm, premium look. Deep navy page, cards a little lighter, one electric
blue accent, green / amber / red only for availability. Big numbers, generous
spacing, thin borders, round corners and only short, soft animations.
"""

import streamlit as st

from src.ui import cities, theme
from src.ui.map_view import MAP_HEIGHT_PHONE_PX, MAP_KEY

# Motion: one smooth curve for all animations (fast start, soft end).
EASE = "cubic-bezier(0.2, 0.7, 0.2, 1)"
# Selectors used several times below.
CAPTION = '[data-testid="stCaptionContainer"]'  # st.caption
TEXT = '[data-testid="stMarkdownContainer"]'  # st.markdown (and the inside of headings and button labels)
ELEMENT = '[data-testid="stElementContainer"]'  # the box around every element (text, button, ...)
MARKDOWN = '[data-testid="stMarkdown"]'  # around st.markdown and st.caption, but not around button labels
ICON = 'span[role="img"][translate="no"]'  # a :material/...: icon inside a text
TRACK = '[data-testid="stProgressBarTrack"]'  # the grey track of st.progress; its child is the bar


def hero_photos() -> str:
    """Per city: the photo behind the hero and two animations (the photo fades in, the text rises a little).

    The hero container has the key "hero_city_<city>" (header.render_hero), so every city has its
    own rule. A CSS animation only starts again when its name changes, so every city also gets its
    own animation names ("pk-photo-zurich", "pk-photo-basel", ...). A city without a photo file gets
    no photo rule: then the dark blue gradient of the hero is shown.

    Returns:
        The CSS rules as text.
    """
    text = ""
    for city in cities.CITIES:
        text += ("@keyframes pk-photo-" + city + " { from { opacity: 0; transform: scale(1.06); } "
                 "to { opacity: 1; transform: scale(1); } }\n")
        text += ("@keyframes pk-rise-" + city + " { from { opacity: 0; transform: translateY(14px); } "
                 "to { opacity: 1; transform: none; } }\n")
        url = cities.photo_url(city)
        if url:
            text += (".st-key-hero_city_" + city + "::before { background-image: url('" + url + "'); "
                     "animation-name: pk-photo-" + city + "; }\n")
        text += ".st-key-hero_city_" + city + " .st-key-hero_text { animation-name: pk-rise-" + city + "; }\n"
    return text


def pin_icon(color: str) -> str:
    """A location pin as a CSS background picture (shown in the city dropdown).

    The SVG drawing is written into the address itself ("data:"). "<", ">" and "#" are
    written as %3C, %3E and %23: the safety filter of st.html would delete the whole
    style block if it found "<" followed by a letter (see build_css).

    Args:
        color: Stroke colour as "#rrggbb".

    Returns:
        A CSS ``url(...)`` value.
    """
    stroke = color.replace("#", "%23")
    return ("url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' "
            f"stroke='{stroke}' stroke-width='2.2' stroke-linecap='round' stroke-linejoin='round'%3E"
            "%3Cpath d='M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z'/%3E%3Ccircle cx='12' cy='10' r='3'/%3E"
            "%3C/svg%3E\")")


def build_css(palette: dict[str, str]) -> str:
    """The whole stylesheet, with the colours of one palette (``theme.DARK`` or ``theme.LIGHT``).

    Careful: never write "<" followed by a letter inside the CSS (not even in a comment). st.html
    runs the HTML through a safety filter (DOMPurify) that then deletes the whole style block.
    Colours like ``{p['accent']}1f`` add two hex digits of transparency (1f = 12 %) to a colour.

    Args:
        palette: ``theme.DARK`` or ``theme.LIGHT``.

    Returns:
        A ``<style>`` block as text.
    """
    p = palette  # short name, because it is used very often below
    return f"""
<style>
/* ---------- Page ---------- */
/* Streamlit's top bar (menu, "Running ...") is replaced by our own navigation bar. */
[data-testid="stHeader"] {{ display: none; }}
/* Centred page, not wider than a large laptop screen. */
[data-testid="stMainBlockContainer"] {{ max-width: 1280px; padding: 0 2.5rem 3rem; }}
/* iPhone: keep the font size when the phone is turned sideways, and no grey box over a tapped link or button. */
html {{ -webkit-text-size-adjust: 100%; text-size-adjust: 100%; }}
a, button {{ -webkit-tap-highlight-color: transparent; }}
::selection {{ background: {p['accent']}40; }}
/* Headings: no link symbol next to them, and the sticky navigation bar must not cover them after a jump. */
[data-testid="stHeaderActionElements"] {{ display: none; }}
h1[id], h2[id], h3[id] {{ scroll-margin-top: 5.5rem; }}
/* Streamlit's "Press Enter to submit form" hint inside the search fields: hidden (Enter still works). */
[data-testid="InputInstructions"] {{ display: none; }}
/* Texts (st.markdown, st.caption): Streamlit gives every paragraph 1rem of space below and takes it back
   with -1rem on the box around the text. Here the last paragraph gets no space and the box takes nothing
   back. That looks the same, but the rules below can now give a text its own margins (e.g. "margin: 0")
   without the next element sliding up over it. ":where" keeps this rule weaker than the rules below. */
{MARKDOWN} {TEXT}, {MARKDOWN} {CAPTION}, [data-testid="stHeading"] {TEXT} {{ margin-bottom: 0; }}
/* Small texts (st.caption) in the grey of the palette. Streamlit makes them see-through (opacity),
   which would also fade the colours the rules below give them (e.g. the blue words above the titles). */
{CAPTION} {{ opacity: 1; color: {p['text_muted']}; }}
:where({MARKDOWN} {TEXT}, {MARKDOWN} {CAPTION}) > :last-child {{ margin-bottom: 0; }}
/* Notes and warnings: quieter and more compact than Streamlit's default boxes. */
[data-testid="stAlertContainer"] {{ padding: 0.7rem 1rem; font-size: 0.875rem; border-radius: 14px; }}
/* Main buttons: a soft blue glow below. */
[data-testid="stBaseButton-primary"], [data-testid="stBaseButton-primaryFormSubmit"] {{
    font-weight: 600; box-shadow: 0 10px 24px -12px {p['accent']};
}}
/* The logo is a picture (st.image): no full-screen button when the mouse is over it. */
.st-key-logo [data-testid="stElementToolbar"], .st-key-footer_logo [data-testid="stElementToolbar"] {{ display: none; }}
/* A thin bar (st.progress), e.g. how full all car parks are, or how much of a car park is free. */
[data-testid="stProgress"] > div:not(:has({TRACK})) {{ display: none; }}  /* the empty label above the bar */
[data-testid="stProgress"] {TRACK} {{ height: 6px; border-radius: 999px; background: {p['border']}; }}
[data-testid="stProgress"] {TRACK} > div {{ border-radius: inherit; background: {p['accent']}; }}
[class*="_green"] [data-testid="stProgress"] {TRACK} > div {{ background: {p['available']}; }}
[class*="_orange"] [data-testid="stProgress"] {TRACK} > div {{ background: {p['limited']}; }}
[class*="_red"] [data-testid="stProgress"] {TRACK} > div {{ background: {p['unavailable']}; }}
/* A dot before a text, e.g. the green "live" dot (the container gets the class of its key). */
.st-key-hero_badge_live::before, .st-key-live_badge::before {{
    content: ""; display: inline-block; flex: none; width: 0.5rem; height: 0.5rem; border-radius: 50%;
    background: {p['available']}; animation: pk-pulse 2.4s ease-out infinite;
}}

/* ---------- Motion ---------- */
/* Cards and figures slide in softly when they appear. */
@keyframes pk-fade-up {{ from {{ opacity: 0; transform: translateY(10px); }} to {{ opacity: 1; transform: none; }} }}
/* The green "live" dot sends out a slow ring. */
@keyframes pk-pulse {{
    0% {{ box-shadow: 0 0 0 0 {p['available']}80; }}
    70% {{ box-shadow: 0 0 0 7px {p['available']}00; }}
    100% {{ box-shadow: 0 0 0 0 {p['available']}00; }}
}}
/* People who asked their device for less motion get no animations at all. */
@media (prefers-reduced-motion: reduce) {{
    *, *::before, *::after {{ animation: none !important; transition: none !important; }}
}}

/* ---------- Navigation bar ---------- */
/* It stays at the top while scrolling, slightly see-through with a blur behind it. */
[data-testid="stLayoutWrapper"]:has(> .st-key-nav), .st-key-nav {{ position: sticky; top: 0; z-index: 100; }}
.st-key-nav {{
    padding: 0.75rem 0; background: {p['nav']}; border-bottom: 1px solid {p['border']};
    backdrop-filter: saturate(180%) blur(16px); -webkit-backdrop-filter: saturate(180%) blur(16px);
}}
/* Logo (header.render_logo): the picture is scaled to a fixed height; the width follows. */
.st-key-logo img {{ display: block; height: 32px; width: auto; }}
/* The city dropdown comes right after the logo; the links and switches are pushed to the right. */
.st-key-nav {{ justify-content: flex-start !important; column-gap: 1.25rem; }}
.st-key-nav > :last-child {{ margin-left: auto; }}
/* The dropdown is a text field inside a box (role "group"): a pin icon in the box, the text moved right. */
.st-key-city [role="group"] {{
    border-radius: 999px; background-image: {pin_icon(p['accent_text'])}; background-repeat: no-repeat;
    background-position: 0.85rem center; background-size: 1rem;
}}
/* The city is chosen from the list only (filter_mode=None): no text cursor, a hand like on a button. */
.st-key-city input {{ padding-left: 2.2rem; font-weight: 600; caret-color: transparent; cursor: pointer; }}
/* The links to the sections further down (Markdown links in one line). */
.st-key-nav_links p {{ display: flex; gap: 1.75rem; margin: 0; }}
.st-key-nav_links a {{
    color: {p['text_muted']} !important; text-decoration: none; font-size: 0.9rem; font-weight: 500; transition: color 0.15s;
}}
/* "hover: hover" = only devices with a mouse. On an iPhone a tapped element would keep its hover colour. */
@media (hover: hover) {{
    .st-key-nav_links a:hover {{ color: {p['text']} !important; }}
}}
/* Sun / moon button: switches between the light and the dark theme (it stays visible on phones).
   It is the only HTML link of the page: Streamlit has no element that reloads the page in the same tab. */
.pk-theme-switch {{
    display: inline-flex; align-items: center; justify-content: center; width: 2.25rem; height: 2.25rem;
    border: 1px solid {p['border']}; border-radius: 50%; color: {p['text_muted']};
    transition: color 0.15s, border-color 0.15s;
}}
@media (hover: hover) {{
    .pk-theme-switch:hover {{ color: {p['text']}; border-color: {p['border_hover']}; }}
}}
.pk-theme-switch svg {{ width: 1.05rem; height: 1.05rem; }}

/* ---------- City hero (key "hero_city_" + city name, see header.render_hero) ---------- */
/* Photo of the city (::before), a dark shade on top (::after, so white text is readable on any photo)
   and the text. Without a photo (or while it loads) the dark blue gradient is shown. The hero is dark
   in the light theme too, so its text is always white. */
[class*="st-key-hero_city_"] {{
    position: relative; overflow: hidden; isolation: isolate; justify-content: flex-end; gap: 0;
    min-height: 470px; margin-top: 1rem; border-radius: 28px; border: 1px solid {p['border']};
    background: radial-gradient(120% 140% at 15% 100%, #1A2A4A 0%, #0D1526 55%, #080D18 100%);
}}
[class*="st-key-hero_city_"]::before {{
    content: ""; position: absolute; inset: 0; z-index: -2; background-size: cover; background-position: center;
    animation-duration: 1.2s; animation-timing-function: {EASE}; animation-fill-mode: both;
}}
[class*="st-key-hero_city_"]::after {{
    content: ""; position: absolute; inset: 0; z-index: -1;
    background: linear-gradient(180deg, rgba(8, 13, 24, 0.30) 0%, rgba(8, 13, 24, 0.25) 35%, rgba(8, 13, 24, 0.88) 100%),
                linear-gradient(90deg, rgba(8, 13, 24, 0.65) 0%, rgba(8, 13, 24, 0) 65%);
}}
{hero_photos()}
/* The text. The bottom padding leaves room for the search bar, which overlaps the hero. */
.st-key-hero_text {{
    max-width: 46rem; padding: 3rem 3.25rem 7.25rem; gap: 0; color: #F5F7FF;
    animation-duration: 0.9s; animation-delay: 0.1s; animation-timing-function: {EASE}; animation-fill-mode: both;
}}
.st-key-hero_text p, .st-key-hero_text h1, .st-key-hero_text h3 {{ color: #FFFFFF; }}
/* Badge "Live parking data" / "Coming soon": a see-through pill. */
[class*="st-key-hero_badge"] {{
    flex-direction: row; align-items: center; gap: 0.5rem; width: fit-content !important; padding: 0.35rem 0.8rem;
    border-radius: 999px; background: rgba(8, 13, 24, 0.45); border: 1px solid rgba(255, 255, 255, 0.16);
    backdrop-filter: blur(10px); -webkit-backdrop-filter: blur(10px);
}}
[class*="st-key-hero_badge"] p {{
    margin: 0; font-size: 0.72rem; font-weight: 600; letter-spacing: 0.1em; text-transform: uppercase;
    color: rgba(245, 247, 255, 0.92) !important;
}}
/* City name (st.title, the h1 of the page). */
.st-key-hero_text h1 {{
    margin: 1rem 0 0.6rem; padding: 0; font-size: 4.75rem; font-weight: 700; line-height: 1; letter-spacing: -0.045em;
    text-shadow: 0 2px 30px rgba(0, 0, 0, 0.25);
}}
/* Slogan: how it works (st.caption, muted), the promise (st.subheader, strong) and three benefits (st.badge). */
.st-key-hero_text {CAPTION} p {{
    margin: 0; font-size: 1.1rem; font-weight: 500; line-height: 1.4; color: rgba(245, 247, 255, 0.7) !important;
}}
.st-key-hero_text h3 {{ margin: 0.2rem 0 0; padding: 0; font-size: 1.4rem; font-weight: 700; letter-spacing: -0.015em; }}
.st-key-hero_benefits {{ margin-top: 0.85rem; gap: 0.5rem; }}
.st-key-hero_benefits p {{ margin: 0; }}
.st-key-hero_benefits .stMarkdownBadge {{
    display: inline-flex !important; align-items: center; gap: 0.3rem; padding: 0.3rem 0.75rem !important; border-radius: 999px !important;
    font-size: 0.8rem !important; font-weight: 600; color: #FFFFFF !important; background: rgba(255, 255, 255, 0.10) !important;
    border: 1px solid rgba(255, 255, 255, 0.18); backdrop-filter: blur(10px); -webkit-backdrop-filter: blur(10px);
}}
.st-key-hero_benefits .stMarkdownBadge {ICON} {{
    color: #22C58B; font-size: 1rem; vertical-align: middle !important;
}}
/* What the city offers (live data, ML forecast or "coming soon"). */
.st-key-hero_sub p {{
    margin: 0.9rem 0 0; max-width: 34rem; font-size: 1rem; line-height: 1.55; color: rgba(245, 247, 255, 0.78) !important;
}}
/* Credit of the photo (author and licence), small in the top right corner. */
.st-key-hero_credit {{ position: absolute; top: 0.9rem; right: 1.1rem; width: auto !important; z-index: 1; }}
.st-key-hero_credit p {{ margin: 0; font-size: 0.68rem; }}
.st-key-hero_credit a {{
    text-decoration: none; color: rgba(255, 255, 255, 0.62) !important; text-shadow: 0 1px 6px rgba(0, 0, 0, 0.5);
}}
/* What the photo shows: only for screen readers (a background picture has no alternative text). */
.st-key-hero_photo_text {{
    position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap;
}}

/* ---------- Search bar (floats over the bottom of the hero) ---------- */
.st-key-search_card {{
    position: relative; z-index: 5; max-width: 1120px; width: calc(100% - 4rem) !important; margin: -5.5rem auto 0;
    padding: 1.15rem 1.35rem 0.55rem; gap: 0.3rem;
    background: {p['surface']}; border: 1px solid {p['border']}; border-radius: 22px;
    box-shadow: 0 30px 60px -24px {p['shadow']};
}}
.st-key-search_card [data-testid="stWidgetLabel"] p {{ font-size: 0.78rem; font-weight: 600; color: {p['text_muted']}; }}
.st-key-search_options {CAPTION} {{ margin-left: 0.5rem; }}
/* Address problems and other notes right below the search bar, just as wide. */
.st-key-page_notes {{ max-width: 1120px; width: 100%; margin: 0 auto; }}

/* ---------- Section titles (key "section_" + name: a small blue word, the title, something on the right) ---------- */
[class*="st-key-section_"] {CAPTION} p {{
    margin: 0 0 0.3rem; font-size: 0.72rem; font-weight: 700; letter-spacing: 0.14em; text-transform: uppercase;
    color: {p['accent_text']} !important;
}}
[class*="st-key-section_"] h2 {{
    margin: 0; padding: 0; font-size: 1.55rem; font-weight: 700; letter-spacing: -0.03em; line-height: 1.2; color: {p['text']};
}}
/* "Live · updated 14:32": a pill with the green dot; orange if only example values are shown. */
[class*="st-key-live_badge"] {{
    flex-direction: row; align-items: center; gap: 0.5rem; width: fit-content !important; padding: 0.35rem 0.8rem;
    border-radius: 999px; background: {p['surface']}; border: 1px solid {p['border']};
}}
[class*="st-key-live_badge"] p {{ margin: 0; font-size: 0.78rem; font-weight: 500; color: {p['text_muted']}; }}
.st-key-live_badge_off p {{ color: {p['limited']}; }}
.st-key-overview {{ margin-top: 2.5rem; }}
.st-key-results {{ margin-top: 3rem; gap: 1.25rem; }}
.st-key-details {{ margin-top: 3.5rem; gap: 1rem; }}

/* ---------- Overview: four key figures (keys stat_free, stat_garages, stat_price, stat_occupancy) ---------- */
.st-key-stats {{ display: grid !important; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 1rem; margin-top: 1rem; }}
.st-key-stats > [data-testid="stLayoutWrapper"] {{ align-self: stretch; height: auto; }}
[class*="st-key-stat_"] {{
    flex: 1 1 auto; height: 100%; gap: 0; padding: 1.25rem 1.35rem 1.2rem; background: {p['surface']}; border: 1px solid {p['border']};
    border-radius: 20px; animation: pk-fade-up 0.6s {EASE} both;
}}
.st-key-stat_garages {{ animation-delay: 0.06s; }}
.st-key-stat_price {{ animation-delay: 0.12s; }}
.st-key-stat_occupancy {{ animation-delay: 0.18s; }}
/* First line: the icon in a small tinted square and the label. */
[class*="st-key-stat_"] > :first-child {CAPTION} p {{
    display: flex; align-items: center; gap: 0.6rem; margin: 0; font-size: 0.82rem; font-weight: 500; color: {p['text_muted']};
}}
[class*="st-key-stat_"] > :first-child {ICON} {{
    display: inline-flex !important; align-items: center; justify-content: center; width: 1.9rem; height: 1.9rem;
    border-radius: 10px; font-size: 1.05rem; color: {p['accent_text']}; background: {p['accent']}1a;
}}
/* The big value (st.markdown); the unit after it (":small[...]") is smaller and grey. */
[class*="st-key-stat_"] {TEXT} p {{
    margin: 0.9rem 0 0; font-size: 2.25rem; font-weight: 700; line-height: 1.1; letter-spacing: -0.035em;
    color: {p['text']}; font-variant-numeric: tabular-nums; white-space: nowrap;
}}
[class*="st-key-stat_"] {TEXT} p span {{
    margin-left: -0.25rem; font-size: 1rem !important; font-weight: 600; letter-spacing: 0; color: {p['text_muted']};
}}
[class*="st-key-stat_"] [data-testid="stProgress"] {{ margin-top: 0.75rem; }}
/* The small note at the bottom (the last element of the card). */
[class*="st-key-stat_"] > :last-child {CAPTION} p {{
    margin: 0.35rem 0 0; font-size: 0.8rem; line-height: 1.4; color: {p['text_muted']};
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}}
/* The most important figure, the free spaces, is green. */
.st-key-stat_free {TEXT} p {{ color: {p['available']}; }}
.st-key-stat_free > :first-child {ICON} {{ color: {p['available']}; background: {p['available']}1a; }}

/* ---------- Car park cards (key garage_card_1, garage_card_2_selected, ...) ---------- */
.st-key-list_head h3 {{ margin: 0; padding: 0; font-size: 1.05rem; font-weight: 650; letter-spacing: -0.015em; color: {p['text']}; }}
[class*="st-key-garage_card_"] {{
    padding: 1.1rem 1.2rem 0.7rem; gap: 0.35rem; background: {p['surface']}; border-radius: 18px;
    transition: border-color 0.2s, box-shadow 0.2s, transform 0.2s; animation: pk-fade-up 0.5s {EASE} both;
}}
@media (hover: hover) {{
    [class*="st-key-garage_card_"]:hover {{ border-color: {p['border_hover']}; transform: translateY(-2px); }}
}}
/* The selected car park (shown on the map and in the forecast) gets a blue outline and glow. */
[class*="st-key-garage_card_"][class*="_selected"] {{
    border-color: {p['accent']}; box-shadow: 0 0 0 1px {p['accent']}, 0 18px 40px -20px {p['accent']};
}}
/* Head of a card: rank, name with subtitle, price on the right. */
[class*="st-key-card_head_"] {{ gap: 0.8rem; flex-wrap: nowrap; }}
[class*="st-key-card_rank_"] {{
    flex: none; width: 1.75rem !important; height: 1.75rem; border-radius: 9px; align-items: center; justify-content: center;
    background: {p['border']};
}}
[class*="st-key-card_rank_"] p {{
    margin: 0; font-size: 0.8rem; font-weight: 700; line-height: 1; text-align: center; color: {p['text_muted']};
}}
/* Rank 1 is the recommendation: a blue number and a blue subtitle. */
.st-key-card_rank_1 {{ background: {p['accent']}; box-shadow: 0 6px 16px -6px {p['accent']}; }}
.st-key-card_rank_1 p {{ color: #ffffff; }}
[class*="st-key-card_title_"] {{ flex: 1; min-width: 0; gap: 0; }}
[class*="st-key-card_title_"] {TEXT} p {{
    margin: 0; font-weight: 650; font-size: 1.02rem; line-height: 1.3; letter-spacing: -0.01em; color: {p['text']};
}}
[class*="st-key-card_title_"] {CAPTION} p {{ margin: 0.1rem 0 0; font-size: 0.8rem; color: {p['text_muted']}; }}
.st-key-card_title_1 {CAPTION} p {{ color: {p['accent_text']}; font-weight: 600; }}
[class*="st-key-card_price_"] {{ flex: none; gap: 0; }}
[class*="st-key-card_price_"] p {{ margin: 0; text-align: right; }}
[class*="st-key-card_price_"] {TEXT} p {{ font-size: 1rem; line-height: 1.3; font-weight: 700; color: {p['text']}; }}
[class*="st-key-card_price_"] {CAPTION} p {{ font-size: 0.75rem; color: {p['text_muted']}; }}
/* Free spaces: the big number, "/ 600 free on arrival", the status as a pill, and a bar. */
[class*="st-key-card_free_"] {{ margin-top: 0.55rem; gap: 0.55rem; }}
[class*="st-key-card_free_"] p {{ margin: 0; }}
[class*="st-key-card_free_"] {TEXT} p {{ font-size: 0.82rem; color: {p['text_muted']}; }}
[class*="st-key-card_free_"] {TEXT} p strong {{
    margin-right: 0.15rem; font-size: 1.65rem; font-weight: 700; letter-spacing: -0.03em; font-variant-numeric: tabular-nums;
}}
[class*="st-key-card_free_"] .stMarkdownBadge, .st-key-forecast_head .stMarkdownBadge {{
    display: inline-flex !important; align-items: center; gap: 0.3rem; padding: 0.22rem 0.65rem !important;
    border-radius: 999px !important;
    font-size: 0.74rem !important; font-weight: 600; white-space: nowrap;
}}
[class*="st-key-card_facts_"] {{ gap: 0.25rem 1.1rem; }}
[class*="st-key-card_facts_"] {CAPTION} p {{ margin: 0; font-size: 0.82rem; color: {p['text_muted']}; }}
[class*="st-key-chevron_"] button p {{ font-size: 0.85rem; font-weight: 600; }}
/* The answer "car or public transport?" below the cards. */
.st-key-verdict {{ padding: 0.85rem 1.1rem; border: 1px solid {p['accent']}55; border-radius: 16px; background: {p['accent']}12; }}
.st-key-verdict p {{ margin: 0; font-size: 0.9rem; color: {p['text']}; }}

/* ---------- Map ---------- */
.st-key-{MAP_KEY} {{ border: 1px solid {p['border']}; border-radius: 22px; overflow: hidden; }}
.st-key-map_legend {{ gap: 0.35rem 1.1rem; }}
[data-testid="stLayoutWrapper"]:has(> .st-key-map_legend) {{ flex: 1 1 100%; }}
.st-key-map_legend {CAPTION} p {{ margin: 0; font-size: 0.78rem; color: {p['text_muted']}; }}
.st-key-map_pick {CAPTION} p {{ margin: 0; font-size: 0.85rem; color: {p['text_muted']}; }}
/* The coloured dots ("●") a little bigger than the text, like the dots on the map. */
.st-key-map_legend [class*="stMarkdownColoredText"] {{ font-size: 1.3rem; line-height: 0; vertical-align: -0.12rem; }}
.st-key-map_legend {ICON} {{ font-size: 0.85rem; vertical-align: -0.12rem !important; margin-right: 0.15rem; }}

/* ---------- Details: tabs as a row of pills, each tab on its own card ---------- */
[data-testid="stTabs"] [role="tablist"] {{
    gap: 0.3rem; width: fit-content; max-width: 100%; overflow-x: auto; padding: 0.3rem;
    background: {p['surface']}; border: 1px solid {p['border']}; border-radius: 14px;
}}
[data-testid="stTab"] {{ height: auto; padding: 0.5rem 1rem; border-radius: 10px; }}
[data-testid="stTab"] p {{ font-size: 0.88rem; font-weight: 600; }}
[data-testid="stTab"][aria-selected="true"] {{ background: {p['accent']}26; }}
/* No underline below the chosen tab: its blue background shows the choice. */
[data-testid="stTab"] .react-aria-SelectionIndicator {{ display: none; }}
[data-testid="stTabs"] [role="tabpanel"] {{
    margin-top: 0.75rem; padding: 1.5rem; background: {p['surface']}; border: 1px solid {p['border']}; border-radius: 22px;
}}

/* ---------- Details: forecast ---------- */
.st-key-forecast_head p {{ margin: 0; }}
.st-key-forecast_head {CAPTION} p {{ font-size: 0.85rem; color: {p['text_muted']}; }}
/* A big number with a small grey label below (key "number_" + name, garage_cards.render_number). */
[class*="st-key-number_"] {{ gap: 0; }}
[class*="st-key-number_"] p {{ margin: 0; }}
[class*="st-key-number_"] {TEXT} p {{
    font-weight: 700; font-size: 1.45rem; line-height: 1.3; letter-spacing: -0.02em; white-space: nowrap;
    color: {p['text']}; font-variant-numeric: tabular-nums;
}}
[class*="st-key-number_"] {CAPTION} p {{ font-size: 0.85rem; line-height: 1.4; color: {p['text_muted']}; }}
.st-key-forecast_numbers [data-testid="stHorizontalBlock"] {{ flex-wrap: nowrap; }}
.st-key-forecast_numbers [data-testid="stColumn"] {{ min-width: 0; }}
/* The details of the garage: rows with a thin line between them. */
.st-key-fact_list {{ gap: 0; border-top: 1px solid {p['border']}; }}
[class*="st-key-fact_row_"] {{ padding: 0.6rem 0; border-bottom: 1px solid {p['border']}; }}
[class*="st-key-fact_row_"] p {{ margin: 0; font-size: 0.875rem; }}
[class*="st-key-fact_row_"] {CAPTION} p {{ color: {p['text_muted']}; }}
.st-key-forecast_legend {{ gap: 0.25rem 1.5rem; }}
.st-key-forecast_legend {CAPTION} p {{ margin: 0; font-size: 0.8rem; color: {p['text_muted']}; }}
.st-key-forecast_legend {CAPTION} strong {{ color: {p['accent']}; }}

/* ---------- Details: car or public transport (the recommended card has a key ending in "_best") ---------- */
[class*="st-key-mode_card_"] {{ padding: 1.3rem 1.45rem; background: {p['background']}; border-radius: 18px; }}
[class*="st-key-mode_card_"][class*="_best"] {{ border-color: {p['accent']}; box-shadow: 0 0 0 1px {p['accent']}; }}
[class*="st-key-mode_card_"] hr {{ margin: 0.35rem 0; }}
/* "Recommended": white text on a blue pill. */
[class*="st-key-mode_card_"] .stMarkdownBadge {{
    font-size: 0.72rem !important; font-weight: 600; color: #ffffff !important; background: {p['accent']} !important;
    padding: 0.18rem 0.7rem !important; border-radius: 999px !important; white-space: nowrap;
}}
.st-key-mode_route {CAPTION} p {{ margin: 0 0 0.75rem; font-size: 0.85rem; color: {p['text_muted']}; }}
[class*="st-key-mode_card_"] {CAPTION} p {{ margin: 0; font-size: 0.85rem; line-height: 1.4; color: {p['text_muted']}; }}
/* Lines of text right in a card (not the big numbers, which are inside columns). */
[class*="st-key-mode_card_"] > {ELEMENT} {MARKDOWN} {TEXT} p, .st-key-mode_savings > {ELEMENT} {MARKDOWN} {TEXT} p {{
    margin: 0; font-size: 1rem; line-height: 1.35;
}}
[class*="st-key-mode_card_"] > {ELEMENT} {MARKDOWN} {TEXT} strong, .st-key-mode_savings > {ELEMENT} {MARKDOWN} {TEXT} strong {{
    font-weight: 600; color: {p['text']};
}}
/* Rows of key numbers stay side by side on phones (Streamlit stacks columns below 640 px). */
[class*="st-key-mode_card_"] [data-testid="stHorizontalBlock"],
.st-key-mode_savings [data-testid="stHorizontalBlock"] {{ flex-wrap: nowrap; }}
[class*="st-key-mode_card_"] [data-testid="stColumn"],
.st-key-mode_savings [data-testid="stColumn"] {{ min-width: 0; }}

/* ---------- City without live data: "coming soon" card over the bottom of the hero ---------- */
.st-key-coming_soon {{
    position: relative; z-index: 5; max-width: 760px; width: calc(100% - 4rem) !important; margin: -5.5rem auto 0;
    padding: 1.75rem 2rem 1.6rem; gap: 0.75rem;
    background: {p['surface']}; border: 1px solid {p['border']}; border-radius: 22px; box-shadow: 0 30px 60px -24px {p['shadow']};
}}
.st-key-coming_soon {CAPTION} p {{
    margin: 0; font-size: 0.72rem; font-weight: 700; letter-spacing: 0.14em; text-transform: uppercase;
    color: {p['accent_text']} !important;
}}
.st-key-coming_soon h2 {{
    margin: 0; padding: 0; font-size: 1.5rem; font-weight: 700; letter-spacing: -0.025em; line-height: 1.25; color: {p['text']};
}}
.st-key-coming_soon {MARKDOWN} {TEXT} p {{ margin: 0; font-size: 0.95rem; line-height: 1.6; color: {p['text_muted']}; }}

/* ---------- Footer ---------- */
.st-key-footer {{ margin-top: 4rem; padding-top: 1.75rem; border-top: 1px solid {p['border']}; gap: 0.6rem; }}
/* The heading "About Parkitunity" is the target of the "About" link; the logo already says it, so it is hidden. */
.st-key-footer h2 {{
    position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap;
}}
.st-key-footer_logo img {{ display: block; height: 28px; width: auto; }}
.st-key-footer_text p {{ margin: 0; color: {p['text_muted']}; font-size: 0.85rem; max-width: 46rem; line-height: 1.6; }}

/* ---------- Smaller screens ---------- */
/* Tablets and small laptops: less padding, the four figures in two rows. */
@media (max-width: 1024px) {{
    [data-testid="stMainBlockContainer"] {{ padding: 0 1.5rem 2.5rem; }}
    .st-key-hero_text h1 {{ font-size: 3.75rem; }}
}}
@media (max-width: 900px) {{
    .st-key-stats {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
}}
/* Phones: Streamlit stacks the columns; less empty space, a smaller hero and a shorter map.
   AI citation: phone layout written with Claude Opus 5.5 on 2026-12-01, adapted 2026-12-03. */
@media (max-width: 640px) {{
    [data-testid="stMainBlockContainer"] {{ padding: 0 0.9rem 2rem; }}
    /* Navigation bar: logo, light / dark switch and DE | EN on the first line, the city on the second.
       The links are hidden together with their box, otherwise the empty box still takes a gap. */
    [data-testid="stLayoutWrapper"]:has(> .st-key-nav_links) {{ display: none; }}
    .st-key-nav {{ flex-wrap: wrap !important; row-gap: 0.6rem; }}
    .st-key-nav > :has(.st-key-city) {{ order: 3; flex: 1 1 100%; }}
    .st-key-nav_city, .st-key-city {{ width: 100% !important; }}
    .st-key-nav_actions {{ gap: 0.6rem; }}
    .st-key-logo img {{ height: 28px; }}
    [class*="st-key-hero_city_"] {{ min-height: 390px; border-radius: 22px; margin-top: 0.75rem; }}
    .st-key-hero_text {{ padding: 1.5rem 1.35rem 6rem; }}
    .st-key-hero_text h1 {{ font-size: 2.9rem; }}
    .st-key-hero_text {CAPTION} p {{ font-size: 0.95rem; }}
    .st-key-hero_text h3 {{ font-size: 1.1rem; }}
    .st-key-hero_benefits .stMarkdownBadge {{ font-size: 0.74rem !important; padding: 0.25rem 0.6rem; }}
    .st-key-hero_sub p {{ font-size: 0.9rem; }}
    .st-key-search_card, .st-key-coming_soon {{ width: calc(100% - 1.5rem) !important; margin-top: -4.5rem; }}
    .st-key-search_card {{ padding: 1rem 1rem 0.5rem; border-radius: 18px; }}
    .st-key-coming_soon {{ padding: 1.35rem 1.25rem; }}
    /* Search bar: "From", "To" and the button get a whole line each; the date (3rd column) and the
       departure time (4th column) share one line, so the button is reached with less scrolling. */
    .st-key-search_card [data-testid="stForm"] [data-testid="stColumn"]:nth-child(3),
    .st-key-search_card [data-testid="stForm"] [data-testid="stColumn"]:nth-child(4) {{
        min-width: 0 !important; flex: 1 1 40% !important;
    }}
    .st-key-overview {{ margin-top: 2rem; }}
    [class*="st-key-section_"] h2 {{ font-size: 1.3rem; }}
    .st-key-stats {{ gap: 0.7rem; }}
    [class*="st-key-stat_"] {{ padding: 1rem; border-radius: 16px; }}
    [class*="st-key-stat_"] {TEXT} p {{ font-size: 1.65rem; }}
    [class*="st-key-garage_card_"], [class*="st-key-mode_card_"] {{ padding: 0.95rem 1rem; }}
    [data-testid="stTabs"] [role="tabpanel"] {{ padding: 1rem; border-radius: 18px; }}
    /* The four priority options must fit next to each other on a narrow screen. */
    .st-key-priority button {{ padding-left: 0.4rem; padding-right: 0.4rem; }}
    .st-key-priority button p {{ font-size: 0.78rem; }}
    [class*="st-key-number_"] {TEXT} p {{ font-size: 1.2rem; }}
    /* The map fills its outer box (Streamlit gives that box the class "st-key-" + widget key and the fixed
       height of st.pydeck_chart), so making the box shorter makes the map shorter. */
    .st-key-{MAP_KEY} {{ height: {MAP_HEIGHT_PHONE_PX}px !important; }}
}}
/* ---------- Touch screens (iPhone, iPad, Android) ----------
   "pointer: coarse" = the device is used with a finger instead of a mouse.
   AI citation: touch rules written with Claude Opus 5.5 on 2026-12-03. */
@media (pointer: coarse) {{
    /* Safari on the iPhone zooms into the page when you tap a text field whose letters are smaller
       than 16 px (our base size is 15 px). With 16 px the page stays as it is. */
    input, textarea {{ font-size: 16px !important; }}
    /* Everything you tap is at least 44 px high: the size Apple recommends for a finger.
       Streamlit's buttons all have a data-testid that starts with "stBaseButton-". */
    [data-testid="stMainBlockContainer"] button[data-testid^="stBaseButton-"],
    [data-testid="stPopoverButton"], [data-testid="stTab"] {{ min-height: 44px; }}
    .pk-theme-switch {{ width: 44px; height: 44px; }}
}}
</style>
"""


def inject_styles() -> None:
    """Add the CSS to the page (once per run, at the top of app.py), in the colours of the current theme."""
    st.html(build_css(theme.colors()))
