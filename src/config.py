"""Central configuration: paths, API endpoints and constants.

AI use: the This file has been created with the help of Claude Code (Anthropic) on
2026-12-03 (marked below). It is made for clearer collection of our data gathering

Secrets are read from a local ``.env`` file (see ``.env.example``). All
assumptions of the recommendation (speeds, weights, prices, ...) are collected
here, so they can be changed in one place.
"""

import os
from pathlib import Path

ROOT_DIR: Path = Path(__file__).resolve().parent.parent


def load_env_file(path: Path) -> None:
    """Read ``KEY=VALUE`` lines from a ``.env`` file into the environment.

    Lines starting with ``#`` and empty lines are skipped. Variables that are
    already set (e.g. in the terminal) are not overwritten. A missing file is
    not an error: the app then uses the default values below.

    Args:
        path: Location of the ``.env`` file.
    """
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_env_file(ROOT_DIR / ".env")

# --- Paths -----------------------------------------------------------------
DATA_DIR: Path = ROOT_DIR / "data"
RAW_DATA_DIR: Path = DATA_DIR / "raw"
PROCESSED_DATA_DIR: Path = DATA_DIR / "processed"
MODELS_DIR: Path = ROOT_DIR / "models"
DB_PATH: Path = Path(os.getenv("PARKITUNITY_DB_PATH", DATA_DIR / "parkitunity.db"))
MODEL_PATH: Path = MODELS_DIR / "model.pkl"  # saved with joblib
DOCS_DIR: Path = ROOT_DIR / "docs"
# Synthetic development data (see notebooks/generate_synthetic_data.py). Never mix with real data.
SYNTHETIC_DB_PATH: Path = DATA_DIR / "synthetic.db"

# Historical occupancy from ParkenDD (written by src/data/download_history.py; the
# folders are created by the script).
HISTORY_CSV_PATH: Path = PROCESSED_DATA_DIR / "history.csv"
GARAGES_CSV_PATH: Path = DATA_DIR / "garages.csv"

# --- External APIs -----------------------------------------------------------
# ParkenDD mirrors the official PLS Zürich feed (https://www.pls-zh.ch/plsFeed/rss, CC-0).
PARKENDD_URL: str = "https://api.parkendd.de/Zuerich"
TRANSIT_API_URL: str = "https://transport.opendata.ch/v1/connections"
# Address search (geocoding) with OpenStreetMap Nominatim. Usage policy:
# https://operations.osmfoundation.org/policies/nominatim/
NOMINATIM_URL: str = "https://nominatim.openstreetmap.org/search"
# Contact for the User-Agent (required by the policy), e.g. an e-mail address or project URL.
NOMINATIM_CONTACT: str = os.getenv("NOMINATIM_CONTACT", "")
# Prefer results in the Zurich area: lon_left, lat_top, lon_right, lat_bottom.
NOMINATIM_VIEWBOX: str = "8.35,47.50,8.75,47.25"
GEOCODING_CACHE_TTL_S: int = 7 * 24 * 3600  # addresses rarely move – cache for a week
# Real driving times from OpenRouteService if a key is set in .env, otherwise an estimate.
ROUTING_API_KEY: str = os.getenv("ROUTING_API_KEY", "")
# Matrix API: start -> all garages in ONE request (free plan: 40 requests/minute, 500/day).
# https://openrouteservice.org/dev/#/api-docs/v2/matrix/{profile}/post
OPENROUTESERVICE_MATRIX_URL: str = "https://api.openrouteservice.org/v2/matrix/driving-car"

# --- HTTP / caching ------------------------------------------------------------
REQUEST_TIMEOUT_S: int = 10  # seconds to wait for an answer (per attempt) before giving up
PARKING_TIMEOUT_S: int = 15  # ParkenDD regularly needs ~5 s to respond
PARKING_CACHE_TTL_S: int = 60  # live data in the app is refreshed at most once a minute
TRANSIT_CACHE_TTL_S: int = 300  # timetables change with the departure time: ask again after 5 minutes
ROUTING_CACHE_TTL_S: int = 3600  # roads do not change – the same route is asked at most once an hour
# Sent with every request, so the operators of the APIs can see who is asking.
USER_AGENT: str = "Parkitunity/0.1 (university project)"

# --- Domain constants --------------------------------------------------------
ZURICH_CENTER: tuple[float, float] = (47.3769, 8.5417)  # (lat, lon)
ZURICH_TZ: str = "Europe/Zurich"
# Choosing start or destination by clicking the map: an invisible grid of clickable dots
# (a click returns the nearest dot). Area: city of Zurich (lat_min, lat_max, lon_min, lon_max).
MAP_PICK_BOUNDS: tuple[float, float, float, float] = (47.32, 47.44, 8.44, 8.63)
MAP_PICK_STEP_M: int = 150  # distance between the dots = precision of a click (~8,500 dots)

# Estimated driving time (used without a routing API key, see routing.estimate_drive).
ROAD_FACTOR: float = 1.4  # straight-line distance -> approx. road distance
AVG_CITY_SPEED_KMH: float = 25.0

# Walking from the garage to the destination: straight-line distance x detour factor, rounded up.
WALKING_SPEED_KMH: float = 4.5
WALKING_DETOUR_FACTOR: float = 1.3  # streets are longer than the straight line

# --- Machine learning ----------------------------------------------------------
FORECAST_HORIZON_MIN: int = 60  # the model predicts free spots this many minutes ahead
# Extra models for later arrivals (minutes ahead, multiples of FEATURE_FREQ_MIN). Between two
# of them (and between the 1-hour model and the first one) predict_free blends smoothly, so
# e.g. at 90 min the 1-hour and the 2-hour model count half each. Measured on 5 weeks of real
# data, models for these horizons beat the "typical week" rule from 2 hours on.
LONG_HORIZONS_MIN: list[int] = [120, 180, 240, 360]
FORECAST_CURVE_HOURS: int = 6  # length of the forecast chart
FORECAST_CURVE_MAX_HOURS: int = 24  # ... if the arrival is later than that
FEATURE_FREQ_MIN: int = 15  # time grid of the features (history is resampled to 15 min)
VALIDATION_DAYS: int = 14  # the 2 weeks before the test period: compare the models
TEST_DAYS: int = 14  # the newest 2 weeks: final result of the best model, used once

# Cities with their own ML model. All cities share one database, so training takes only the garages
# whose id starts with these letters (python -m src.ml.train --city basel). The other cities have no
# history to learn from yet (see docs/swiss_parking_sources.md): the app shows their current occupancy.
ML_CITY_ID_PREFIXES: dict[str, str] = {"zurich": "zuerich", "basel": "basel"}
BASEL_MODEL_PATH: Path = MODELS_DIR / "model_basel.pkl"  # Zurich's model is MODEL_PATH
# Basel's occupancy history: one value per garage per hour since February 2019, CC BY 4.0
# (dataset 100014 of Open Data Basel-Stadt; written by src/data/download_basel.py).
BASEL_HISTORY_URL: str = "https://data.bs.ch/api/explore/v2.1/catalog/datasets/100014/exports/csv"
BASEL_HISTORY_CSV_PATH: Path = PROCESSED_DATA_DIR / "history_basel.csv"

# --- Recommendation: assumptions -------------------------------------------------
# All numbers below are rough, documented assumptions. Change them here – the
# recommendation code (src/recommendation/) reads them from this file only.

# Ranking: weights of the three criteria for every priority ("Was ist dir wichtig?").
# travel = drive + walk (less is better), price = CHF/h (less is better),
# spots = free spots at arrival (more is better). The weights of a priority sum to 1.
PRIORITY_WEIGHTS: dict[str, dict[str, float]] = {
    "fastest": {"travel": 0.7, "price": 0.15, "spots": 0.15},
    "cheapest": {"travel": 0.15, "price": 0.7, "spots": 0.15},
    "most_spots": {"travel": 0.15, "price": 0.15, "spots": 0.7},
    "balanced": {"travel": 1 / 3, "price": 1 / 3, "spots": 1 / 3},
}
DEFAULT_PRIORITY: str = "balanced"
MIN_FREE_AT_ARRIVAL: int = 10  # garages with fewer expected free spots go to the end of the ranking
# Defaults and ranges (min, max, step) of the two sliders under "Options".
DEFAULT_MAX_WALK_MIN: int = 20  # garages with a longer walk go to the end of the ranking
MAX_WALK_RANGE: tuple[int, int, int] = (5, 60, 5)
DEFAULT_ENOUGH_SPOTS: int = 200  # more free spots than this do not improve the score
ENOUGH_SPOTS_RANGE: tuple[int, int, int] = (50, 500, 50)

# Traffic light of the free spots (cards, map and forecast).
FREE_GREEN_FROM: int = 50  # green from this number on
FREE_ORANGE_FROM: int = 10  # orange from this number on, red below
CARDS_SHOWN: int = 3  # how many garages are shown as cards

ASSUMED_RATE_IF_UNKNOWN_CHF_PER_H: float = 5.0  # used for ranking/costs if a garage has no price

# Costs of the trip there AND back (times are always one way).
# Car: 2 x km x COST_PER_KM_CHF + hourly rate x length of stay.
# PLACEHOLDER: rough guess for fuel and wear. 0 = only the parking fee counts.
COST_PER_KM_CHF: float = 0.20
DEFAULT_PARKING_HOURS: float = 2.0  # assumed length of stay
PARKING_HOURS_RANGE: tuple[float, float, float] = (0.5, 8.0, 0.5)  # slider: min, max, step

# Hourly prices (src/data/prices.py). The live sources have no prices, so they were copied
# by hand from the official websites of the parking guidance systems of Zurich, Basel and
# St. Gallen on PRICES_CHECKED_ON. One row per garage, with its source page, in
# GARAGE_PRICES_FILE. The price is that of the FIRST HOUR on a weekday during the day;
# many garages get more expensive after that, so long stays come out a bit too cheap.
# Winterthur and Geneva have no prices (see docs/swiss_parking_sources.md).
GARAGE_PRICES_FILE: Path = DATA_DIR / "garage_prices.csv"
PRICES_CHECKED_ON: str = "2026-12-03"  # check the websites again from time to time

# If true, the app skips live parking data entirely. If false (default), live
# data is used and dummy data only serves as a fallback when the API fails.
USE_DUMMY_DATA: bool = os.getenv("PARKITUNITY_USE_DUMMY_DATA", "false").lower() == "true"

# --- Swiss cities (src/data/cities/) ---------------------------------------------------
# AI citation: added with Claude Code (Anthropic) on 2026-12-03.
# Every city has its own adapter; the sources, licences and checks are documented in
# docs/swiss_parking_sources.md. Zurich keeps its existing ParkenDD integration above.
DEFAULT_CITY: str = "zurich"
CITY_TIMEOUT_S: int = 15  # seconds per request; the slowest source (ParkenDD) needs ~5 s
CITY_CACHE_TTL_S: int = PARKING_CACHE_TTL_S  # every source is asked at most once a minute
# A garage whose last update is older than this has no current occupancy: its numbers are
# set to "unknown" (NaN) instead of being shown as live. The sources update every 1-5 minutes;
# Zurich's feed lags up to ~15 minutes, so one hour leaves enough room.
MAX_DATA_AGE_MIN: int = 60
# Rough area of Switzerland (lat_min, lat_max, lon_min, lon_max) to catch wrong coordinates.
SWITZERLAND_BOUNDS: tuple[float, float, float, float] = (45.8, 47.9, 5.9, 10.6)
