"""Component "Parkhausprognose": what our ML model expects for one garage.

AI use: written with Claude (Anthropic); HTML replaced by Streamlit elements with
Claude Code (Anthropic) on 2026-12-03.

All forecast numbers come from ``predict_free`` (via the ranking and
``forecast_curve``), so list, car card and chart always show the same value.
"""

import math

import altair as alt
import pandas as pd
import streamlit as st

from src import config
from src.data import parking_api
from src.ui import backend, cities
from src.ui.garage_cards import render_number
from src.ui.language import tr
from src.ui import theme
from src.ui.text import plain

CHART_HEIGHT_PX = 320
LABEL_Y_PX = 26  # vertical centre of the arrival label
HEADROOM = 1.35  # the y axis ends 35 % above the highest value, so there is space for the label
# Outline of the arrival label (rounded rectangle, 2 units wide); "size" scales it.
LABEL_SHAPE = "M-0.9,-0.32H0.9Q1,-0.32,1,-0.22V0.22Q1,0.32,0.9,0.32H-0.9Q-1,0.32,-1,0.22V-0.22Q-1,-0.32,-0.9,-0.32Z"
LABEL_SIZE = 18_000
LABEL_SHIFT_PX = 80  # the label stands next to the arrival line


def curve_hours(arrival: pd.Timestamp, now: pd.Timestamp) -> int:
    """Length of the chart: 6 h, or longer so that a later arrival is still visible (max. 24 h).

    Args:
        arrival: Arrival at the garage.
        now: The current time.

    Returns:
        Hours to show.
    """
    needed = math.ceil((arrival - now) / pd.Timedelta(hours=1) + 1)  # 1 h of space after the arrival
    return min(max(config.FORECAST_CURVE_HOURS, needed), config.FORECAST_CURVE_MAX_HOURS)


def chart_data(curve: pd.DataFrame, arrival: pd.Timestamp, arrival_free: int) -> tuple[pd.DataFrame, bool]:
    """Table for the chart: the curve plus the point of the arrival.

    The arrival usually lies between two 15-minute steps. Its value is added
    to the line, so the green dot lies exactly on it.

    Args:
        curve: Output of ``forecast_curve``.
        arrival: Arrival at the garage.
        arrival_free: Forecast for the arrival.

    Returns:
        (columns ``time`` and ``free``, is the arrival inside the chart?).
        ``time`` is Zurich clock time as text without time zone: otherwise
        the browser would convert it to the viewer's own time zone.
    """
    visible = curve["timestamp"].iloc[0] <= arrival <= curve["timestamp"].iloc[-1]
    table = curve
    if visible:
        point = pd.DataFrame({"timestamp": [arrival], "free_pred": [arrival_free]})
        others = curve[curve["timestamp"] != arrival]
        table = pd.concat([others, point], ignore_index=True).sort_values("timestamp")
    return pd.DataFrame({"time": clock_text(table["timestamp"]), "free": table["free_pred"]}), visible


def clock_text(times: pd.Series) -> pd.Series:
    """Zurich clock time as text, e.g. "2026-11-25T11:30:00".

    Args:
        times: Timezone-aware timestamps.

    Returns:
        The times as text, without time zone.
    """
    return times.dt.tz_convert(config.ZURICH_TZ).dt.strftime("%Y-%m-%dT%H:%M:%S")


def forecast_chart(curve: pd.DataFrame, free_now: int | None, arrival: pd.Timestamp, arrival_free: int):
    """Build the Altair chart, layer by layer (the last layer is drawn on top).

    Args:
        curve: Output of ``forecast_curve``.
        free_now: Live measurement, ``None`` = no live data (no blue dot).
        arrival: When the driver gets to the garage.
        arrival_free: Forecast for the arrival (``free_at_arrival`` of the ranking).

    Returns:
        (chart, is the arrival inside the chart?)
    """
    data, visible = chart_data(curve, arrival, arrival_free)
    blue = theme.colors()["accent"]  # forecast line and live measurement (light or dark palette)
    highest = max(data["free"].max(), 10)
    if free_now is not None:
        highest = max(highest, free_now)
    top = highest * HEADROOM
    x = alt.X("time:T", title=None, axis=alt.Axis(format="%H:%M", grid=False, tickCount=6, labelOverlap=True))
    y = alt.Y("free:Q", title=None, scale=alt.Scale(domain=[0, top]), axis=alt.Axis(gridOpacity=0.4, tickCount=5, domain=False))
    tooltip = [
        alt.Tooltip("time:T", title=tr("Uhrzeit", "Time"), format="%H:%M"),
        alt.Tooltip("free:Q", title=tr("Freie Plätze (Prognose)", "Free spaces (forecast)")),
    ]

    # 1. Forecast: light blue area and dashed blue line.
    base = alt.Chart(data).encode(x=x, y=y)
    layers = [
        base.mark_area(color=blue, opacity=0.12),
        base.mark_line(color=blue, strokeDash=[6, 4], strokeWidth=2.5),
    ]
    # 2. Tooltip: the nearest point of the line reacts to the mouse.
    hover = alt.selection_point(nearest=True, on="pointerover", fields=["time"], empty=False)
    layers.append(
        base.mark_point(color=blue, filled=True, size=60)
        .encode(tooltip=tooltip, opacity=alt.condition(hover, alt.value(1), alt.value(0)))
        .add_params(hover)
    )
    # 3. Blue dot: what is measured now.
    if free_now is not None:
        measured = pd.DataFrame({"time": data["time"].iloc[:1], "free": [free_now]})
        layers.append(
            alt.Chart(measured).mark_point(color=blue, filled=True, size=130, opacity=1)
            .encode(x=x, y=y, tooltip=[tooltip[0], alt.Tooltip("free:Q", title=tr("Freie Plätze (gemessen)",
                                                                                  "Free spaces (measured)"))])
        )
    # 4. Arrival: line, dot and label in the colour of the expected availability (green, amber or red).
    arrival_color = backend.status_color(backend.availability(arrival_free))
    if visible:
        row = pd.DataFrame({
            "time": clock_text(pd.Series([arrival])),
            "free": [arrival_free],
            "label": [tr("Deine Ankunft", "Your arrival") + "\n" + spots_text(arrival_free)],
        })
        arrival_chart = alt.Chart(row)
        # The label stands on the right of the line, or on the left if the arrival is late in the chart.
        share = (arrival - curve["timestamp"].iloc[0]) / (curve["timestamp"].iloc[-1] - curve["timestamp"].iloc[0])
        if share < 0.5:
            shift = LABEL_SHIFT_PX
        else:
            shift = -LABEL_SHIFT_PX
        label = arrival_chart.encode(x=x, y=alt.value(LABEL_Y_PX))
        layers = layers + [
            arrival_chart.mark_rule(color=arrival_color, strokeDash=[4, 4], strokeWidth=1.5).encode(x=x),
            arrival_chart.mark_point(color=arrival_color, filled=True, size=130, opacity=1).encode(x=x, y=y,
                                                                                                tooltip=tooltip),
            label.mark_point(shape=LABEL_SHAPE, size=LABEL_SIZE, filled=True, color=arrival_color, opacity=1,
                             xOffset=shift),
            # Text colour that is easy to read on the status colour (dark in the dark theme, white in the light one).
            label.mark_text(color=theme.colors()["on_status"], fontWeight="bold", fontSize=13, lineBreak="\n", lineHeight=17,
                            align="center", baseline="middle", dx=shift, dy=-8).encode(text="label:N"),
        ]
    chart = alt.LayerChart(layer=layers)  # all layers in one chart, drawn on top of each other
    chart = chart.properties(height=CHART_HEIGHT_PX).configure_view(strokeWidth=0)
    return chart, visible


def spots_text(free: int) -> str:
    """Free spaces as text, e.g. "194 freie Plätze" or "1 freier Platz".

    Args:
        free: Free spaces.

    Returns:
        The text in the chosen language (singular for 1).
    """
    if free == 1:
        return tr("1 freier Platz", "1 free space")
    return tr(f"{free} freie Plätze", f"{free} free spaces")


def render_header(free_at_arrival: int) -> None:
    """The expected availability at arrival as a small coloured pill.

    Args:
        free_at_arrival: Forecast for the arrival.
    """
    status = backend.status_label(backend.availability(free_at_arrival))
    with st.container(key="forecast_head", horizontal=True, horizontal_alignment="distribute",
                      vertical_alignment="center"):
        st.caption(plain(tr("Bei deiner Ankunft", "When you arrive")), width="content")
        st.badge(status, color=backend.free_color(free_at_arrival))


def garage_facts(garage: dict) -> list[tuple[str, str]]:
    """(label, value) rows with the details of one garage.

    Args:
        garage: A row of the ranking as dict.

    Returns:
        Walk, total travel time, price and total spaces, as texts in the chosen language.
    """
    walk_min = int(garage["walk_min"])
    total_min = round(garage["drive_min"] + garage["walk_min"])
    price = "–"
    if not pd.isna(garage["price_per_hour"]):
        price = tr(f"CHF {garage['price_per_hour']:.2f} pro Stunde", f"CHF {garage['price_per_hour']:.2f} per hour")
    capacity = "–"
    if not pd.isna(garage["capacity"]):
        capacity = str(int(garage["capacity"]))
    return [
        (tr("Fussweg zum Ziel", "Walk to the destination"), tr(f"{walk_min} Min.", f"{walk_min} min")),
        (tr("Reisezeit gesamt", "Total travel time"), tr(f"{total_min} Min.", f"{total_min} min")),
        (tr("Preis", "Price"), price),
        (tr("Plätze insgesamt", "Total spaces"), capacity),
    ]


def render_facts(garage: dict) -> None:
    """The details of the garage as a small two-column list (label on the left, value on the right).

    Args:
        garage: A row of the ranking as dict.
    """
    facts = garage_facts(garage)
    with st.container(key="fact_list"):
        for i in range(len(facts)):
            label, value = facts[i]
            with st.container(key=f"fact_row_{i}", horizontal=True, horizontal_alignment="distribute"):
                st.caption(plain(label), width="content")
                st.markdown(plain(value), width="content")


def legend_items(has_measurement: bool, has_forecast: bool = True) -> list[str]:
    """The entries of the legend below the chart as Markdown (the symbols in the blue of the chart).

    Without an ML model the line is simply the current value.

    Args:
        has_measurement: True if the chart shows the live measurement (blue dot).
        has_forecast: False for a city without an ML model.

    Returns:
        One Markdown text per entry.
    """
    items = []
    if has_measurement:
        items.append(f"**●** {plain(tr('Aktuell gemessen', 'Measured now'))}")
    forecast = tr("ML-Prognose", "ML forecast")
    if not has_forecast:
        forecast = tr("Aktueller Wert (keine ML-Prognose)", "Current value (no ML forecast)")
    items.append(f"**{plain('- - -')}** {plain(forecast)}")
    return items


def render_legend(has_measurement: bool, has_forecast: bool = True) -> None:
    """Legend below the chart, centred.

    Args:
        has_measurement: True if the chart shows the live measurement.
        has_forecast: False for a city without an ML model.
    """
    with st.container(key="forecast_legend", horizontal=True, horizontal_alignment="center"):
        for item in legend_items(has_measurement, has_forecast):
            st.caption(item, width="content")


def render_forecast(garages: dict[str, dict], city: str = cities.DEFAULT_CITY) -> None:
    """Show the whole component: details on the left, the chart on the right.

    Args:
        garages: Garage id -> row of the ranking. ``st.session_state["selected_garage"]``
            must be one of the ids (app.py sets it to rank 1 by default).
        city: Key of the chosen city. Only cities with a trained model (Zurich and
            Basel) have an ML forecast; elsewhere the numbers are the current
            occupancy, and the page says so.
    """
    has_forecast = cities.has_forecast(city)
    if not has_forecast:
        st.info(tr(f"Für {cities.city_name(city)} gibt es noch keine ML-Prognose: Die Werte zeigen die aktuelle "
                   "Belegung, auch für deine Ankunftszeit.",
                   f"There is no ML forecast for {cities.city_name(city)} yet: the values show the current "
                   "occupancy, also for your arrival time."),
                icon=":material/info:")
    info_col, chart_col = st.columns([1, 2.1], gap="large")

    # Text of every garage in the dropdown, e.g. "zuerichparkhausjelmoli" -> "Parkhaus Jelmoli".
    labels = {}
    for garage_id in garages:
        labels[garage_id] = backend.display_name(garages[garage_id]["name"], garage_id)

    with info_col:
        selected_id = st.selectbox(
            tr("Parkhaus", "Car park"),
            options=list(garages),
            key="selected_garage",  # the choice is written back to the session state
            format_func=labels.get,  # Streamlit shows labels.get(garage_id) instead of the bare id
        )
    garage = garages[selected_id]
    free_at_arrival = int(garage["free_at_arrival"])
    arrival = pd.Timestamp(garage["arrival_time"]).tz_convert(config.ZURICH_TZ)
    # Example garages (API down) have no measurement.
    no_live_data = pd.isna(garage["free_now"]) or parking_api.is_dummy(selected_id)
    free_now = None
    if not no_live_data:
        free_now = int(garage["free_now"])

    with info_col:
        render_header(free_at_arrival)
        with st.container(key="forecast_numbers"):
            now_col, arrival_col, time_col = st.columns(3)
            with now_col:
                if free_now is None:
                    render_number("–", tr("Freie Plätze aktuell", "Free spaces now"), "forecast_now")
                else:
                    render_number(str(free_now), tr("Freie Plätze aktuell", "Free spaces now"), "forecast_now",
                                  backend.free_color(free_now))
            with arrival_col:
                render_number(str(free_at_arrival), tr("Frei bei Ankunft", "Free on arrival"), "forecast_arrival",
                              backend.free_color(free_at_arrival))
            with time_col:
                render_number(f"{arrival:%H:%M}", tr("Ankunft", "Arrival"), "forecast_time")
        render_facts(garage)

    with chart_col:
        hours = curve_hours(arrival, pd.Timestamp(backend.now()))
        chart, visible = forecast_chart(backend.forecast_curve(selected_id, hours), free_now, arrival, free_at_arrival)
        st.altair_chart(chart, width="stretch")
        render_legend(has_measurement=free_now is not None, has_forecast=has_forecast)
        if not visible:
            st.caption(tr(f"Deine Ankunft ({arrival:%d.%m. %H:%M}) liegt ausserhalb des gezeigten Zeitraums.",
                          f"Your arrival ({arrival:%d.%m. %H:%M}) is outside the time shown."))
