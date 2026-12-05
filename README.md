# 🅿️ Parkitunity

Group 9.6 – HSG - Computer Science

Parkitunity is a Streamlit app for Zurich that recommends **which parking garage to head for**
(based on predicted free spots, walking distance and price) and compares whether
**public transport would be faster**.

## Setup

```bash
git clone <repo-url> && cd Parkitunity
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt     # streamlit, pandas, numpy, requests, scikit-learn, altair, pydeck
cp .env.example .env               # then set NOMINATIM_CONTACT (see "Data sources")
streamlit run app.py
```
To get the available data we accessed the following two API's

No API keys needed. Parking occupancy ([ParkenDD](https://api.parkendd.de/Zuerich)) and
transit connections ([transport.opendata.ch](https://transport.opendata.ch)) are live; if the
parking API is down, the app falls back to built-in dummy garages.

### Other commands

```bash
pip install -r requirements-dev.txt      # once: adds pytest (not needed to run the app)
pytest                                   # run all tests offline (APIs are mocked)
RUN_LIVE_TESTS=1 pytest -m live          # additionally check the real APIs
python -m src.data.download_history     # download historical occupancy (see "Data sources")
python -m src.ml.train                   # train the occupancy model (see below)
python -m src.data.download_basel        # the same for Basel (one request, ~10 s) ...
python -m src.ml.train --city basel      # ... and its own model
```

## App (UI)

```
Top:      navigation bar (sticky: logo, city switch, links Map / Forecast / About, light / dark switch (sun or
          moon), language switch DE | EN; English is the default) ·
          city hero: photo of the chosen city with a dark shade, city name, slogan ("Select your city. Enter
          your destination." · "Let intelligence find your parking spot." · No circling. No stress. Less CO₂.) ·
          search bar floating over the bottom of the hero: from · to (addresses, found via Nominatim, or
          coordinates) · date · departure time · "Find parking" (a form: the trip is recalculated when it is
          pressed) · "Leave now" · "Options" popover: max. price/h, parking time, max. walk, enough free
          spaces, public transport toggle
Overview: "<city> right now": four cards from the live data – free spaces, number of car parks, cheapest
          car park with free spaces, occupancy of all spaces (with a bar)
Results:  map (st.pydeck_chart, 60 %) – light or dark map like the page, garages coloured by predicted
          availability (before a destination is entered: by the free spaces right now), tooltip with free
          spaces and price, recommendation = bigger dot, selected garage = blue ring, start = ring,
          destination = target (white on the dark map, black on the light one); start or
          destination can be set by clicking the map
          next to it (40 %): priority (Balanced / Fastest / Cheapest / Most spaces) · top 3 garages as
          cards (free spaces at arrival of all spaces with a bar, availability, price, walk and total time,
          "Details" selects the garage) · one sentence on whether car or public transport is faster
Details:  tabs: forecast for the selected garage (next 6 h, with the arrival) · car and public transport side by
          side with time savings, buttons to Google Maps and bars · table of all garages
Footer:   logo, what the app does and the data sources (occupancy source of the chosen city)
```

The page is built only from Streamlit elements (st.markdown, st.caption, st.badge, st.progress, ...);
containers with a `key` get the CSS class `st-key-<key>`, and `src/ui/styles.py` styles them by it.
The only HTML snippet left is the light / dark switch: the theme can only be chosen when the page
loads, and every Streamlit link would open the new address in another tab.

**Design** (redesign on 2026-12-03): a calm, premium dark identity – page `#080D18`, cards `#111A2B`, electric
blue accent `#287BFF`, text `#F5F7FF` / `#8B9BB4`, green `#22C58B` for free spaces – with a matching light
palette. Big numbers, generous spacing, thin borders, round corners, and only short animations (cards slide
in, the hero photo fades in when the city changes; nothing moves if the device asks for reduced motion).

**Cities**: the city switch in the navigation bar offers Zurich, Basel, Bern, Geneva, St. Gallen and
Winterthur (`src/ui/cities.py`). The switch shows each city's own name (Zürich, Genève, …) in both
languages, because Streamlit remembers the chosen option by its text. Which of them have live data comes from the data layer
(`src/data/cities/registry.py`, see `docs/swiss_parking_sources.md`): all but Bern, whose operator shares
its data only on request – Bern shows its photo and a "coming soon" card. Choosing a city fills the search
with an example trip in that city; addresses and map clicks then use that city's area. **Zurich and Basel
have an ML model** (see "Occupancy forecast"); Geneva, St. Gallen and Winterthur publish no history to learn
from, so their numbers are the current occupancy, and the page says so wherever a number could be taken for a
forecast: the hero ("There is no ML forecast here yet"), a note above the cards and "free now" on them, the
forecast tab and its legend, the map info, the table column "Free now (no ML)" and the footer. Which city has
a model is checked on the model file itself (`cities.has_forecast` → `predict.has_model`): a city whose model
file is missing or cannot be loaded is labelled the same way. Zurich, Basel and St. Gallen have real hourly prices; Winterthur and Geneva
show "–" (see "Hourly prices" below).

**City photos**: `static/cities/<city>.jpg`, one per city, from Wikimedia Commons under Creative Commons
licences. Author and licence are shown on each photo and listed with the source links in
`static/cities/SOURCES.md`. If a photo file is missing, the hero shows a plain dark blue background instead.

The logo is in the folder `static/`: `logo-light-mode.png` (navy letters, for the white page),
`logo-dark-mode.png` (the same logo with light letters, for the dark page) and `icon.png` (the "P" alone, shown
in the browser tab). `header.logo_html()` picks the file that suits the theme. Streamlit serves this folder at
`app/static/…` because `.streamlit/config.toml` sets `[server] enableStaticServing = true`.

The look is set in two places: `.streamlit/config.toml` (Streamlit theme: a dark and a light palette in
`[theme.dark]` and `[theme.light]`, Inter font, radii) and `src/ui/styles.py` (the few CSS rules the theme
cannot do). The colours are listed once more in `src/ui/theme.py` (`DARK` and `LIGHT`) for the CSS, the map
and the charts; change a colour in both files (a test checks that they match).

Light or dark: without a choice the page follows the setting of the device. The sun / moon button reloads
the page with `?embed_options=light_theme` (or `dark_theme`), a URL parameter Streamlit reads itself; the
language, the city and the two addresses go along in the address, so the search stays filled in. Python learns the
shown theme from `st.context.theme.type`.

Phones (made with the iPhone in mind): below 640 px Streamlit stacks the columns; `styles.py` then hides the nav
links, puts the city switch on its own line, shows the overview cards two by two, keeps date and time on one
line, and makes the map 320 px high, so that you can still scroll past it.
On touch screens (`@media (pointer: coarse)`) text fields use 16 px letters, so Safari does not zoom in when
you tap one, and every button is at least 44 px high. Hover effects are for a mouse only (`@media (hover:
hover)`), so a tapped card does not stay highlighted.

| File | Content |
|---|---|
| `app.py` | Layout only |
| `src/ui/language.py` | Language switch; every text is written as `tr("German", "English")`; English is the default (`DEFAULT_LANGUAGE`) |
| `static/` | Logo (light and dark version), browser tab icon, and `cities/` with one photo per city (sources: `cities/SOURCES.md`) |
| `src/ui/cities.py` | City switch, which cities have live data or a forecast, example trips, photo credits |
| `src/ui/overview.py` | The four overview cards of the city and the "coming soon" card |
| `src/ui/footer.py` | Footer with the data sources |
| `src/ui/backend.py` | All backend calls, cached with `st.cache_data` |
| `src/ui/theme.py`, `styles.py` | Colours and CSS |
| `src/ui/header.py`, `search.py`, `priority.py`, `garage_cards.py`, `map_view.py`, `forecast.py`, `mode_cards.py`, `charts.py` | UI components (`st.form`, `st.segmented_control`, `st.pydeck_chart`, `st.altair_chart`, `st.vega_lite_chart`; pydeck and Altair come with Streamlit) |

**Hourly prices**: none of the live sources has prices. `data/garage_prices.csv` holds the price of the
first hour on a weekday during the day for 63 garages in Zurich, Basel and St. Gallen. They were copied by
hand from the official websites of the parking guidance systems on 3 Dec 2026 (`PRICES_CHECKED_ON` in
`src/config.py`); every row names its source page. `src/data/prices.py` reads the file. Garages without a
price (Winterthur, Geneva and four others) are ranked with `ASSUMED_RATE_IF_UNKNOWN_CHF_PER_H`. Many garages
get more expensive after the first hour, so long stays come out a bit too cheap. Prices change: check the
websites again from time to time and update the CSV and the date.

## Recommendation logic

The time a user enters is the **departure time**. `build_candidates` makes one row per garage:

```
arrival_time    = departure + drive_min                        (different for every garage)
free_at_arrival = predict_free(garage, arrival_time)
walk_min        = straight line x 1.3 at 4.5 km/h, rounded up
```

`rank_garages` scales travel time (drive + walk), price per hour and free spots to 0–1 (min-max) and
adds them up with the weights of the chosen priority ("Was ist dir wichtig?": fastest, cheapest,
most_spots, balanced). Two sliders: garages further than the longest acceptable walk (default 20 min) come
near the end, and more than "enough" free spots (default 200) do not improve the score. Garages with fewer than 10 expected free spots come last. The 0–1 scale only uses
suitable garages (close enough, enough spots). Garages above the
price limit are not ranked and only shown in grey.

`compare_modes` compares rank 1 of this ranking with the next public transport connection:

```
car:     time = drive + walk             costs = 2 x km x cost per km + price per hour x length of stay
transit: time = waiting + travel time    (no price: reliable ticket prices depend on zones, Halbtax, GA, …)
```

Only the travel time decides: the faster option is recommended. With the same time or without transit
data nothing is recommended. **All assumptions** (speeds, weights, cost per km, …) are commented
constants in [src/config.py](src/config.py) under "Recommendation: assumptions".

## Occupancy forecast (ML)

The model answers: **how many spaces will be free in this garage in 1 hour?** (regression, target
`free_in_1h`). The table has one row per garage per 15 minutes; features are `free`, `hour`, `weekday`,
`garage_id` and `capacity` (optional: public holidays). Results: [docs/zurich/model_report.md](docs/zurich/model_report.md).

The model is trained on **historical data only** (see "Data sources"): download it once, then train.

```bash
python -m src.data.download_history             # -> history.csv + data/parkitunity.db (several hours)
python -m src.ml.train                          # train on the real history (data/parkitunity.db)
python -m src.ml.train --holiday                # also use public holidays as a feature
```

**Basel** has its own model, trained the same way on Basel's history (one value per garage per hour,
Open Data Basel-Stadt). Results: [docs/basel/model_report.md](docs/basel/model_report.md) – on the test
weeks the model is off by 8.9 spaces at 1 hour, the baseline "same as now" by 19.2.

```bash
python -m src.data.download_basel               # -> history_basel.csv + data/parkitunity.db (~10 s)
python -m src.ml.train --city basel             # -> models/model_basel.pkl + docs/basel/ (~30 s)
```

All cities share one database; `--city` takes only the garages of that city (their ids start with
`zuerich` or `basel`, `ML_CITY_ID_PREFIXES` in `src/config.py`). In the app, every garage uses the model
that knows it. Geneva, St. Gallen and Winterthur have no model: none of them publishes a history (see
`docs/swiss_parking_sources.md`).

For quick experiments without downloading, there is **synthetic development data**
(clearly marked, stored in a separate file, never real results):

```bash
python notebooks/generate_synthetic_data.py     # -> data/synthetic.db (8 weeks, real garage ids)
python -m src.ml.train --db data/synthetic.db   # -> models/model.pkl + docs/
PARKITUNITY_DB_PATH=data/synthetic.db streamlit run app.py   # app shows a "synthetic" warning
```

The data is split **by time** (train = oldest, validation = 2 weeks, test = newest 2 weeks; never
shuffled). Five kinds of scikit-learn regressors are compared on the validation set by MAE; only the
best one is tested, once, next to the baseline "same as now". The tested model is saved with `joblib`
to `models/` (training takes about 1 min), the report to `docs/`. `joblib` is installed
together with scikit-learn. The trained files are in git, so every user gets the forecast without
training. They only load reliably with the scikit-learn version pinned in `requirements.txt`: after
retraining with another version, update the pin and commit the new files.

**Later arrivals:** `train.py` also trains one extra model each for 2, 3, 4 and 6 hours ahead
(`LONG_HORIZONS_MIN` in `src/config.py`), chosen and tested the same way (training then takes a few
minutes; `--long-horizons` without a value trains only the 1-hour model). `predict_free` uses the
1-hour model up to 1 hour (line from the live value), blends between two models after that (at 90 min
the 1-hour and the 2-hour model count half each) and uses the "typical week" after the last model;
see the docstring of `src/ml/predict.py`. Measured on the full 12 months of data (validation
period), the app with the extra models is off by 13.0 / 15.6 / 17.4 / 19.3 spaces at 2 / 3 / 4 / 6
hours, instead of 15.1 / 18.9 / 20.1 / 21.1 with the 1-hour model + typical week alone.

## Data sources

| Data | Source | Used for |
|---|---|---|
| Historical occupancy (every ~5 min since March 2021) | [ParkenDD API](https://api.parkendd.de/Zuerich), documented by [Open Data Zürich](https://opendatazurich.github.io/parkendd-api) – data from PLS Parkleitsystem Zürich AG (CC-0) | **Training the model** |
| Current occupancy | same API, `/Zuerich` | Input for the forecast in the app |
| Historical occupancy Basel (hourly since 2019) | [Open Data Basel-Stadt, dataset 100014](https://data.bs.ch/explore/dataset/100014/) (CC BY 4.0) | **Training the Basel model** |
| Public transport | [transport.opendata.ch](https://transport.opendata.ch) | Car vs. public transport |
| Driving times (optional) | [OpenRouteService](https://openrouteservice.org) – free API key in `.env` as `ROUTING_API_KEY` | Real driving times on the road network; without a key the app estimates them |
| Address search | [Nominatim](https://nominatim.openstreetmap.org) – © OpenStreetMap contributors (ODbL) | Start point and destination → coordinates |
| Navigation | [Google Maps URLs](https://developers.google.com/maps/documentation/urls/get-started) (link only, no API key) | "Autoroute öffnen" / "ÖV-Route öffnen" |

**Address search (Nominatim):** we follow the
[Nominatim usage policy](https://operations.osmfoundation.org/policies/nominatim/) – our own
User-Agent with project name and contact, at most 1 request per second, results cached for a week,
search limited to Switzerland (Zurich preferred), attribution in the app footer. Put a contact
(e-mail or project URL) into `.env` as `NOMINATIM_CONTACT`; see `src/data/geocoding.py`.

The forecast model is trained **only on historical data** – there is no ongoing data collection.
`python -m src.data.download_history` fetches the history of all Zurich garages (default: last
12 months; `--start` / `--end` to change) and writes:

- the history into `data/parkitunity.db`, which training and the app read
- the same as CSV files (created by the script, git-ignored, not needed afterwards):
  `data/processed/history.csv` (`timestamp`, `garage_id`, `garage_name`, `free`, `total`, ~150 MB)
  and `data/garages.csv` (`id`, `name`, `lat`, `lon`, `total`)

Good to know about the API: at most 7 days per request and ~10 s per request, so 12 months for
all garages take **several hours**. That is why every finished garage is saved right away in
`data/raw/history_<garage_id>.csv`. If the download stops, just start it again: garages that
already have a file are skipped, and at the end all files are merged into `history.csv`.
To download a different period, delete `data/raw/history_*.csv` first.
There is no data from 18 July to 18 October 2026.
Run the download again now and then, so that the app's "typical week" stays up to date.

`python -m src.data.download_basel` fetches the Basel history in **one request** (the portal's CSV export
has no row limit; default: last 12 months, `--start` / `--end` to change) into the same database and
`data/processed/history_basel.csv`. It cuts free spaces above the capacity to the capacity (as the live
data does) and leaves out values that stay exactly the same for more than 3 days (stuck sensor or closed
garage: "Post Basel" shows 77 free all year, Rebgasse showed 0 free for 75 days in summer 2026). Because the
history is hourly, the app's "typical week" draws a straight line between two full hours for Basel.

## Project structure

```
app.py                  Streamlit entry point (UI composition only)
src/config.py           Paths, API URLs, constants
src/models.py           Shared data types (Garage, Location, ModeComparison, …)
src/data/               External APIs, SQLite database, history download
src/ml/                 Features, training, prediction
src/recommendation/     Garage ranking, car vs. transit comparison
src/ui/                 Navigation, search bar, map, cards, charts
models/                 Trained model files (model.pkl, model_basel.pkl, in git)
data/                   SQLite database parkitunity.db (not in git)
notebooks/              Generator for synthetic test data
tests/                  Tests
docs/                   Documentation, reports
```

## Key interfaces

| Function | Module | Returns |
|---|---|---|
| `predict_free(garage_id, timestamps) -> array` | `src/ml/predict.py` | Predicted free spots, the only source of forecasts (line from now to the 1-h model, blend of the 2/3/4/6-h models after that, typical week beyond) |
| `forecast_curve(garage_id) -> DataFrame` | `src/ml/predict.py` | `timestamp`, `free_pred` for the next 6 h in 15-min steps (via `predict_free`) |
| `build_table(history) -> DataFrame` | `src/ml/features.py` | One row per garage per 15 min, with target `free_in_1h` |
| `add_features(table, garages) -> DataFrame` | `src/ml/features.py` | Adds the features (shared by training and prediction) |
| `compare_modes(best, transit, parking_hours) -> dict` | `src/recommendation/mode_compare.py` | `{"car": {...}, "transit": {...}, "recommendation": "car" \| "transit" \| None}` (fields: `src/models.py`) |
| `build_candidates(start, ziel, departure=None) -> DataFrame` | `src/recommendation/candidates.py` | One row per garage: live data, travel times, price, forecast at arrival |
| `rank_garages(candidates, priority) -> DataFrame` | `src/recommendation/parking_score.py` | Same rows sorted, with `score` and `rank` |
| `fetch_occupancy() -> list[dict]` | `src/data/parking_api.py` | Raw occupancy per garage: `garage_id`, `name`, `free_spots`, `capacity`, `timestamp` (UTC), `lat`, `lon` |
| `fetch_garages() -> list[Garage]` | `src/data/parking_api.py` | Garages for the app (cached 60 s, dummy fallback) |
| `get_transit_options(origin, destination, departure_time) -> dict \| None` | `src/data/transit_api.py` | Best ÖV connection: `duration_min`, `transfers`, `departure`, `arrival`, `sections` (cached 5 min) |
| `get_drives(origin, destinations) -> list[(km, min)]` | `src/data/routing.py` | Drives to many destinations at once (OpenRouteService with a key, otherwise estimated) |
| `geocode(address) -> (lat, lon) \| None` | `src/data/geocoding.py` | Coordinates of an address in Switzerland (Nominatim, cached, max. 1 request/s) |
| `load_history(garage_id=None, since=None) -> DataFrame` | `src/data/database.py` | Historical occupancy from SQLite |

For transit connections, places can be given as an address string, a `(lat, lon)` tuple or a `Location`.

Changing one of these signatures? Tell the team and update `tests/test_interfaces.py`.

## Responsibilities

| Area | Folder(s) | Responsible |
|---|---|---|
| Data sources & APIs | `src/data/parking_api.py`, `transit_api.py`, `routing.py`, `geocoding.py` | Person A |
| Database & historical data | `src/data/database.py`, `download_history.py`, `data/` | Person B |
| Machine learning | `src/ml/`, `models/`, `notebooks/` | Person C |
| Recommendation logic | `src/recommendation/` | Person D |
| UI & app | `app.py`, `src/ui/` | Person E |
| Tests & docs | `tests/`, `docs/`, `README.md` | Everyone |
