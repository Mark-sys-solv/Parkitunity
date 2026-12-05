"""Safe text for Streamlit's Markdown (st.markdown, st.caption, st.title, ...).

AI use: written with Claude Code (Anthropic) on 2026-12-03.

Streamlit reads every text as Markdown: ``*`` makes it italic, ``:red[...]`` colours
it, ``[a](b)`` is a link. Names of car parks and addresses come from outside, so
they must be shown exactly as they are. ``plain`` puts a backslash before every
character that Markdown could read as a command.
"""

# Characters that mean something in Markdown or in Streamlit's own Markdown extras.
MARKDOWN_CHARACTERS = "\\`*_{}[]()<>#+-.!|:~$="


def plain(text) -> str:
    r"""Escape every Markdown character, e.g. "Parkhaus *1*" -> "Parkhaus \*1\*".

    st.markdown then shows exactly the original text.

    Args:
        text: Any value; it is turned into text first.

    Returns:
        The text with a backslash before every character of ``MARKDOWN_CHARACTERS``.
    """
    result = ""
    for character in str(text):
        if character in MARKDOWN_CHARACTERS:
            result += "\\"
        result += character
    return result
