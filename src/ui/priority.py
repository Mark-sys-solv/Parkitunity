# AI citation: this file was written with Claude (Anthropic).
"""Component "Was ist dir wichtig?": the driver chooses the priority of the ranking."""

import streamlit as st

from src import config

# Key (used everywhere in the code) -> label (only shown on the page).
PRIORITY_LABELS = {
    "fastest": ":material/schedule: Möglichst schnell ans Ziel",
    "cheapest": ":material/account_balance_wallet: Möglichst günstig parkieren",
    "most_spots": ":material/local_parking: Möglichst viele freie Parkplätze",
    "balanced": ":material/balance: Beste Gesamtoption",
}


def priority_label(key: str) -> str:
    """Text shown for a priority key, e.g. "fastest" -> "Möglichst schnell ans Ziel"."""
    return PRIORITY_LABELS[key]


def render_priority() -> str:
    """Show the four options; the chosen key is in ``st.session_state["priority"]`` and returned."""
    if "priority" not in st.session_state:
        st.session_state["priority"] = config.DEFAULT_PRIORITY
    return st.radio(
        "Was ist dir wichtig?",
        options=list(PRIORITY_LABELS),
        format_func=priority_label,  # Streamlit calls this function to get the text of each option
        key="priority",
    )
