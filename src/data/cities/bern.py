"""Bern: no live data yet - the operator only gives it out on request. - request will be made in the coming future

Checked on 2026-12-03 on https://www.bernparking.ch (Parkleitsystem Bern AG):
Eine XML-Schnittstelle wird angeboten
Es muss mindestens ein Link auf www.bernparking.ch erstellt werden. Wiederverkauf der Daten ist verboten

The XML interface needs a request to the
operator (contact on bernparking.ch); its address and format are not public.
The open data of the city of Bern ("Parkplätze (öffentlich)") only lists
parking places, without live occupancy.

"""

import pandas as pd

from src.data.cities.base import PERMISSION_REQUIRED, CitySource, empty_table

# already set up the basic infrastructure to set up the bern connection

SOURCE = CitySource(
    key="bern",
    name="Bern",
    status=PERMISSION_REQUIRED,
    url="",  # the XML interface only given out on request
    data_format="XML (on request from the operator)",
    licence="operator's conditions: link to www.bernparking.ch required, no resale",
    attribution="Parkleitsystem Bern AG (www.bernparking.ch)",
    update_frequency="unknown (not public)",
    center=(46.9480, 7.4474),
    bounds=(46.92, 46.99, 7.38, 7.50),
    note="Live data needs the operator's permission (XML interface on request).",
)


def fetch() -> pd.DataFrame:
    """No request is made: without permission there is no data.

    Returns:
        An empty standard table.
    """
    return empty_table()
