"""Component "Was ist dir wichtig?": the driver chooses the priority of the ranking.

AI use: written with Claude (Anthropic).
"""

import streamlit as st

from src import config
from src.ui.language import tr

# Key (used everywhere in the code) -> (German label, English label), only shown on the page.
# The default ("balanced") comes first.
PRIORITY_LABELS = {
    "balanced": ("Ausgewogen", "Balanced"),
    "fastest": ("Schnellste", "Fastest"),
    "cheapest": ("Günstigste", "Cheapest"),
    "most_spots": ("Meiste Plätze", "Most spaces"),
}


def priority_label(key: str) -> str:
    """Text shown for a priority key, e.g. "fastest" -> "Schnellste".

    Args:
        key: Priority key.

    Returns:
        The label in the chosen language.
    """
    german, english = PRIORITY_LABELS[key]
    return tr(german, english)


def render_priority() -> str:
    """Show the four options as one segmented control.

    Returns:
        The chosen priority key (also in ``st.session_state["priority"]``).
    """
    if "priority" not in st.session_state:
        st.session_state["priority"] = config.DEFAULT_PRIORITY
    return st.segmented_control(
        tr("Was ist dir wichtig?", "What matters most to you?"),
        options=list(PRIORITY_LABELS),
        format_func=priority_label,  # Streamlit calls this function to get the text of each option
        key="priority",
        required=True,  # clicking the chosen option again does not unselect it
        label_visibility="collapsed",
        width="stretch",
    )
