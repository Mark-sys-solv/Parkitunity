"""Map of the chosen city with all garages, the start point and the destination (``st.pydeck_chart``).

AI use: HTML replaced by Streamlit elements with Claude Code (Anthropic) on 2026-12-03;
``make_pick_grid`` written with Claude Opus 5.5 on 2026-12-02 (marked below).
The initial version was created with the help of Claude Code
(Anthropic) to develop the interactive map and visualise car park
locations, parking availability, start point and destination.

The map draws coloured dots (one per row of a DataFrame):
- pointing at a dot shows its name (tooltip); clicking a garage selects it,
- start and destination are drawn as several dots on the same spot, biggest
  first. The smaller dots lie on top, so it looks like a ring or a target.
- start and destination can also be set by clicking the map (see ``make_pick_grid``).

pydeck is installed together with Streamlit; requirements.txt lists it anyway,
because this file imports it directly.
"""

import math

import pandas as pd
import pydeck as pdk
import streamlit as st

from src.config import DEFAULT_CITY, MAP_PICK_STEP_M, ZURICH_CENTER
from src.data.cities import registry
from src.models import Location
from src.ui import backend, cities, theme
from src.ui.language import tr
from src.ui.text import plain

# Colours come from the light or dark palette in theme.py ("marker": start and destination,
# "background": the gap between the rings of a marker, "accent": the ring of the selected car park).

# Dot sizes are radii in screen pixels.
GARAGE_SIZE_PX = 7
RECOMMENDED_SIZE_PX = 11  # the recommended garage gets a bigger dot
SELECTED_RING_PX = 6  # the blue ring is this much bigger than the dot of the selected car park

# Used to choose a zoom level at which all dots fit on the map.
MAP_HEIGHT_PX = 500  # height of the map on laptops, about as tall as the list of cards next to it
MAP_HEIGHT_PHONE_PX = 320  # shorter on phones (CSS in styles.py): a finger on the map moves the map, not the page
MAP_WIDTH_PX = 360  # the real width depends on the screen; a phone is about this wide, so the dots fit there too
MARGIN_PX = 30  # free space around the outermost dots
EARTH_CIRCUMFERENCE_M = 40_075_016
METRES_PER_DEGREE = 111_320  # length of one degree of latitude
MIN_ZOOM, MAX_ZOOM = 8, 14  # 8 ≈ whole canton, 14 ≈ a few streets
MAP_KEY = "garage_map"  # widget key of the map (it remembers the clicked garage)
PICK_MODE_KEY = "map_pick_mode"  # widget key of the toggle "Auf der Karte setzen"
PICK_LAYER = "pick_grid"  # id of the invisible layer of clickable dots
# Toggle option (= key of the search field it fills) -> its icon.
PICK_ICONS = {"origin_query": ":material/trip_origin:", "destination_query": ":material/flag:"}


def is_over_budget(price_per_hour: float, max_price_chf: float) -> bool:
    """Check whether the hourly price is above the user's limit.

    Args:
        price_per_hour: Price in CHF (NaN if unknown).
        max_price_chf: The user's limit.

    Returns:
        True if the price is higher; an unknown price (NaN) is not over budget.
    """
    return price_per_hour > max_price_chf


def start_marker() -> list[tuple[str, int]]:
    """The start point as dots from the outside in: a ring.

    Returns:
        (colour, radius in pixels) per dot.
    """
    palette = theme.colors()
    return [(palette["marker"], 8), (palette["background"], 5)]


def destination_marker() -> list[tuple[str, int]]:
    """The destination as dots from the outside in: a target.

    Returns:
        (colour, radius in pixels) per dot.
    """
    palette = theme.colors()
    return [(palette["marker"], 11), (palette["background"], 8), (palette["marker"], 5)]


def marker_rows(location: Location, layers: list[tuple[str, int]], name: str) -> list[dict]:
    """Several dots on the same spot (biggest first), e.g. a dot with a ring.

    Args:
        location: Where to draw the marker.
        layers: (colour, radius) per dot, from ``start_marker`` or ``destination_marker``.
        name: Tooltip text.

    Returns:
        One map row per dot (columns ``MAP_COLUMNS``).
    """
    rows = []
    for color, size in layers:
        rows.append({"lat": location.lat, "lon": location.lon, "color": color, "size": size,
                     "name": name, "info": "", "garage_id": ""})
    return rows


MAP_COLUMNS = ["lat", "lon", "color", "size", "name", "info", "garage_id"]


def garage_info(free: int, price_per_hour: float) -> str:
    """Second line of a garage's tooltip, e.g. "230 free · CHF 4.00/h".

    Args:
        free: Free spaces at arrival.
        price_per_hour: Price in CHF (NaN if unknown: then no price is shown).

    Returns:
        The tooltip line in the chosen language.
    """
    text = tr(f"{int(free)} frei", f"{int(free)} free")
    if not pd.isna(price_per_hour):
        text = text + f" · CHF {price_per_hour:.2f}/h"
    return text


def hex_to_rgba(color: str) -> list[int]:
    """Convert a hex colour to the numbers pydeck wants.

    Args:
        color: "#rrggbb" or "#rrggbbaa".

    Returns:
        ``[red, green, blue, alpha]``, each 0 to 255 (alpha 255 if it was not given).
    """
    digits = color.lstrip("#")
    if len(digits) == 6:
        digits = digits + "ff"  # fully opaque
    # Two hex digits per colour channel; int(..., 16) reads a hexadecimal number, e.g. "ff" -> 255.
    red = int(digits[0:2], 16)
    green = int(digits[2:4], 16)
    blue = int(digits[4:6], 16)
    alpha = int(digits[6:8], 16)
    return [red, green, blue, alpha]


def map_data(garages: pd.DataFrame, destination: Location | None, recommended_id: str | None,
             max_price_chf: float, origin: Location | None = None,
             center: tuple[float, float] = ZURICH_CENTER) -> pd.DataFrame:
    """One row per dot: lat, lon, color, size (radius in pixels), name and info (tooltip), garage_id.

    Args:
        garages: Rows of ``build_candidates`` or ``rank_garages``.
        destination: Drawn as a target (None = no valid destination).
        recommended_id: This garage gets a bigger dot.
        max_price_chf: Garages above this hourly rate are grey.
        origin: Start point, drawn as a ring (None = unknown).
        center: (lat, lon) the map shows when there is nothing to draw (the centre of the city).

    Returns:
        DataFrame with the columns ``MAP_COLUMNS``; garages first, then start and destination.
    """
    rows = []
    for g in garages.to_dict("records"):
        if is_over_budget(g["price_per_hour"], max_price_chf):
            color = theme.colors()["over_budget"]
        else:
            color = backend.status_color(backend.availability(g["free_at_arrival"]))
        if g["garage_id"] == recommended_id:
            size = RECOMMENDED_SIZE_PX
        else:
            size = GARAGE_SIZE_PX
        rows.append({
            "lat": g["lat"],
            "lon": g["lon"],
            "color": color,
            "size": size,
            "name": backend.display_name(g["name"], g["garage_id"]),
            "info": garage_info(g["free_at_arrival"], g["price_per_hour"]),
            "garage_id": g["garage_id"],
        })
    # Start and destination come last, so they are drawn on top of the garages.
    if origin is not None:
        rows = rows + marker_rows(origin, start_marker(), tr("Startpunkt", "Start"))
    if destination is not None:
        rows = rows + marker_rows(destination, destination_marker(), tr("Ziel", "Destination"))
    if not rows:
        # Nothing to show: one invisible dot keeps the map centred on the city.
        rows.append({"lat": center[0], "lon": center[1], "color": "#00000000", "size": 1,
                     "name": "", "info": "", "garage_id": ""})
    return pd.DataFrame(rows, columns=MAP_COLUMNS)


def metres_per_pixel(zoom: float, lat: float) -> float:
    """How many metres one screen pixel covers at this zoom level.

    The map is drawn with deck.gl: there the whole world is 512 pixels wide at
    zoom 0, and twice as wide with every zoom level.

    Args:
        zoom: Zoom level.
        lat: Latitude (the map is stretched more towards the poles).

    Returns:
        Metres per pixel.
    """
    return EARTH_CIRCUMFERENCE_M * math.cos(math.radians(lat)) / (512 * 2**zoom)


def fit_zoom(data: pd.DataFrame) -> float:
    """Zoom level at which all dots fit on the map.

    The middle of all dots is the centre of the map; the zoom is chosen so
    that start, destination and all garages are visible on a laptop (and
    nearly so on a phone, where the map is shorter).

    Args:
        data: Output of ``map_data``.

    Returns:
        The zoom, between ``MIN_ZOOM`` and ``MAX_ZOOM``, rounded to one decimal.
    """
    lat = data["lat"].mean()
    height_m = (data["lat"].max() - data["lat"].min()) * METRES_PER_DEGREE
    width_m = (data["lon"].max() - data["lon"].min()) * METRES_PER_DEGREE * math.cos(math.radians(lat))
    # Metres per pixel we need so that everything fits (at least 1, for a single dot).
    # The phone width is used, so the dots fit on a narrow phone map as well.
    needed = max(height_m / (MAP_HEIGHT_PX - 2 * MARGIN_PX), width_m / (MAP_WIDTH_PX - 2 * MARGIN_PX), 1.0)
    zoom = math.log2(metres_per_pixel(0, lat) / needed)
    return round(min(max(zoom, MIN_ZOOM), MAX_ZOOM), 1)


def make_pick_grid(bounds: tuple, step_m: int) -> pd.DataFrame:
    """Grid of points (columns lat, lon) every ``step_m`` metres inside ``bounds``.

    AI citation: written with Claude Opus 5.5 on 2026-12-02.

    Streamlit's map only reports clicks on dots, not the coordinates of an
    empty spot. So while the user chooses a point, the map is covered with
    almost invisible clickable dots; a click returns the dot under the finger.

    Args:
        bounds: (lat_min, lat_max, lon_min, lon_max) of the area.
        step_m: Distance between two neighbouring dots in metres.

    Returns:
        DataFrame with ``lat`` and ``lon``, rounded to 5 decimals.
    """
    lat_min, lat_max, lon_min, lon_max = bounds
    lat_step = step_m / METRES_PER_DEGREE
    # A degree of longitude gets shorter towards the poles.
    lon_step = step_m / (METRES_PER_DEGREE * math.cos(math.radians((lat_min + lat_max) / 2)))
    lats = []
    lons = []
    row = 0
    while lat_min + row * lat_step < lat_max:
        lat = lat_min + row * lat_step
        column = 0
        while lon_min + column * lon_step < lon_max:
            lon = lon_min + column * lon_step
            # 5 decimals = about 1 m, enough and keeps the data sent to the browser small.
            lats.append(round(lat, 5))
            lons.append(round(lon, 5))
            column += 1
        row += 1
    return pd.DataFrame({"lat": lats, "lon": lons})


# City key -> its grid of clickable dots. Each grid is calculated once, the first time it is needed
# (Zurich: ~8,500 dots); the area of every city comes from the data layer (registry).
_PICK_GRIDS: dict[str, pd.DataFrame] = {}


def pick_grid(city: str) -> pd.DataFrame:
    """The grid of clickable dots that covers a city (see ``make_pick_grid``), calculated once per city.

    Args:
        city: City key.

    Returns:
        DataFrame with ``lat`` and ``lon``.
    """
    if city not in _PICK_GRIDS:
        _PICK_GRIDS[city] = make_pick_grid(registry.get_source(city).bounds, MAP_PICK_STEP_M)
    return _PICK_GRIDS[city]


def coordinates_text(lat: float, lon: float) -> str:
    """Coordinates in the format the search bar understands without an address search.

    Args:
        lat: Latitude.
        lon: Longitude.

    Returns:
        e.g. "47.37012, 8.53910".
    """
    return f"{lat:.5f}, {lon:.5f}"


def apply_map_pick(state=None) -> None:
    """Callback of the map: a click on the grid fills the start or destination field.

    Streamlit runs it right after the click, before the page is drawn again,
    so it may still change the search inputs. Afterwards the toggle goes
    back to "choose a garage".

    Args:
        state: Session state (``st.session_state``; a plain dict in the tests).
    """
    if state is None:
        state = st.session_state
    target = state.get(PICK_MODE_KEY)  # "origin_query", "destination_query" or None
    if target not in PICK_ICONS:
        return  # not in pick mode
    map_state = state.get(MAP_KEY)
    if not map_state:
        return
    # The map remembers the clicked dot: {"selection": {"objects": {layer id: [dot, ...]}}}
    picked = map_state["selection"]["objects"].get(PICK_LAYER, [])
    if not picked:
        return  # a garage was clicked, or the same dot twice (= deselected)
    state[target] = coordinates_text(picked[0]["lat"], picked[0]["lon"])
    state[PICK_MODE_KEY] = None


def pick_label(key: str) -> str:
    """Text of a toggle option, e.g. ":material/flag: Ziel".

    Args:
        key: "origin_query" or "destination_query".

    Returns:
        Icon and name in the chosen language.
    """
    if key == "origin_query":
        name = tr("Startpunkt", "Start")
    else:
        name = tr("Ziel", "Destination")
    return f"{PICK_ICONS[key]} {name}"


def render_pick_mode() -> str | None:
    """Toggle below the map: set the start point or the destination by clicking.

    Returns:
        The key of the field to fill (see ``PICK_ICONS``), or None (= normal map).
    """
    with st.container(horizontal=True, horizontal_alignment="right", vertical_alignment="center",
                      gap="small", width="content"):
        with st.container(key="map_pick", width="content"):
            st.caption(plain(tr("Auf der Karte setzen", "Set on the map")))
        target = st.segmented_control(
            tr("Auf der Karte setzen", "Set on the map"),
            options=list(PICK_ICONS),
            format_func=pick_label,  # Streamlit calls this function to get the text of each option
            key=PICK_MODE_KEY,
            label_visibility="collapsed",
        )
    return target


def render_pick_hint(target: str | None, city: str = DEFAULT_CITY) -> None:
    """While choosing a point: tell the user to tap the map.

    Args:
        target: Output of ``render_pick_mode`` (None = show nothing).
        city: City key (named in the hint).
    """
    name = cities.city_name(city)
    if target == "origin_query":
        st.caption(tr(f"Tippe auf die Karte, um den Startpunkt zu setzen (innerhalb der Stadt {name}).",
                      f"Tap the map to set the start (within the city of {name})."))
    elif target == "destination_query":
        st.caption(tr(f"Tippe auf die Karte, um das Ziel zu setzen (innerhalb der Stadt {name}).",
                      f"Tap the map to set the destination (within the city of {name})."))


def clicked_garage(state=None) -> str | None:
    """Id of the garage that is clicked on the map right now.

    The map remembers its last click in the session state, so this can be read
    before the map is drawn (e.g. to draw the blue ring around that garage).

    Args:
        state: Session state (``st.session_state``; a plain dict in the tests).

    Returns:
        The garage id, or None if no garage is clicked.
    """
    if state is None:
        state = st.session_state
    map_state = state.get(MAP_KEY)
    if not map_state:
        return None
    clicked = map_state["selection"]["objects"].get("garages", [])
    if clicked:
        return clicked[0]["garage_id"]
    return None


def render_map(garages: pd.DataFrame, destination: Location | None, recommended_id: str | None,
               max_price_chf: float, origin: Location | None = None, pick_target: str | None = None,
               selected_id: str | None = None, city: str = DEFAULT_CITY) -> str | None:
    """Show the map with all garages, the start point and the destination.

    Args:
        garages: Rows of ``build_candidates`` or ``rank_garages`` (with ``free_at_arrival``).
        destination: Drawn as a target (None = no valid destination).
        recommended_id: This garage gets a bigger dot.
        max_price_chf: Garages above this hourly rate are grey.
        origin: Start point, drawn as a ring (None = unknown).
        pick_target: Output of ``render_pick_mode``. If set, a click on the map
            sets this point (garages cannot be clicked meanwhile).
        selected_id: This garage gets a blue ring (the one shown in the cards and the forecast).
        city: Key of the chosen city: its area is used for clicks on the map.

    Returns:
        The id of the garage the user clicked on (None = no garage clicked).
    """
    data = map_data(garages, destination, recommended_id, max_price_chf, origin, registry.get_source(city).center)
    view = pdk.ViewState(
        latitude=(data["lat"].min() + data["lat"].max()) / 2,
        longitude=(data["lon"].min() + data["lon"].max()) / 2,
        zoom=fit_zoom(data),
    )
    data["rgba"] = data["color"].apply(hex_to_rgba)  # apply: run hex_to_rgba on every colour
    is_garage = data["garage_id"] != ""
    # While choosing a point on the map, the garages cannot be clicked (and show no tooltip).
    clickable = pick_target is None

    layers = []
    if pick_target is not None:
        # First = below all other dots. Alpha 1 of 255: invisible, but still clickable (alpha 0 might
        # not be). The circles are a bit larger than half the step, so they cover the area without holes.
        layers.append(pdk.Layer("ScatterplotLayer", id=PICK_LAYER, data=pick_grid(city), get_position=["lon", "lat"],
                                get_fill_color=[0, 0, 0, 1], get_radius=MAP_PICK_STEP_M * 0.75, pickable=True))
    # Blue ring below the selected garage: a blue dot, a gap in the page colour, and the garage dot on top.
    palette = theme.colors()
    selected = data[data["garage_id"] == selected_id].copy()
    if selected_id and not selected.empty:
        ring = pd.concat([selected, selected], ignore_index=True)
        ring["rgba"] = [hex_to_rgba(palette["accent"]), hex_to_rgba(palette["background"])]
        ring["size"] = [selected["size"].iloc[0] + SELECTED_RING_PX, selected["size"].iloc[0] + SELECTED_RING_PX / 2]
        layers.append(_dots_layer("selected", ring, False))
    # Two layers, so a click can only select a garage, not the start or the destination.
    layers.append(_dots_layer("garages", data[is_garage], clickable))
    layers.append(_dots_layer("markers", data[~is_garage], clickable))  # "~" means "not"

    if pick_target is None:
        # Pointing at a dot shows its name and (for a garage) the free spaces and the price.
        # {name} and {info} are filled in by the map from the columns of the same name.
        tooltip = {
            "html": "<b>{name}</b><br/>{info}",
            "style": {"backgroundColor": palette["surface"], "color": palette["text"], "fontSize": "13px",
                      "borderRadius": "10px", "padding": "8px 10px", "border": f"1px solid {palette['border']}"},
        }
    else:
        tooltip = None
    deck = pdk.Deck(
        layers=layers,
        initial_view_state=view,
        map_style=None,  # Streamlit's default map: light or dark streets, like the theme of the page
        tooltip=tooltip,
    )
    event = st.pydeck_chart(deck, height=MAP_HEIGHT_PX, on_select=apply_map_pick, selection_mode="single-object",
                            key=MAP_KEY)
    clicked = event.selection.objects.get("garages", [])
    if clicked:
        return clicked[0]["garage_id"]
    return None


def _dots_layer(layer_id: str, rows: pd.DataFrame, clickable: bool) -> pdk.Layer:
    """One map layer with a coloured dot per row (colour: column "rgba", radius: column "size").

    Args:
        layer_id: Id of the layer; clicks report it (e.g. "garages").
        rows: The dots.
        clickable: If False, the dots show no tooltip and cannot be clicked.

    Returns:
        A pydeck ScatterplotLayer.
    """
    return pdk.Layer(
        "ScatterplotLayer",
        id=layer_id,
        data=rows,
        get_position=["lon", "lat"],
        get_fill_color="rgba",
        get_radius="size",
        radius_units="'pixels'",  # inner quotes: a fixed value, not a column name; same size at every zoom
        stroked=True,  # a thin outline in the page colour keeps the dots crisp on the map
        get_line_color=hex_to_rgba(theme.colors()["background"]),
        line_width_min_pixels=1,
        pickable=clickable,  # needed for the tooltip and for clicks
    )


def garage_note(garage: dict, recommended_id: str | None, max_price_chf: float) -> str:
    """Short note for the table and the info box: "★ Empfehlung", "über Preislimit" or "".

    Args:
        garage: A row of the ranking as dict.
        recommended_id: Id of rank 1.
        max_price_chf: The user's price limit.

    Returns:
        The note in the chosen language, or "" if there is nothing special.
    """
    if garage["garage_id"] == recommended_id:
        return tr("★ Empfehlung", "★ Recommended")
    if is_over_budget(garage["price_per_hour"], max_price_chf):
        return tr("über Preislimit", "above price limit")
    return ""


def free_label(has_forecast: bool) -> str:
    """Name of the free spaces column: an ML forecast, or the current value (city without a model).

    Args:
        has_forecast: False for a city without an ML model.

    Returns:
        The column title in the chosen language.
    """
    if has_forecast:
        return tr("Frei (Prognose)", "Free (forecast)")
    return tr("Jetzt frei (ohne ML)", "Free now (no ML)")


def render_garage_info(garage: dict, recommended_id: str | None, max_price_chf: float,
                       has_forecast: bool = True) -> None:
    """Name and key numbers of the garage that was clicked on the map.

    Args:
        garage: A row of the ranking as dict.
        recommended_id: Id of rank 1.
        max_price_chf: The user's price limit.
        has_forecast: False for a city without an ML model: the number is then the current value.
    """
    free = garage["free_at_arrival"]
    walk = garage["walk_min"]
    if has_forecast:
        free_text = tr(f"{free} frei (Prognose)", f"{free} free (forecast)")
    else:
        free_text = tr(f"{free} jetzt frei (keine ML-Prognose)", f"{free} free now (no ML forecast)")
    parts = [
        f"**{backend.display_name(garage['name'], garage['garage_id'])}**",
        backend.status_label(backend.availability(free)),
        free_text,
    ]
    if not pd.isna(garage["price_per_hour"]):
        parts.append(f"CHF {garage['price_per_hour']:.2f}/h")
    parts.append(tr(f"{walk} min zu Fuss", f"{walk} min walk"))
    note = garage_note(garage, recommended_id, max_price_chf)
    if note:
        parts.append(note)
    st.info(" · ".join(parts), icon=":material/location_on:")


def garage_table(garages: pd.DataFrame, recommended_id: str | None, max_price_chf: float,
                 has_forecast: bool = True) -> pd.DataFrame:
    """The details of the garages for the table below the map, in the given order.

    Args:
        garages: The garages to show (ranking first, then the ones above the price limit).
        recommended_id: Id of rank 1.
        max_price_chf: The user's price limit.
        has_forecast: False for a city without an ML model.

    Returns:
        One row per garage, with column titles in the chosen language.
    """
    rows = []
    for g in garages.to_dict("records"):
        rows.append({
            tr("Parkhaus", "Car park"): backend.display_name(g["name"], g["garage_id"]),
            tr("Verfügbarkeit", "Availability"): backend.status_label(backend.availability(g["free_at_arrival"])),
            free_label(has_forecast): g["free_at_arrival"],
            "CHF/h": g["price_per_hour"],
            tr("Fussweg (min)", "Walk (min)"): g["walk_min"],
            tr("Gesamt (min)", "Total (min)"): round(g["drive_min"] + g["walk_min"]),
            tr("Hinweis", "Note"): garage_note(g, recommended_id, max_price_chf),
        })
    return pd.DataFrame(rows)


def render_garage_table(garages: pd.DataFrame, recommended_id: str | None, max_price_chf: float,
                        has_forecast: bool = True) -> None:
    """Show the table of all garages.

    Args:
        garages: The garages to show.
        recommended_id: Id of rank 1.
        max_price_chf: The user's price limit.
        has_forecast: False for a city without an ML model.
    """
    st.dataframe(garage_table(garages, recommended_id, max_price_chf, has_forecast), hide_index=True, width="stretch",
                 column_config={"CHF/h": st.column_config.NumberColumn(format="%.2f")})  # 4.00 instead of 4


def legend_items() -> list[str]:
    """The entries of the map legend as Markdown: a coloured icon and its label.

    The colours (":green[...]", ...) are the colours of the theme, the same as the dots on the map.

    Returns:
        One Markdown text per entry.
    """
    items = []
    for status in ["good", "tight", "full"]:
        color = backend.STATUS_TEXT_COLORS[status]
        items.append(f":{color}[●] {plain(backend.status_label(status))}")
    items.append(f":gray[●] {plain(tr('Über Preislimit', 'Above price limit'))}")
    items.append(f":material/radio_button_unchecked: {plain(tr('Start', 'Start'))}")  # a ring, like on the map
    items.append(f":material/adjust: {plain(tr('Ziel', 'Destination'))}")  # a dot in a ring
    items.append(f":blue[:material/adjust:] {plain(tr('Ausgewählt', 'Selected'))}")
    return items


def render_legend() -> None:
    """Colour legend below the map (labels, so colour never carries meaning alone)."""
    with st.container(key="map_legend", horizontal=True):
        for item in legend_items():
            st.caption(item, width="content")
