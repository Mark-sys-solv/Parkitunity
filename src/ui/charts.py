"""Bar chart car vs. public transport (``st.vega_lite_chart``).

``mode_chart_data`` prepares a small pandas table (easy to test),
``render_mode_comparison`` shows it. Only the travel time is compared: the
public transport price is not shown (it is only a rough estimate).
"""

import numpy as np
import pandas as pd
import streamlit as st

from src.models import ModeComparison
from src.ui import theme
from src.ui.language import tr

CHART_HEIGHT_PX = 110  # two horizontal bars


def mode_chart_data(comparison: ModeComparison) -> pd.DataFrame:
    """One row per mode: ``option`` (its name) and ``minutes`` (total time, one way).

    Unavailable options (no garage / no connection) get NaN, so no bar is drawn.
    """
    options = []
    minutes = []
    for label, option in [(tr("Auto", "Car"), comparison["car"]), (tr("ÖV", "Public transport"), comparison["transit"])]:
        options.append(label)
        if option["available"]:
            minutes.append(option["total_min"])
        else:
            minutes.append(np.nan)  # NaN = no bar
    return pd.DataFrame({"option": options, "minutes": minutes})


def comparison_text(comparison: ModeComparison) -> str:
    """The exact numbers below the chart, e.g. "**Auto:** 16 min · CHF 12.40 | **ÖV:** 22 min"."""
    car = comparison["car"]
    transit = comparison["transit"]
    if car["available"]:
        car_text = f"**{tr('Auto', 'Car')}:** {car['total_min']} min · CHF {car['cost_chf']:.2f}"
    else:
        car_text = f"**{tr('Auto', 'Car')}:** {tr('kein Parkhaus', 'no car park')}"
    if transit["available"]:
        transit_text = f"**{tr('ÖV', 'Public transport')}:** {transit['total_min']} min"
    else:
        transit_text = f"**{tr('ÖV', 'Public transport')}:** {tr('keine Verbindung', 'no connection')}"
    return car_text + " &nbsp;|&nbsp; " + transit_text


def render_mode_comparison(comparison: ModeComparison) -> None:
    """A horizontal bar chart of the travel times plus the exact numbers as text.

    Not ``st.bar_chart``: with ``st.vega_lite_chart`` we can choose the axis titles and the tooltip.
    """
    spec = {
        # Thin bars with rounded ends; "size" is the thickness of a bar in pixels.
        "mark": {"type": "bar", "color": theme.colors()["accent"],  # one colour for both bars: the axis names the mode
                  "size": 14, "cornerRadiusEnd": 4},
        "encoding": {
            "y": {"field": "option", "type": "nominal", "title": None, "sort": None},  # sort None: car first
            "x": {"field": "minutes", "type": "quantitative", "title": None,
                  "axis": {"tickCount": 5, "grid": False}},
            "tooltip": [
                {"field": "option", "type": "nominal", "title": "Option"},  # the same word in both languages
                {"field": "minutes", "type": "quantitative", "title": tr("Minuten", "Minutes")},
            ],
        },
    }
    chart_col, _ = st.columns([3, 2])  # not wider than needed for two bars
    with chart_col:
        st.caption(tr("Gesamtzeit (einfach), min", "Total time (one way), min"))
        st.vega_lite_chart(mode_chart_data(comparison), spec, height=CHART_HEIGHT_PX)
        st.markdown(comparison_text(comparison))
