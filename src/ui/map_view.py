"""Map of Zurich with all garages, the start point and the destination (``st.pydeck_chart``).

The map draws coloured dots (one per row of a DataFrame):
- pointing at a dot shows its name (tooltip); clicking a garage selects it,
- start and destination are drawn as several dots on the same spot, biggest
  first. The smaller dots lie on top, so it looks like a ring or a target.
- start and destination can also be set by clicking the map (see ``make_pick_grid``).

pydeck is installed automatically together with Streamlit, so it is not an
extra entry in requirements.txt.
"""

import math

import pandas as pd
import pydeck as pdk
import streamlit as st

from src.config import MAP_PICK_BOUNDS, MAP_PICK_STEP_M, ZURICH_CENTER
from src.models import Location
from src.ui import backend

OVER_BUDGET_COLOR = "#898781"  # grey: more expensive than the user's limit
START_COLOR = "#2563eb"  # blue: start point
DESTINATION_COLOR = "#0b0b0b"  # black: destination
RING_COLOR = "#ffffff"  # white ring, so start and destination stand out on light and dark maps

# Dot sizes are radii in screen pixels.
GARAGE_SIZE_PX = 4
RECOMMENDED_SIZE_PX = 8  # the recommended garage gets a bigger dot
# Start and destination as (colour, radius in pixels), from the outside in.
START_MARKER = [(RING_COLOR, 10), (START_COLOR, 7)]  # blue dot with a white ring
DESTINATION_MARKER = [(DESTINATION_COLOR, 10), (RING_COLOR, 7), (DESTINATION_COLOR, 4)]  # target

# Used to choose a zoom level at which all dots fit on the map.
MAP_HEIGHT_PX = 500  # height of the map
MAP_HEIGHT_PHONE_PX = 340  # shorter on phones (CSS in styles.py), so the page can still be scrolled past it
MAP_WIDTH_PX = 360  # the real width depends on the screen; a phone is about this wide, so the dots fit there too
MARGIN_PX = 30  # free space around the outermost dots
EARTH_CIRCUMFERENCE_M = 40_075_016
METRES_PER_DEGREE = 111_320  # length of one degree of latitude
MIN_ZOOM, MAX_ZOOM = 8, 14  # 8 ≈ whole canton, 14 ≈ a few streets
MAP_KEY = "garage_map"  # widget key of the map (it remembers the clicked garage)
PICK_MODE_KEY = "map_pick_mode"  # widget key of the toggle "Auf der Karte setzen"
PICK_LAYER = "pick_grid"  # id of the invisible layer of clickable dots
# Toggle option (= key of the sidebar text field it fills) -> label.
PICK_TARGETS = {"origin_query": "Startpunkt", "destination_query": "Ziel"}
PICK_ICONS = {"origin_query": ":material/trip_origin:", "destination_query": ":material/flag:"}


def is_over_budget(price_per_hour: float, max_price_chf: float) -> bool:
    """True if the hourly price is above the user's limit (an unknown price, NaN, is not)."""
    return price_per_hour > max_price_chf


def marker_rows(location: Location, layers: list[tuple[str, int]], name: str) -> list[dict]:
    """Several dots on the same spot (biggest first), e.g. a dot with a ring."""
    rows = []
    for color, size in layers:
        rows.append({"lat": location.lat, "lon": location.lon, "color": color, "size": size,
                     "name": name, "garage_id": ""})
    return rows


MAP_COLUMNS = ["lat", "lon", "color", "size", "name", "garage_id"]


def hex_to_rgba(color: str) -> list[int]:
    """"#rrggbb" or "#rrggbbaa" -> [r, g, b, a] (pydeck wants numbers, not hex)."""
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
             max_price_chf: float, origin: Location | None = None) -> pd.DataFrame:
    """One row per dot: lat, lon, color, size (radius in pixels), name (tooltip), garage_id.

    Args:
        garages: Rows of ``build_candidates`` or ``rank_garages``.
        destination: Drawn as a black-and-white target (None = no valid destination).
        recommended_id: This garage gets a bigger dot.
        max_price_chf: Garages above this hourly rate are grey.
        origin: Start point, drawn as a blue dot with a white ring (None = unknown).
    """
    rows = []
    for g in garages.to_dict("records"):
        if is_over_budget(g["price_per_hour"], max_price_chf):
            color = OVER_BUDGET_COLOR
        else:
            color = backend.STATUS_COLORS[backend.availability(g["free_at_arrival"])]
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
            "garage_id": g["garage_id"],
        })
    # Start and destination come last, so they are drawn on top of the garages.
    if origin is not None:
        rows = rows + marker_rows(origin, START_MARKER, "Startpunkt")
    if destination is not None:
        rows = rows + marker_rows(destination, DESTINATION_MARKER, "Ziel")
    if not rows:
        # Nothing to show: one invisible dot keeps the map centred on Zurich.
        rows.append({"lat": ZURICH_CENTER[0], "lon": ZURICH_CENTER[1], "color": "#00000000", "size": 1,
                     "name": "", "garage_id": ""})
    return pd.DataFrame(rows, columns=MAP_COLUMNS)


def metres_per_pixel(zoom: float, lat: float) -> float:
    """How many metres one screen pixel covers at this zoom level.

    The map is drawn with deck.gl: there the whole world is 512 pixels wide at
    zoom 0, and twice as wide with every zoom level.
    """
    return EARTH_CIRCUMFERENCE_M * math.cos(math.radians(lat)) / (512 * 2**zoom)


def fit_zoom(data: pd.DataFrame) -> float:
    """Zoom level at which all dots fit on the map.

    The middle of all dots is the centre of the map; the zoom is chosen so
    that start, destination and all garages are visible.
    """
    lat = data["lat"].mean()
    height_m = (data["lat"].max() - data["lat"].min()) * METRES_PER_DEGREE
    width_m = (data["lon"].max() - data["lon"].min()) * METRES_PER_DEGREE * math.cos(math.radians(lat))
    # Metres per pixel we need so that everything fits (at least 1, for a single dot).
    # The phone height is used, so the dots fit on the shorter phone map as well.
    needed = max(height_m / (MAP_HEIGHT_PHONE_PX - 2 * MARGIN_PX), width_m / (MAP_WIDTH_PX - 2 * MARGIN_PX), 1.0)
    zoom = math.log2(metres_per_pixel(0, lat) / needed)
    return round(min(max(zoom, MIN_ZOOM), MAX_ZOOM), 1)


def make_pick_grid(bounds: tuple, step_m: int) -> pd.DataFrame:
    """Grid of points (columns lat, lon) every ``step_m`` metres inside ``bounds``.

    AI citation: written with an AI coding assistant on 2026-12-02.

    Streamlit's map only reports clicks on dots, not the coordinates of an
    empty spot. So while the user chooses a point, the map is covered with
    almost invisible clickable dots; a click returns the dot under the finger.

    Args:
        bounds: (lat_min, lat_max, lon_min, lon_max) of the area.
        step_m: Distance between two neighbouring dots in metres.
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


# The grid for the city of Zurich, calculated once when the app starts (~8,500 dots).
PICK_GRID = make_pick_grid(MAP_PICK_BOUNDS, MAP_PICK_STEP_M)


def coordinates_text(lat: float, lon: float) -> str:
    """"47.37012, 8.53910": the format the sidebar understands without an address search."""
    return f"{lat:.5f}, {lon:.5f}"


def apply_map_pick(state=None) -> None:
    """Callback of the map: a click on the grid fills the start or destination field.

    Streamlit runs it right after the click, before the page is drawn again,
    so it may still change the sidebar inputs. Afterwards the toggle goes
    back to "choose a garage".

    Args:
        state: Session state (``st.session_state``; a plain dict in the tests).
    """
    if state is None:
        state = st.session_state
    target = state.get(PICK_MODE_KEY)  # "origin_query", "destination_query" or None
    if target not in PICK_TARGETS:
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
    """Text of a toggle option, e.g. ":material/flag: Ziel"."""
    return f"{PICK_ICONS[key]} {PICK_TARGETS[key]}"


def render_pick_mode() -> str | None:
    """Toggle above the map: set the start point or the destination by clicking.

    Returns:
        The key of the field to fill (see ``PICK_TARGETS``), or None (= normal map).
    """
    target = st.segmented_control(
        "Auf der Karte setzen",
        options=list(PICK_TARGETS),
        format_func=pick_label,  # Streamlit calls this function to get the text of each option
        key=PICK_MODE_KEY,
    )
    if target:
        st.caption(f"Tippe auf die Karte, um den {PICK_TARGETS[target]} zu setzen (innerhalb der Stadt Zürich).")
    return target


def render_map(garages: pd.DataFrame, destination: Location | None, recommended_id: str | None,
               max_price_chf: float, origin: Location | None = None, pick_target: str | None = None) -> str | None:
    """Show the map with all garages, the start point and the destination.

    Args:
        pick_target: Output of ``render_pick_mode``. If set, a click on the map
            sets this point (garages cannot be clicked meanwhile).

    Returns the id of the garage the user clicked on (None = no garage clicked).
    """
    data = map_data(garages, destination, recommended_id, max_price_chf, origin)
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
        layers.append(pdk.Layer("ScatterplotLayer", id=PICK_LAYER, data=PICK_GRID, get_position=["lon", "lat"],
                                get_fill_color=[0, 0, 0, 1], get_radius=MAP_PICK_STEP_M * 0.75, pickable=True))
    # Two layers, so a click can only select a garage, not the start or the destination.
    layers.append(_dots_layer("garages", data[is_garage], clickable))
    layers.append(_dots_layer("markers", data[~is_garage], clickable))  # "~" means "not"

    if pick_target is None:
        tooltip = {"text": "{name}"}  # pointing at a dot shows its name
    else:
        tooltip = None
    deck = pdk.Deck(
        layers=layers,
        initial_view_state=view,
        map_style=None,  # Streamlit's default map, light or dark like the app
        tooltip=tooltip,
    )
    event = st.pydeck_chart(deck, height=MAP_HEIGHT_PX, on_select=apply_map_pick, selection_mode="single-object",
                            key=MAP_KEY)
    clicked = event.selection.objects.get("garages", [])
    if clicked:
        return clicked[0]["garage_id"]
    return None


def _dots_layer(layer_id: str, rows: pd.DataFrame, clickable: bool) -> pdk.Layer:
    """One map layer with a coloured dot per row (colour: column "rgba", radius: column "size")."""
    return pdk.Layer(
        "ScatterplotLayer",
        id=layer_id,
        data=rows,
        get_position=["lon", "lat"],
        get_fill_color="rgba",
        get_radius="size",
        radius_units="'pixels'",  # inner quotes: a fixed value, not a column name; same size at every zoom
        pickable=clickable,  # needed for the tooltip and for clicks
    )


def render_garage_info(garage: dict, recommended_id: str | None, max_price_chf: float) -> None:
    """Name and key numbers of the garage that was clicked on the map."""
    row = garage_table(pd.DataFrame([garage]), recommended_id, max_price_chf).iloc[0]
    parts = [f"**{row['Parkhaus']}**", row["Verfügbarkeit"], f"{row['Frei (Prognose)']} frei (Prognose)"]
    if not pd.isna(row["CHF/h"]):
        parts.append(f"CHF {row['CHF/h']:.2f}/h")
    parts.append(f"{row['Fussweg (min)']} min zu Fuss")
    if row["Hinweis"]:
        parts.append(row["Hinweis"])
    st.info(" · ".join(parts), icon="📍")


def garage_table(garages: pd.DataFrame, recommended_id: str | None, max_price_chf: float) -> pd.DataFrame:
    """The details of the garages for the table below the map, in the given order."""
    rows = []
    for g in garages.to_dict("records"):
        if g["garage_id"] == recommended_id:
            note = "★ Empfehlung"
        elif is_over_budget(g["price_per_hour"], max_price_chf):
            note = "über Preislimit"
        else:
            note = ""
        rows.append({
            "Parkhaus": backend.display_name(g["name"], g["garage_id"]),
            "Verfügbarkeit": backend.STATUS_LABELS[backend.availability(g["free_at_arrival"])],
            "Frei (Prognose)": g["free_at_arrival"],
            "CHF/h": g["price_per_hour"],
            "Fussweg (min)": g["walk_min"],
            "Gesamt (min)": round(g["drive_min"] + g["walk_min"]),
            "Hinweis": note,
        })
    return pd.DataFrame(rows)


def render_garage_table(garages: pd.DataFrame, recommended_id: str | None, max_price_chf: float) -> None:
    """Show the table of all garages."""
    st.dataframe(garage_table(garages, recommended_id, max_price_chf), hide_index=True, width="stretch")


def _swatch(background: str, size_px: int = 10) -> str:
    """A small round colour sample for the legend."""
    return (f'<span style="display:inline-block;width:{size_px}px;height:{size_px}px;border-radius:50%;'
            f'background:{background};margin:0 6px 0 14px;vertical-align:middle"></span>')


def render_legend() -> None:
    """Colour legend below the map (labels, so colour never carries meaning alone)."""
    items = []
    for status in ["good", "tight", "full"]:
        items.append(_swatch(backend.STATUS_COLORS[status]) + backend.STATUS_LABELS[status])
    items.append(_swatch(OVER_BUDGET_COLOR) + "Über Preislimit")
    items.append(_swatch(START_COLOR, 12) + "Startpunkt")
    target = f"radial-gradient(circle, {DESTINATION_COLOR} 0 30%, {RING_COLOR} 31% 62%, {DESTINATION_COLOR} 63%)"
    items.append(_swatch(target, 12) + "Ziel")
    items.append('<span style="margin-left:14px">Grosser Punkt = Empfehlung</span>')
    st.markdown(
        f'<div style="font-size:0.85rem;opacity:0.8;margin:-0.5rem 0 0.5rem -14px">{"".join(items)}</div>',
        unsafe_allow_html=True,
    )
