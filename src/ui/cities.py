"""City switch: the cities in the navigation bar and the photo of each city in the hero.

AI use: written with the help of Claude Opus 5.5 on 2026-12-03.

Which cities have live parking data comes from the data layer
(``src/data/cities/registry.py``): Zurich, Basel, Geneva, St. Gallen and
Winterthur. Bern shares its data only with the operator's permission, so it
shows its photo and a "coming soon" note. Zurich and Basel have an ML forecast
model (trained on their occupancy history); Geneva, St. Gallen and Winterthur
have no history to learn from yet, so they show the current occupancy, and the
page says so wherever a number could be mistaken for a forecast.

The photos are in ``static/cities/<city key>.jpg`` (from Wikimedia Commons, with
the author and licence below and in ``static/cities/SOURCES.md``).
"""

from pathlib import Path

import streamlit as st

from src.data.cities import registry
from src.data.cities.base import LIVE
from src.ml import predict
from src.ui.language import tr
from src.ui.theme import start_value

CITY_KEY = "city"  # widget key of the switch; the choice is in st.session_state["city"]
DEFAULT_CITY = "zurich"
PHOTO_DIR = Path(__file__).parent.parent.parent / "static" / "cities"
PHOTO_URL = "app/static/cities/"  # Streamlit serves the folder "static" at this address

# City key -> details. The keys are the same as in the data layer (registry.ADAPTERS) and are
# also the file names of the photos (e.g. "zurich" -> zurich.jpg).
#   name:    (German, English)
#   local_name: the name the city uses itself; the text in the city switch (the same in both languages)
#   trip:    example trip (start, destination) filled into the search when the city is chosen
#   photo:   what the photo shows (German, English), used as its description for screen readers
#   author, licence, source: credit of the photo (Creative Commons licences ask for it)
CITIES = {
    "zurich": {
        "name": ("Zürich", "Zurich"),
        "local_name": "Zürich",
        "trip": ("Bahnhof Oerlikon, Zürich", "Paradeplatz, Zürich"),
        "photo": ("Grossmünster an der Limmat", "Grossmünster on the Limmat river"),
        "author": "Jakub Hałun",
        "licence": "CC BY 4.0",
        "source": "https://commons.wikimedia.org/wiki/File:Grossm%C3%BCnster_and_Limmat_River,_Zurich,_20250330_1239_7931.jpg",
    },
    "basel": {
        "name": ("Basel", "Basel"),
        "local_name": "Basel",
        "trip": ("Bahnhof SBB, Basel", "Marktplatz, Basel"),
        "photo": ("Der Rhein und das Basler Münster", "The Rhine and Basel Minster"),
        "author": "kuhnmi",
        "licence": "CC BY 2.0",
        "source": "https://commons.wikimedia.org/wiki/File:Ausblick_auf_den_Rhein_und_zum_Basler_M%C3%BCnster_(11621092183).jpg",
    },
    "bern": {
        "name": ("Bern", "Bern"),
        "local_name": "Bern",
        "trip": ("Bahnhof Wankdorf, Bern", "Bundesplatz, Bern"),
        "photo": ("Die Altstadt vom Rosengarten aus", "The old town seen from the Rosengarten"),
        "author": "Daniel Kraft",
        "licence": "CC BY-SA 3.0",
        "source": "https://commons.wikimedia.org/wiki/File:Bern_Altstadt_von_Rosengarten_20211007.jpg",
    },
    "geneva": {
        "name": ("Genf", "Geneva"),
        "local_name": "Genève",
        "trip": ("Gare Cornavin, Genève", "Place du Molard, Genève"),
        "photo": ("Die Rade mit dem Jet d'eau", "The harbour with the Jet d'eau"),
        "author": "Thibaut120094",
        "licence": "CC BY 4.0",
        "source": "https://commons.wikimedia.org/wiki/File:Rade_de_Gen%C3%A8ve_2010-10-02.JPG",
    },
    "st-gallen": {
        "name": ("St. Gallen", "St. Gallen"),
        "local_name": "St. Gallen",
        "trip": ("Bahnhof St. Fiden, St. Gallen", "Marktplatz, St. Gallen"),
        "photo": ("Klosterhof mit der Stiftskirche", "The abbey courtyard with the cathedral"),
        "author": "JoachimKohler-HB",
        "licence": "CC BY-SA 4.0",
        "source": "https://commons.wikimedia.org/wiki/File:Klosterhof_mit_Stiftskirche_St._Gallen.jpg",
    },
    "winterthur": {
        "name": ("Winterthur", "Winterthur"),
        "local_name": "Winterthur",
        "trip": ("Bahnhof Oberwinterthur, Winterthur", "Marktgasse, Winterthur"),
        "photo": ("Die Türme der Stadtkirche", "The towers of the town church"),
        "author": "JoachimKohler-HB",
        "licence": "CC BY-SA 4.0",
        "source": "https://commons.wikimedia.org/wiki/File:T%C3%BCrme_der_Stadtkirche_Winterthur.jpg",
    },
}


def city_name(city: str) -> str:
    """Name of a city in the chosen language, e.g. "geneva" -> "Genf" / "Geneva".

    Args:
        city: City key.

    Returns:
        The name in German or English.
    """
    german, english = CITIES[city]["name"]
    return tr(german, english)


def city_option(city: str) -> str:
    """Text of a city in the switch, e.g. "geneva" -> "Genève".

    This text must be the same in German and English: Streamlit remembers the chosen
    option by its text, so a text that changes with the language would no longer be
    found after a language switch (that was a KeyError: 'Zurich').

    Args:
        city: City key.

    Returns:
        The name the city uses itself.
    """
    return CITIES[city]["local_name"]


def has_live_data(city: str) -> bool:
    """Check whether Parkitunity has live parking data for this city (see the data layer).

    Args:
        city: City key.

    Returns:
        True for every city except Bern.
    """
    return registry.get_source(city).status == LIVE


def has_forecast(city: str) -> bool:
    """Check whether a trained ML model forecasts the garages of this city (Zurich and Basel).

    Checks the model file itself: without it (e.g. not trained yet on this
    computer) the "forecast" is simply the current number of free spaces, and
    the page must not call it an ML forecast.

    Args:
        city: City key.

    Returns:
        True if the city's model file exists and loads.
    """
    return predict.has_model(city)


def join_names(keys: list[str]) -> str:
    """City names as text, e.g. ["zurich", "basel", "geneva"] -> "Zurich, Basel and Geneva".

    Args:
        keys: City keys.

    Returns:
        The names in the chosen language, joined with commas and "and"; "" for no cities.
    """
    names = []
    for city in keys:
        names.append(city_name(city))
    if not names:
        return ""
    if len(names) == 1:
        return names[0]
    return ", ".join(names[:-1]) + tr(" und ", " and ") + names[-1]


def live_city_names() -> str:
    """The cities with live data as text, e.g. "Zurich, Basel, Geneva, St. Gallen and Winterthur".

    Returns:
        The names in the chosen language.
    """
    keys = []
    for city in CITIES:
        if has_live_data(city):
            keys.append(city)
    return join_names(keys)


def forecast_cities() -> list[str]:
    """Keys of the cities with live data AND an ML model, e.g. ["zurich", "basel"].

    Returns:
        The city keys, in the order of ``CITIES``.
    """
    keys = []
    for city in CITIES:
        if has_live_data(city) and has_forecast(city):
            keys.append(city)
    return keys


def cities_without_forecast() -> list[str]:
    """Keys of the cities with live data but no ML model, e.g. ["geneva", "st-gallen", "winterthur"].

    Returns:
        The city keys, in the order of ``CITIES``.
    """
    keys = []
    for city in CITIES:
        if has_live_data(city) and not has_forecast(city):
            keys.append(city)
    return keys


def default_trip(city: str) -> tuple[str, str]:
    """Example trip of a city, filled into the search when the city is chosen.

    Args:
        city: City key.

    Returns:
        ``(start, destination)``, e.g. for Zurich ("Bahnhof Oerlikon, Zürich", "Paradeplatz, Zürich").
    """
    return CITIES[city]["trip"]


def city_key(value) -> str:
    """Turn a stored city value into a key of ``CITIES``, e.g. "Zurich" or "Zürich" -> "zurich".

    Normally the value already is a key. But a browser tab that was opened before the
    switch showed "Zürich" in both languages still sends the old text "Zurich", and
    Streamlit stores a text it does not know as it is: CITIES["Zurich"] was a KeyError.
    A value that is no city at all gives the default city.

    Args:
        value: The value stored for the city switch (a key or a name).

    Returns:
        A key of ``CITIES``.
    """
    if value in CITIES:
        return value
    text = str(value).strip().lower()
    for key, details in CITIES.items():
        german, english = details["name"]
        if text in (key, german.lower(), english.lower(), details["local_name"].lower()):
            return key
    return DEFAULT_CITY


def current_city() -> str:
    """Key of the chosen city (Zurich until the switch is drawn the first time).

    Returns:
        A key of ``CITIES``.
    """
    return city_key(st.session_state.get(CITY_KEY, DEFAULT_CITY))


def photo_url(city: str) -> str | None:
    """Address of the city's photo for the browser.

    Args:
        city: City key.

    Returns:
        e.g. "app/static/cities/zurich.jpg", or None if the file is missing (the
        hero then shows a plain background).
    """
    file_name = city + ".jpg"
    if not (PHOTO_DIR / file_name).exists():
        return None
    return PHOTO_URL + file_name


def photo_description(city: str) -> str:
    """What the photo shows, in the chosen language (read out by screen readers).

    Args:
        city: City key.

    Returns:
        A short description of the photo.
    """
    german, english = CITIES[city]["photo"]
    return tr(german, english)


def photo_credit(city: str) -> str:
    """Short credit of the photo, e.g. "Foto: Jakub Hałun · CC BY 4.0".

    Args:
        city: City key.

    Returns:
        Author and licence, as the Creative Commons licences ask for.
    """
    details = CITIES[city]
    return tr("Foto", "Photo") + ": " + details["author"] + " · " + details["licence"]


def init_city() -> None:
    """Choose the start city once per session, and repair a stored value that is no city key.

    app.py calls it on every run before anything is drawn, so the value of the city
    switch may still be changed here (see ``city_key``).
    """
    if CITY_KEY not in st.session_state:
        # After the light / dark switch reloaded the page, the city comes from the address (?city=basel).
        st.session_state[CITY_KEY] = start_value("city", DEFAULT_CITY)
    city = st.session_state[CITY_KEY]
    if city not in CITIES:
        st.session_state[CITY_KEY] = city_key(city)


def use_city_trip() -> None:
    """Fill the search with the example trip of the chosen city (after the city was switched).

    Otherwise the search would still look for the addresses of the city before.
    """
    start, destination = default_trip(current_city())
    st.session_state["origin_query"] = start
    st.session_state["destination_query"] = destination


def choose_city(city: str) -> None:
    """Switch to another city (callback of a button, e.g. "Show Zurich").

    Args:
        city: City key to switch to.
    """
    st.session_state[CITY_KEY] = city
    use_city_trip()


def render_city_switch() -> str:
    """Show the city dropdown in the navigation bar.

    Returns:
        The chosen city key.
    """
    init_city()
    return st.selectbox(
        tr("Stadt", "City"),
        options=list(CITIES),
        format_func=city_option,  # Streamlit calls this function to get the text of each option
        key=CITY_KEY,
        on_change=use_city_trip,  # runs right after the user picked another city
        label_visibility="collapsed",
        width=190,
        filter_mode=None,  # no typing in the field: with six cities a plain list is enough
    )
