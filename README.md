# Parkitunity 

**Group 9.6 – HSG, Computer Science (FCS)**
Team: Mark Satmer, Fabio Lymann, Loic Kofler, Hendrick Moor, Alexandra Juchler

Parkitunity is a Streamlit web app that helps drivers in Swiss cities decide **where to park** and
**whether to drive at all**. The user enters a start, a destination and a departure or arrival time. The app loads
the live occupancy of every car park in the city and uses a machine learning model to predict how many
spaces will still be free when the driver arrives at each one. It ranks the car parks by travel time,
price and expected free spaces, and compares the best car park with the next public transport
connection. Zurich and Basel have an ML forecast; Geneva, St. Gallen and Winterthur show live occupancy
only; Bern is not added yet but"coming soon".

Detailed implementation notes: [docs/technical_notes.md](docs/technical_notes.md).

## 1. Features

- **Choose a city:** Zurich, Basel, Geneva, St. Gallen, Winterthur (live data) and Bern (coming soon).
- **Plan a trip:** start and destination as an address, a place name or coordinates, or set by clicking
  the map; date and departure time, or the time you want to arrive (switch "Departure | Arrival"), or
  "Leave now".
- **See the city right now:** free spaces, number of car parks, cheapest car park with free spaces and the
  occupancy of all spaces.
- **Get a recommendation:** a map of all car parks, coloured by the free spaces expected at arrival, and the
  top 3 car parks as cards (free spaces, price, walk and total time).
- **Set a priority:** Balanced, Fastest, Cheapest or Most spaces. Options: maximum price per hour, length
  of stay, longest acceptable walk, how many free spaces are "enough", public transport comparison on/off.
- **Look at the forecast:** a chart of the expected free spaces of one car park for the next 6 hours (up to
  24 hours for a later arrival), with the live value and the arrival marked.
- **Compare car and public transport:** travel time of both, car costs, time saved by the faster option and
  links that open the route in Google Maps.
- **Table of all car parks** with availability, price, walk and total time.
- German or English, light or dark mode, and a layout for phones.

## 2. How it works

```
 live occupancy (city APIs)          history (downloaded once)
            |                                   |
            |                        python -m src.ml.train   (offline)
            v                                   v
     src/data/  ---------------->  src/ml/predict.py  <------  models/*.pkl
  (garages, prices)              predict_free(garage, arrival time)
            |                                   |
            v                                   v
  candidates.py: one row per car park: drive, walk, price, free spaces at arrival
            |
            v
  parking_score.py: weighted score of travel time, price and free spaces -> ranking
            |
            v
  mode_compare.py: rank 1 by car  vs.  next public transport connection -> faster option
            |
            v
  app.py + src/ui/: map, cards, forecast chart, comparison
```

1. **Live data:** every city has an adapter in `src/data/cities/` that downloads the current occupancy
   and cleans it into one standard table. Hourly prices come from `data/garage_prices.csv`.
2. **ML forecast:** for every car park the arrival time is the departure plus that car park's driving
   time (with an arrival time: the wanted arrival minus the walk from the car park). `predict_free` asks
   the trained models how many spaces will be free at exactly that time.
3. **Ranking:** travel time (drive + walk), price and expected free spaces are scaled to 0–1 and added up
   with the weights of the chosen priority. Car parks that are too far to walk or nearly full go to the end.
4. **Car vs. public transport:** the best car park (drive + walk) is compared with the next connection of
   transport.opendata.ch (waiting + travel time). Only the travel time decides.

All assumptions (speeds, weights, prices, thresholds) are commented constants in
[src/config.py](src/config.py).

## 3. Setup and run

Requirements: Python 3 and git. Tested on macOS with Python 3.14.3.

**macOS / Linux**

```bash
git clone https://github.com/Mark-sys-solv/Parkitunity.git
cd Parkitunity
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # then fill in NOMINATIM_CONTACT (see below)
streamlit run app.py
```

**Windows (PowerShell)**

```powershell
git clone https://github.com/Mark-sys-solv/Parkitunity.git
cd Parkitunity
py -m venv .venv
.venv\Scripts\Activate.ps1    # in cmd.exe: .venv\Scripts\activate.bat
pip install -r requirements.txt
copy .env.example .env
streamlit run app.py
```

TODO(team): the Windows commands are the standard equivalents but have not been tested.

The app opens at http://localhost:8501. No API key is needed. The trained models (`models/*.pkl`) are in
git. The history database (`data/parkitunity.db`, about 350 MB) is not: without it the app still shows
live data and ML forecasts, but the forecast between and after the model horizons is simpler (see
[technical notes, section 8](docs/technical_notes.md#8-how-predict_free-combines-the-models)). To build
it, run the downloads in section 6.

**Settings in `.env`** (all optional):

| Variable | Meaning |
|---|---|
| `NOMINATIM_CONTACT` | E-mail or project URL, sent to the address search as its usage policy asks. Please fill in. |
| `ROUTING_API_KEY` | OpenRouteService key for real driving times. Without it, driving times are estimated. |
| `PARKITUNITY_USE_DUMMY_DATA` | `true` = skip the live Zurich data and use five built-in example car parks. Default `false` (example car parks only if the API fails). |
| `PARKITUNITY_DB_PATH` | Path of the SQLite database. Default `data/parkitunity.db`. |

**Optional OpenRouteService key:** create a free account on https://openrouteservice.org, copy the key
from the dashboard into `.env` as `ROUTING_API_KEY=...` and restart the app. The free plan allows 40
requests per minute and 500 per day; one request covers all car parks of a trip.

## 4. Running the tests

```bash
pip install -r requirements-dev.txt     # adds pytest
pytest                                  # 288 tests; the APIs are replaced by recorded answers
RUN_LIVE_TESTS=1 pytest -m live         # also call the real APIs (7 tests, needs internet)
```

Without `RUN_LIVE_TESTS=1` the 7 live tests are skipped, so a normal run ends with
"281 passed, 7 skipped".

## 5. Data sources and licences 

The app combines several external sources:

| Data | Source | Licence / terms | Used for |
|---|---|---|---|
| Occupancy Zurich (live and history since March 2021) | [ParkenDD API](https://api.parkendd.de/Zuerich), a mirror of the PLS Zürich feed ([Open Data Zürich](https://data.stadt-zuerich.ch/dataset/parkleitsystem)) | CC0 (PLS Parkleitsystem Zürich AG) | Live data, training the Zurich model |
| Occupancy Basel (live) | [Open Data Basel-Stadt, dataset 100088](https://data.bs.ch/explore/dataset/100088/) | CC BY 4.0 | Live data |
| Occupancy Basel (hourly history since 2019) | [Open Data Basel-Stadt, dataset 100014](https://data.bs.ch/explore/dataset/100014/) | CC BY 4.0 | Training the Basel model |
| Occupancy St. Gallen (live) | Open Data St.Gallen (PLS Parkleitsystem St.Gallen AG) | CC BY-NC 4.0 (no commercial use) | Live data |
| Occupancy Winterthur (live) | WFS of the city of Winterthur | opendata.swiss terms: open use | Live data |
| Occupancy Geneva (live) | ArcGIS service of SITG / État de Genève | Not stated by the service; SITG calls it open data (to be confirmed) | Live data |
| Hourly prices | Websites of the parking guidance systems of Zurich, Basel and St. Gallen, copied by hand on 3 Dec 2026 | Each row of `data/garage_prices.csv` names its page | Ranking and car costs |
| Public transport | [transport.opendata.ch](https://transport.opendata.ch) | Free, no key (terms on the website) | Car vs. public transport |
| Driving times (optional) | [OpenRouteService](https://openrouteservice.org) matrix API | Free plan with API key; map data © OpenStreetMap contributors | Real driving times |
| Address search | [Nominatim](https://nominatim.openstreetmap.org) | © OpenStreetMap contributors (ODbL); [usage policy](https://operations.osmfoundation.org/policies/nominatim/) followed: own User-Agent, max. 1 request/s, results cached | Start and destination → coordinates |
| Navigation | [Google Maps URLs](https://developers.google.com/maps/documentation/urls/get-started) | Links only, no API key | "Open car route" / "Open public transport route" |
| City photos | Wikimedia Commons | CC BY / CC BY-SA, author on each photo ([static/cities/SOURCES.md](static/cities/SOURCES.md)) | Header photo of each city |

Bern has no data source: its operator shares the data only on request. How each source was checked:
[docs/swiss_parking_sources.md](docs/swiss_parking_sources.md).

## 6. ML model

**What it predicts:** the number of free spaces in one car park **1 hour ahead** (regression, target
`free_in_1h`). Extra models predict 2, 3, 4 and 6 hours ahead; the app combines them into a value for any
arrival time (see [technical notes, section 8](docs/technical_notes.md#8-how-predict_free-combines-the-models)).
Zurich and Basel each have their own model; the other cities have no history to learn from.

**Data and features:** one row per car park per 15 minutes, built from the downloaded history only (no
live collection). Features: free spaces now, hour of day, weekday, car park (as a number) and capacity.
Public holidays are an optional sixth feature (`--holiday`, not used in the saved models).

**Time-based split:** the data is split by time, never shuffled: the oldest part is for training, the
2 weeks after it for validation, the newest 2 weeks for the test. Rows 15 minutes apart are nearly the
same, so a random split would put almost the same row in training and test and make the model look
better than it is. Around each border, the rows whose answer (1 hour later) lies in the next part are
left out.

**Model choice:** k-nearest neighbours (k-NN) with k = 3, 5, 10, 20 and 50, each with a `RobustScaler`
(k-NN compares distances, so all features need the same scale). The best k on the validation set is
tested **once** on the test set, next to the baseline "in 1 hour it will be the same as now". MAE = mean
absolute error in parking spaces (lower is better).

| | Zurich | Basel |
|---|---|---|
| Data | ParkenDD, 37 car parks, measurement every ~5 min | Basel-Stadt 100014, 15 car parks, hourly |
| Train | 2025-11-22 to 2026-10-25 (833,064 rows) | 2025-12-03 to 2026-11-04 (113,266 rows) |
| Validation | 2026-10-25 to 2026-11-08 (49,580 rows) | 2026-11-04 to 2026-11-18 (4,051 rows) |
| Test | 2026-11-08 to 2026-11-22 (46,309 rows) | 2026-11-19 to 2026-12-02 (4,134 rows) |
| Best model (validation MAE) | k-NN, k = 10 (7.54) | k-NN, k = 3 (9.80) |
| **Test MAE, 1 hour ahead** | **6.93** | **8.79** |
| Baseline "same as now", test | 9.98 | 19.24 |

Test MAE for later arrivals (one extra model per horizon, chosen and tested the same way):

| Hours ahead | Zurich model | Zurich baseline | Basel model | Basel baseline |
|---:|---:|---:|---:|---:|
| 1 | 6.93 | 9.98 | 8.79 | 19.24 |
| 2 | 9.94 | 18.41 | 13.18 | 36.35 |
| 3 | 11.94 | 25.95 | 16.20 | 52.23 |
| 4 | 13.27 | 32.54 | 18.53 | 67.51 |
| 6 | 14.73 | 43.94 | 21.75 | 95.80 |

The model beats the baseline at every horizon, and the gap grows with the time ahead. The most
important feature is the current number of free spaces, followed by capacity, hour of day, car park and
weekday (permutation importance). Full reports with all models and charts:
[docs/zurich/model_report.md](docs/zurich/model_report.md) and
[docs/basel/model_report.md](docs/basel/model_report.md).

**Retraining:**

```bash
python -m src.data.download_history     # Zurich history -> data/parkitunity.db (several hours)
python -m src.ml.train                  # -> models/model.pkl + docs/zurich/
python -m src.data.download_basel       # Basel history (one request, ~10 s)
python -m src.ml.train --city basel     # -> models/model_basel.pkl + docs/basel/
```

The model files only load reliably with the scikit-learn version pinned in `requirements.txt` (1.9.1).
More options (synthetic development data, download details): [technical notes, section 9](docs/technical_notes.md#9-retraining-and-downloading-the-history).

## 7. Project structure

```
app.py                    Streamlit entry point: puts the page together
src/config.py             Paths, API addresses and all assumptions (constants)
src/models.py             Shared data types (Location, Garage, ModeComparison, ...)
src/data/                 Live APIs, SQLite database, history downloads, prices, routing, address search
src/data/cities/          One adapter per city, the normalizer and the registry
src/ml/                   Feature table, training (k-NN), prediction
src/recommendation/       Candidates, ranking, car vs. public transport
src/ui/                   One module per part of the page, plus theme and CSS
models/                   Trained models: model.pkl (Zurich), model_basel.pkl (Basel)
data/garage_prices.csv    First-hour prices (the database parkitunity.db is not in git)
docs/                     Model reports, data sources, technical notes
static/                   Logo, browser icon, city photos and their sources
notebooks/                Generator for synthetic development data
tests/                    pytest tests and recorded API answers (tests/fixtures/)
.streamlit/config.toml    Streamlit theme (light and dark palette)
```

## 8. Limitations and known issues

- **No forecast for Geneva, St. Gallen and Winterthur:** they publish no occupancy history, so the app
  shows the current occupancy there and says so on the page.
- **Bern is "coming soon":** its operator gives the live data out only on request.
- **Data gap:** the ParkenDD history has no data from 18 July to 18 October 2026, so the Zurich training
  period has a three-month hole.
- **Prices are only the first hour** on a weekday during the day; many car parks get more expensive after
  that, so long stays come out too cheap. Winterthur, Geneva and four other car parks have no price and are
  counted with an assumed CHF 5.00 per hour.
- **Car costs are parking costs only** (hourly rate x length of stay); fuel and wear are not included.
  Public transport has no price at all, so only travel times are compared.
- **Driving times** are estimated (straight line x 1.4 at 25 km/h) unless an OpenRouteService key is set;
  neither way includes live traffic.
- **Live data can be late or stuck:** the ParkenDD mirror lags 10–15 minutes behind the official feed;
  the Basel car park Rebgasse has reported "0 free" since 2026-10-30 (a stuck sensor), and the model
  forecasts from that value.
- **The typical week needs the local database**, which is not in git (see section 3).
- **Public holidays:** the typical week uses Zurich's holiday calendar for every city.
- **Styling depends on Streamlit internals** (`st-key-*` classes and `data-testid` names); a Streamlit update
  can break single CSS rules.
- **Licences:** St. Gallen's data may not be used commercially, and the licence of the Geneva service
  still has to be confirmed before the app is published.

## 9. Use of generative AI 

- **Tools:** Claude and Claude Code (Anthropic) with the model Claude Opus 5.5.
  TODO(team): name any other AI tools you used.
- **Used for (as recorded in the code):** the ML code (following the group's document "Parkitunity: The
  Machine Learning Pattern"), the recommendation logic, the city adapters and the research of their data
  sources, the price table, the Basel download, most UI components (redesign, light mode, phone layout)
  and several test files. Docstrings, comments and this README were revised with Claude Code on 2026-12-05.
- **Our own part:** TODO(team): describe it (idea, design decisions, choice of data sources, ...).
- **How we checked it:** 288 automated tests (with recorded real API answers); the forecast model counts
  only because it beats the baseline "same as now" on a test period used once; manual review and testing
  in the browser (TODO(team): say who reviewed what).
- **Where it is marked:** an `AI use:` line in every module docstring and `AI citation:` notes on single
  functions; modules marked `TODO(team)` still need a description.

## 10. Team and responsibilities

| Area | Folder(s) | Responsible |
|---|---|---|
| Data sources and APIs | `src/data/` (parking, transit, routing, geocoding, cities) | Mark |
| Database and historical data | `src/data/database.py`, `download_history.py`, `download_basel.py` | Mark |
| Machine learning | `src/ml/`, `models/`, `notebooks/` | TODO(team) | LOIC
| Recommendation logic | `src/recommendation/` | TODO(team) | LOIC
| UI and app | `app.py`, `src/ui/`, `static/`, `.streamlit/` | Fabio |
| Tests and documentation | `tests/`, `docs/`, `README.md` | Everyone |
