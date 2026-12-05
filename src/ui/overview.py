"""Overview below the hero: the most important figures of the city right now.

AI use: written with Claude Opus 5.5 on 2026-12-03; HTML replaced by
Streamlit elements with Claude Code (Anthropic) on 2026-12-03.

Four cards (free spaces, car parks, cheapest option, occupancy) built from the
live data (``backend.summarize_garages``). Cities without live data get a
"coming soon" panel instead (``render_coming_soon``). The look of the cards
comes from the CSS in styles.py (keys "stats" and "stat_<name>").
"""

import streamlit as st

from src.ui import backend, cities
from src.ui.language import tr
from src.ui.text import plain

# Icons of the cards (Material Symbols, the icon font of Streamlit).
ICON_FREE = ":material/check_circle:"
ICON_GARAGES = ":material/stacks:"
ICON_PRICE = ":material/sell:"
ICON_OCCUPANCY = ":material/donut_large:"


def thousands(number: int) -> str:
    """Swiss way of writing big numbers: 5210 -> "5’210" (with a typographic apostrophe).

    Args:
        number: A whole number.

    Returns:
        The number as text.
    """
    return f"{number:,}".replace(",", "’")


def render_section_head(name: str, eyebrow: str, title: str, anchor_id: str | None = None,
                        live: dict | None = None) -> None:
    """Title of a page section: a small blue word above the title, and on the right the live note.

    Args:
        name: Short name for the container key "section_<name>" (the CSS styles it).
        eyebrow: The small word above the title, e.g. "Overview".
        title: The title.
        anchor_id: Id of the title, the target of a navigation link (e.g. "results"); None = no id.
        live: The summary of the overview; if given, the live note is shown on the right.
    """
    anchor = False
    if anchor_id:
        anchor = anchor_id
    with st.container(key=f"section_{name}", horizontal=True, horizontal_alignment="distribute",
                      vertical_alignment="bottom"):
        with st.container(width="content", gap=None):
            st.caption(plain(eyebrow))
            st.header(plain(title), anchor=anchor)
        if live is not None:
            render_live_badge(live)


def live_text(summary: dict) -> str:
    """Text of the live note: "Live · updated 14:32", or a note about example values.

    Args:
        summary: Output of ``backend.summarize_garages``.

    Returns:
        The text in the chosen language.
    """
    if summary["example_data"]:
        return tr("Beispielwerte – Live-Daten nicht erreichbar", "Example values – live data unavailable")
    if summary["updated_at"] is None:
        return "Live"
    time = f"{summary['updated_at']:%H:%M}"
    return tr(f"Live · aktualisiert {time}", f"Live · updated {time}")


def render_live_badge(summary: dict) -> None:
    """The live note as a pill (with a pulsing green dot, or orange for example values).

    Args:
        summary: Output of ``backend.summarize_garages``.
    """
    key = "live_badge"
    if summary["example_data"]:
        key = "live_badge_off"
    with st.container(key=key, width="content"):
        st.markdown(plain(live_text(summary)))


def stat_card(name: str, icon: str, label: str, value: str, note: str, unit: str = "",
              meter: int | None = None) -> None:
    """One overview card: icon and label, a big value (with a small unit), an optional bar and a note.

    Args:
        name: Short name for the key "stat_<name>" (e.g. "free": the CSS colours that value green).
        icon: A Material icon, e.g. ":material/sell:".
        label: Small text next to the icon.
        value: The big value as text.
        note: Small text below.
        unit: Small text after the value, e.g. "%" ("" = none).
        meter: Length of the bar in percent (0 to 100); None = no bar.
    """
    value_text = plain(value)
    if unit:
        value_text += f" :small[{plain(unit)}]"
    with st.container(key=f"stat_{name}"):
        st.caption(f"{icon} {plain(label)}")
        st.markdown(value_text)
        if meter is not None:
            st.progress(meter / 100)
        st.caption(plain(note))


def render_stats(summary: dict) -> None:
    """The four cards side by side (2 x 2 on narrower screens, see styles.py).

    Args:
        summary: Output of ``backend.summarize_garages``.
    """
    with st.container(key="stats", horizontal=True):
        stat_card("free", ICON_FREE, tr("Freie Plätze", "Free spaces"), thousands(summary["free"]),
                  tr(f"von {thousands(summary['capacity'])} Plätzen insgesamt",
                     f"of {thousands(summary['capacity'])} spaces in total"))
        stat_card("garages", ICON_GARAGES, tr("Parkhäuser", "Car parks"), str(summary["count"]),
                  tr("mit Live-Belegung", "with live occupancy"))
        cheapest = summary["cheapest"]
        if cheapest is None:
            stat_card("price", ICON_PRICE, tr("Am günstigsten", "Cheapest"), "–", tr("kein Preis bekannt", "no price known"))
        else:
            stat_card("price", ICON_PRICE, tr("Am günstigsten", "Cheapest"), f"CHF {cheapest['price']:.2f}",
                      cheapest["name"], unit="/h")
        occupied = summary["occupied_percent"]
        if occupied is None:
            stat_card("occupancy", ICON_OCCUPANCY, tr("Auslastung", "Occupancy"), "–", tr("keine Daten", "no data"))
        else:
            stat_card("occupancy", ICON_OCCUPANCY, tr("Auslastung", "Occupancy"), str(occupied),
                      tr("aller Plätze sind belegt", "of all spaces are taken"), unit="%", meter=occupied)


def overview_title(city: str) -> str:
    """Title of the overview, e.g. "Zurich right now".

    Args:
        city: City key.

    Returns:
        The title in the chosen language.
    """
    return tr(f"{cities.city_name(city)} im Moment", f"{cities.city_name(city)} right now")


def render_overview(city: str) -> None:
    """Show the overview of the city (live data, cached for a minute).

    Args:
        city: City key.
    """
    summary = backend.summarize_garages(backend.live_garages(city))
    with st.container(key="overview"):
        render_section_head("overview", tr("Überblick", "Overview"), overview_title(city), live=summary)
        render_stats(summary)


def render_coming_soon(city: str) -> None:
    """Panel for a city without live data, with a button back to Zurich.

    Args:
        city: City key (e.g. "bern").
    """
    name = cities.city_name(city)
    zurich = cities.city_name(cities.DEFAULT_CITY)
    live = cities.live_city_names()
    with st.container(key="coming_soon"):
        st.caption(plain(tr("Demnächst", "Coming soon")))
        st.header(plain(tr(f"Parkitunity kommt nach {name}", f"Parkitunity is coming to {name}")), anchor=False)
        st.markdown(plain(tr(f"Für {name} haben wir noch keine Live-Belegung der Parkhäuser: Der Betreiber gibt "
                             f"seine Daten nur auf Anfrage heraus. Live-Daten, Empfehlungen und der Vergleich mit dem ÖV "
                             f"gibt es schon für {live}.",
                             f"We do not have live occupancy for the car parks of {name} yet: the operator shares its "
                             f"data only on request. Live data, recommendations and the comparison with public "
                             f"transport are already available for {live}.")))
        st.button(tr(f"{zurich} anzeigen", f"Show {zurich}"), key="show_default_city", type="primary",
                  icon=":material/arrow_forward:", icon_position="right",
                  on_click=cities.choose_city, args=(cities.DEFAULT_CITY,))
