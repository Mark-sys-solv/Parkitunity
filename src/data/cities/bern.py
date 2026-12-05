"""Bern: no live data yet - the operator only gives it out on request.

AI use: written with Claude Code (Anthropic) on 2026-12-03.

Checked on 2026-12-03 on https://www.bernparking.ch (Parkleitsystem Bern AG):
"Das Zugreifen der Parkdaten von der Homepage über einen Roboter ist nicht
gestattet. Wir bieten interessierten Diensten jedoch eine XML-Schnittstelle an.
Es muss mindestens ein Link auf www.bernparking.ch erstellt werden. Der
Wiederverkauf der Daten ist verboten."

So: no scraping of the website. The XML interface needs a request to the
operator (contact on bernparking.ch); its address and format are not public.
The open data of the city of Bern ("Parkplätze (öffentlich)") only lists
parking places, without live occupancy.

To add Bern later: ask for access, then write ``fetch()`` like in the other
adapters and set ``status`` to ``LIVE``.
"""

import pandas as pd

from src.data.cities.base import PERMISSION_REQUIRED, CitySource, empty_table

SOURCE = CitySource(
    key="bern",
    name="Bern",
    status=PERMISSION_REQUIRED,
    url="",  # the XML interface is only given out on request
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
