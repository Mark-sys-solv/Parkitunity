# Live parking data of Swiss cities

*Research and integration done with Claude Code (Anthropic) on 2026-12-03. Every endpoint below was
called on that day; field names, quirks and numbers come from the real answers.*

## Overview

| City | Status | Source and format | Live? | Auth | Licence | Updates |
|---|---|---|---|---|---|---|
| Zürich | integrated (unchanged) | ParkenDD JSON `api.parkendd.de/Zuerich`, a mirror of the PLS Zürich RSS feed | yes | none | CC0 (PLS Parkleitsystem Zürich AG) | feed: minutes; mirror lags ~10–15 min |
| Basel | integrated | Open Data Basel-Stadt, dataset 100088, Opendatasoft JSON | yes | none | CC BY 4.0 | every minute |
| St. Gallen | integrated | Open Data St.Gallen, Opendatasoft JSON | yes | none | CC BY-NC 4.0 (no commercial use) | every minute |
| Winterthur | integrated | WFS 2.0 of the city, GML 3.2 (XML) | yes | none | opendata.swiss "open use" terms | continuously |
| Genève | integrated | ArcGIS FeatureServer `Hosted/Parkings_LAST`, JSON | yes | none (public query) | not stated by the service; SITG calls it open data (free use) | every 5 min (SITG) |
| Bern | **not integrated** | XML interface of the operator, on request only | — | permission needed | operator's conditions | unknown |

Code: `src/data/cities/` (one adapter per city), `src/data/garages.py` (garages for the app).

## The cities in detail

### Zürich (unchanged)
- Endpoint: `https://api.parkendd.de/Zuerich` (read in `src/data/cities/zurich.py`).
- Official source: <https://data.stadt-zuerich.ch/dataset/parkleitsystem>. The resource there is the RSS/XML
  feed `http://www.pls-zh.ch/plsFeed/rss` (CC0). ParkenDD mirrors exactly this feed.
- **Why we keep ParkenDD:** the trained model, the history in the database and the prices in
  `data/garage_prices.csv` all use ParkenDD's garage ids (e.g. `zuerichparkhausurania`). Switching to the RSS feed would
  need new ids, new history and a new model, and would bring no new data.
- `zurich.py` reads ParkenDD (`fetch_occupancy()`), builds the `Garage` objects with dummy fallback for the app (`fetch_garages()`) and turns the records into the standard table (`fetch()`).

### Basel
- Endpoint: `https://data.bs.ch/api/explore/v2.1/catalog/datasets/100088/records?limit=100`.
- **`https://api.parkendd.de/Basel` answers, but is outdated:** its `last_updated` was 2026-11-18 when checked.
  ParkenDD names dataset 100088 of the canton as its own source, so we read that directly.
- Fields: `id` (e.g. `baselparkhauscity`, the same ids as ParkenDD), `title` ("Parkhaus City"), `name`,
  `free`, `total`, `geo_point_2d` {lat, lon}, `published` (time per garage), `status` (`offen` / `zu`),
  `address`, `auslastung_prozent`.
- Quirks: a row `baselparkhaus` without name, place or capacity (last time 2026-11-27); some garages with a
  `published` time weeks ago (sensor stopped); "Post Basel" without capacity.

### St. Gallen
- Endpoint: `https://daten.stadt.sg.ch/api/explore/v2.1/catalog/datasets/freie-parkplatze-in-der-stadt-stgallen-pls/records?limit=100`.
- Fields: `ph_id`, `ph_name`, `ph_status` (`offen`), `anzahl_parkplatze` (total), `frei`, `besetzt`,
  `besetzt_prozent`, `koordinaten` {lat, lon}, `letzte_aktualisierung`; also e-car and disabled spaces.
- 14 garages of PLS Parkleitsystem St.Gallen AG plus Parkhaus Central. Ids become `stgallen-<ph_id>`.
- Licence **CC BY-NC 4.0**: name the source; commercial use is not allowed.

### Winterthur
- Endpoint: `https://stadtplan.winterthur.ch/wms/Parkleitsystem` (WFS, layer `ms:ParkleitsystemLayer`).
- **GeoJSON is not supported.** GetCapabilities lists only GML output (`application/gml+xml; version=3.2`,
  GML 3.1.1, GML 2.1.2), and `OUTPUTFORMAT=application/json` or `geojson` returns *400 Bad Request*.
  The adapter reads the GML with Python's `xml.etree.ElementTree`.
- Fields (all text in the GML): `UID`, `Name`, `FreiePlaetze`, `BelegtePlaetze`, `Kapazitaet`,
  `LetzteAktualisierung` (e.g. `2026-12-03 18:26:23.665983+00`), `Latitude`, `Longitude`, and a point in
  LV95 (EPSG:2056).
- **Trap:** `SRSNAME=urn:ogc:def:crs:EPSG::4326` does not reproject; the server only swaps the two LV95
  numbers. We use the `Latitude`/`Longitude` attributes and, if they are missing, convert the LV95 point
  with swisstopo's approximate formulas (`swiss_coords.py`, about 1 m accurate). Both agree within 2 m.
- Capabilities: *Fees: None, AccessConstraints: Keine Einschränkungen*. opendata.swiss lists the dataset
  "Parkleitsystem Winterthur: Freie Parkplätze in Parkhäusern in Echtzeit" under the open terms of use.

### Genève
- Endpoint: `https://app2.ge.ch/tergeoservices/rest/services/Hosted/Parkings_LAST/FeatureServer/0/query`
  with `where=1=1&outFields=id,nom,placedisponible,capacite,date&outSR=4326&f=json`.
- **Public:** the service answers queries without a token (capabilities `Query,Extract`). Nothing is bypassed.
- The layer in the SITG catalogue (`ge.ch/terags/rest/services/SITG/INFOMOB_PARKING_TEMPS_REEL/MapServer/0`)
  exists, but every query failed with HTTP 400 ("Failed to execute query") when checked.
- Fields: `nom`, `placedisponible`, `capacite`, `date` (ms since 1970, UTC), `id`, and `etat` (codes 0–3;
  the service does not explain them, so we do not use them).
- Quirks: three entries with `id` −1, no geometry and capacity 0; "Mont-Blanc" twice; garages not updated
  for months (Grenus, Fontenette); more free spaces than capacity (Sous-Moulin 560/550, Fontenette 94/22).
- **Licence:** the service names none. The SITG catalogue describes its real-time parking data as open
  data for free use. **Confirm with SITG before publishing the app.**

### Bern (not integrated: permission needed)
The operator's website (<https://www.bernparking.ch>, Parkleitsystem Bern AG) states:

> "Das Zugreifen der Parkdaten von der Homepage über einen Roboter ist nicht gestattet. Wir bieten
> interessierten Diensten jedoch eine XML-Schnittstelle an. Es muss mindestens ein Link auf
> www.bernparking.ch erstellt werden. Der Wiederverkauf der Daten ist verboten."

So scraping the website is not allowed. The XML interface exists, but its address and format are only given
out on request. The city's open data ("Parkplätze (öffentlich)" on opendata.swiss) lists parking places,
**not** live occupancy. `bern.py` therefore makes no request; its status is `permission_required`.
**Next step:** ask the operator for access (contact on bernparking.ch). Then write `fetch()` like in
`basel.py` and set the status to `LIVE`.

## Hourly prices

*Collected with Claude Code (Anthropic) on 2026-12-03.* No open dataset or API in these cities has garage
prices (the Zurich dataset "Öffentlich zugängliche Parkhäuser" has none either). The official websites of the
parking guidance systems show the tariffs of each garage, so they were copied by hand into
`data/garage_prices.csv`: the price of the **first hour on a weekday during the day**, with the source page.
The robots.txt of each website was checked first; none of them excludes this use.

| City | Garages with a price | Source | Missing |
|---|---|---|---|
| Zürich | 37 / 37 | `parkleitsystem.ch/parkhaeuser/<garage>/` (PLS Zürich) | – |
| Basel | 14 / 16 | `parkleitsystem-basel.ch/parkhaus/<garage>` (the `link` field of dataset 100088) | Messe (no tariff on the page), Centralbahn (unclear: "CHF 3.50 per started 30 minutes" = 7.00/h?) |
| St. Gallen | 12 / 14 | `pls-sg.ch/parkraeume/<garage>` | Spisertor (only a daily maximum), Parkhaus Central (not a PLS garage) |
| Winterthur | 0 | – | no official list per garage found |
| Genève | 0 | `geneve-parking.ch` (Fondation des Parkings) has tariffs, but its robots.txt excludes AI crawlers | all |

Not used: **OpenStreetMap** (`charge` tags exist for only 24 Zurich garages and almost none elsewhere, and
several were outdated); **parking.ch** (a private directory whose robots.txt excludes AI crawlers).

The tariffs are written in a different way on every page ("bis 60 Minuten", "1. Stunde", "30min CHF 2.00"),
so reading them automatically would break easily; a checked table is simpler. Night, Sunday and long-stay
tariffs are not stored.

## Standard table

Every adapter returns a pandas DataFrame with these columns (`src/data/cities/base.py`):

`city, garage_id, garage_name, latitude, longitude, available_spaces, total_spaces, occupied_spaces,
occupancy_rate, price, status, last_updated, source`

- Numbers are `float`; missing values are `NaN`, never 0. Times are timezone-aware UTC (`NaT` if missing).
- `price` is `NaN` for every city: none of the sources has prices. The app adds the prices from
  `data/garage_prices.csv` itself (see "Hourly prices" below).
- `status` is `open`, `closed` or missing.

Cleaning (`normalizer.py`, the same for every city): text that is not a number becomes NaN; negative
counts and a capacity of 0 become NaN; a missing count is calculated from the other two; free spaces above
the capacity are cut to the capacity; swapped latitude/longitude is repaired; coordinates outside
Switzerland become NaN; **garages whose last update is older than `MAX_DATA_AGE_MIN` (60 min), or that have
no time, keep their name and place but their counts become NaN**; the occupancy rate is calculated only
from known numbers; duplicates (same id) keep the newest row.

## Reliability

- Timeouts: `CITY_TIMEOUT_S` = 15 s per request, one retry (`http_utils.get_json` / `get_text`).
- Logging names the city and the URL, e.g. `Basel: no usable parking data from https://data.bs.ch/...`.
- Cache: every city is asked at most once per `CITY_CACHE_TTL_S` (60 s), also after a failure.
- Isolation: `registry.load_city` catches every error of an adapter. A broken city has no rows, and the
  other cities still load.
- In the app (`garages.to_garages`), only garages with position, capacity and **current** free spaces are
  offered. A garage with unknown free spaces is never shown as having 0 free spaces.

## Using it

```python
from src.data.cities import registry
from src.data import garages, geocoding
from src.recommendation.candidates import build_candidates

registry.load_city("basel")                        # standard table of one city
registry.get_source("st-gallen").center            # also .bounds, .nominatim_viewbox(), .licence, ...
garages.fetch_garages("winterthur")                # Garage objects for the app
build_candidates(start, destination, departure, city="geneva")   # ranking input; default city: Zurich
geocoding.geocode("Bahnhofstrasse 1", viewbox=registry.get_source("basel").nominatim_viewbox())
```

Address search prefers the Zurich area unless a `viewbox` is given. With another city selected, pass its
area, otherwise "Bahnhofstrasse 1" finds Zurich's Bahnhofstrasse.

**Adding a city:** copy `basel.py`, fill in `SOURCE` (key, URL, licence, centre, area) and map the fields of
the API in `parse()`, then add the module to `ADAPTERS` in `registry.py` and a test with a recorded answer.

## Machine learning: which cities have a model

*Checked and trained on 2026-12-03 with Claude Code (Anthropic).*

| City | History to learn from | Model |
|---|---|---|
| Zürich | ParkenDD `timespan`, every ~5 min since 2021 | `models/model.pkl`, [report](zurich/model_report.md) |
| Basel | Open Data Basel-Stadt, dataset 100014, **hourly** since Feb 2019, CC BY 4.0 | `models/model_basel.pkl`, [report](basel/model_report.md) |
| St. Gallen | none: the portal has only the current values (14 rows) | no model |
| Winterthur | none: the WFS has only the live layer | no model |
| Genève | none: the server has only `Parkings_LAST`; no open occupancy series found | no model |
| Bern | no live data at all (permission needed) | no model |

**Basel.** Dataset 100014 "Zeitreihe der Belegung öffentlicher Parkhäuser Basel"
(`https://data.bs.ch/api/explore/v2.1/catalog/datasets/100014/exports/csv`) has one value per garage per
hour from 2019-02-07 to today (1.05 million rows), with the **same garage ids** as the live dataset 100088.
The CSV export has no row limit, so `python -m src.data.download_basel` gets 12 months in one request
(~10 s). The description of the dataset points to ParkenDD (`api.parkendd.de/Basel/<id>/timespan`) for
finer data; that history also exists, but it stops on 2026-11-18 and misses mid-July to mid-October 2026.
Cleaning (`download_basel.clean_history`): free spaces above the capacity are cut to it (Anfos, Claramatte,
Centralbahn, Messe, Clarahuus report more free spaces than spaces); values that stay exactly the same for
more than 72 hours are left out (Post Basel: 77 free all year and no capacity; Rebgasse: 0 free for 75
days in summer and again since 2026-10-30; Clarahuus: 0 free for weeks; Kunstmuseum: 12 days). 16,060 of
138,318 rows were left out; 15 garages remain.

Result (test weeks 2026-11-19 to 2026-12-02): k-NN (k=3) is off by **8.8 spaces** 1 hour ahead, the
baseline "same as now" by 19.2; 2 / 3 / 4 / 6 hours ahead 13.2 / 16.2 / 18.5 / 21.8 against
36.4 / 52.2 / 67.5 / 95.8.

**How it fits into the code.**
- All cities share `data/parkitunity.db`. `python -m src.ml.train --city basel` takes only the garages
  whose id starts with `basel` (`ML_CITY_ID_PREFIXES` in `config.py`).
- `predict._bundle_for` gives every garage the model that knows it. Hourly history fills only every 4th
  slot of the 15-minute table; the 4-row shift is still exactly 1 hour, so `build_table` needed no change.
- The "typical week" (`predict._typical_value`) draws a straight line between two full hours when the
  history is hourly (`_is_hourly`), instead of the ±15-minute mean used for Zurich.
- Public holidays: `features.basel_holidays` is Zurich's calendar without Berchtoldstag (2 January), used
  by `add_features` (the bundle stores its city). Fasnacht is not a public holiday and not modelled.

**In the app.** `cities.has_forecast(city)` asks `predict.has_model(city)`, i.e. whether the city's model
file loads. Without a model, `predict_free` returns the current value for every future time, and the page
says so: the hero ("There is no ML forecast here yet"), a note above the cards and "free now" on them, the
forecast tab and its legend, the map info, the table column "Free now (no ML)" and the footer.

**Why not use the Zurich model for the other cities:** its `garage_id` feature only knows Zurich garages,
and capacity, daily pattern and demand differ between cities. Without data from the city it would give
numbers that look like forecasts but are not.

**What St. Gallen, Winterthur and Genève would need:** several weeks of history per garage (the split
alone needs `VALIDATION_DAYS` + `TEST_DAYS` = 4 weeks plus training data). Either record the live APIs
(the group dropped live collection on 2026-11-22) or ask the operators for an archive (Winterthur: the
contact on opendata.swiss is tiefbau@win.ch; Genève: Fondation des Parkings / Office cantonal des
transports). Their own public holidays would be needed too (Genève: Jeûne genevois, Restauration).

**Known issue in the live data:** Rebgasse (Basel) has reported "open, 0 free" since 2026-10-30, a stuck
sensor. The model forecasts from that 0 like from a real value.

## Tests

```bash
.venv/bin/python -m pytest tests/test_cities.py                    # offline, recorded answers
RUN_LIVE_TESTS=1 .venv/bin/python -m pytest tests/test_cities.py -k live   # real APIs
```

The recorded answers in `tests/fixtures/cities/` are trimmed copies of the real answers from 2026-12-03.
