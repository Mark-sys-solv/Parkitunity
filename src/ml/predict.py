"""Occupancy forecast: predicts how many parking spaces will be free.

All forecasts in the app are calculated here and nowhere else.

AI use: written with the help of Claude Opus 5.5 (Anthropic).
The parts it wrote are marked "AI citation" in the code below.

Models
------
- Main model: predicts the free spaces 1 hour from now.
- Extra models: predict the free spaces 2, 3, 4 and 6 hours from now.
  They are stored in the model file (``bundle["long_models"]``);
  older model files have none.

Each model only predicts one fixed time (1 h, 2 h, ...), but users can
pick any arrival time. ``predict_free(garage_id, timestamps)`` fills the
gaps between these fixed points:

    now ───── 1 h ───── 2 h ───── 3 h ───── 4 h ───── 6 h ───── later
    latest    model     model     model     model     model

1. Now: return the latest measurement (live value or database,
   at most 30 minutes old).

2. Between now and 1 hour: draw a straight line from the latest
   measurement to the 1-hour forecast. At 30 min the result is halfway.

3. Between two models (e.g. 1 h and 2 h): start from the "typical week",
   the average number of free spaces at the same weekday and time over
   the last 4 weeks (public holidays count as Sundays). Then shift it
   up or down by how far the models differ from that normal value. The
   shift moves smoothly from the 1-hour model's difference to the 2-hour
   model's difference (at 90 min, each counts half). On 5 weeks of real
   data this was clearly more accurate than step 4 alone from 2 hours on.

4. After the last model: use the typical week, shifted by the last
   model's difference from normal. This shift halves roughly every hour,
   so far in the future the forecast becomes the typical week.

Each part ends exactly where the next one starts, so the curve never jumps.

Why not the old approach? An earlier version started at the 1-hour forecast
and went BACKWARDS along the typical week. When a garage was filling up,
it predicted far too many free spaces for the first few minutes
(e.g. 130 measured -> 168 -> 129).

Special cases
-------------
- Times in the past: return what was measured then.
- No model for this garage, or the latest measurement is older than
  30 minutes: skip the models and go straight to step 4, starting from
  the latest measurement instead of a model forecast.
- Little or no history (e.g. Geneva, only the live value): the result
  is the live value (0 if the garage is unknown).

Which cities use the model?
------------
Each city with history has its own model file (Zurich: ``model.pkl``,
Basel: ``model_basel.pkl``, see ``model_paths``). A garage uses the model
that was trained on it (``_bundle_for``).
"""

import logging
import math
from datetime import datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import streamlit as st

from src.config import (
    BASEL_MODEL_PATH,
    DB_PATH,
    FEATURE_FREQ_MIN,
    FORECAST_CURVE_HOURS,
    FORECAST_HORIZON_MIN,
    MODEL_PATH,
    PARKING_CACHE_TTL_S,
    ZURICH_TZ,
)
from src.data import database, garages
from src.data.http_utils import TimedCache
from src.ml.features import add_features, zurich_holidays

logger = logging.getLogger(__name__)

FREQ = f"{FEATURE_FREQ_MIN}min"
PROFILE_WEEKS = 4  # history used for the typical week
DEVIATION_DECAY_MIN = 90  # e-folding time of the "current deviation" (half-life ~1 h)
NOW_TOLERANCE = pd.Timedelta(minutes=5)  # a few minutes around now still count as now (small clock differences)
MAX_AGE = pd.Timedelta(minutes=30)  # older measurements no longer count as "now"
HORIZON = pd.Timedelta(minutes=FORECAST_HORIZON_MIN)
BUNDLE_KEYS = ["model", "features", "garages", "capacities", "medians", "info"]  # what model.pkl must contain

_HISTORY_CACHE = TimedCache(PARKING_CACHE_TTL_S)  # garage id -> measurements of the last weeks
_SYNTHETIC_CHECKS = {}  # (database path, time the file was changed) -> True/False


def clear_caches() -> None:
    """Forget all remembered data and models (used by the tests)."""
    _HISTORY_CACHE.clear()
    _SYNTHETIC_CHECKS.clear()
    _load_bundle.clear()


# --- The model file -----------------------------------------------------------------

def load_model(path=None) -> dict | None:
    """Load a trained model bundle (the dict saved by ``train.py``).

    The file is read once and cached; a retrained model (newer file) is picked
    up automatically on the next call.

    Args:
        path: The model file; default ``MODEL_PATH`` (Zurich).

    Returns:
        The bundle with the keys ``BUNDLE_KEYS`` (and ``long_models``), or
        ``None`` if the file is missing or cannot be loaded.
    """
    if path is None:
        path = MODEL_PATH
    path = Path(path)
    if not path.exists():
        return None
    # The time of the last change is part of the cache key: a new file is read again.
    return _load_bundle(str(path), path.stat().st_mtime)


@st.cache_resource(show_spinner=False, max_entries=4)  # Streamlit keeps the results in memory (2 cities)
def _load_bundle(path: str, mtime: float) -> dict | None:
    """Read the model file once and check that it is a complete bundle.

    Args:
        path: The model file as text.
        mtime: Time of the last change of the file; part of the cache key, so a newer file is read again.

    Returns:
        The bundle, or None if the file is broken or incomplete (the error is logged).
    """
    try:
        bundle = joblib.load(path)  # written by train.py
    except Exception:  # corrupt file, incompatible sklearn version, ...
        logger.exception("Could not load model from %s", path)
        return None
    if not isinstance(bundle, dict):
        logger.error("%s is not a valid model bundle", path)
        return None
    for key in BUNDLE_KEYS:
        if key not in bundle:
            logger.error("%s is not a valid model bundle (missing %r)", path, key)
            return None
    return bundle


def model_paths() -> dict:
    """City key -> model file, for every city that can have an ML model.

    AI citation: written with Claude Code (Anthropic) on 2026-12-03. A function
    (not a constant), so the tests can replace ``MODEL_PATH`` and ``BASEL_MODEL_PATH``.

    Returns:
        ``{"zurich": MODEL_PATH, "basel": BASEL_MODEL_PATH}``.
    """
    return {"zurich": MODEL_PATH, "basel": BASEL_MODEL_PATH}


def has_model(city: str) -> bool:
    """Check whether a trained model for this city can be loaded (the UI says so if not).

    Args:
        city: City key, e.g. "basel".

    Returns:
        True if the city has a model file that loads, False otherwise (e.g. Geneva).
    """
    path = model_paths().get(city)
    if path is None:
        return False  # e.g. Geneva: no history to learn from yet
    return load_model(path) is not None


def _bundle_for(garage_id: str) -> dict | None:
    """The model bundle that knows this garage (Zurich's or Basel's), or None."""
    for path in model_paths().values():
        bundle = load_model(path)
        if bundle is not None and garage_id in bundle["garages"]:
            return bundle
    return None


def model_info() -> dict | None:
    """Metadata of Zurich's model (data source, metrics, ...), if any.

    Returns:
        The ``info`` dict of the bundle saved by ``train.py``, or None without a model.
    """
    bundle = load_model()
    if bundle is None:
        return None
    return bundle["info"]


# --- Public functions ---------------------------------------------------------------

def predict_free(garage_id: str, timestamps) -> np.ndarray:
    """Predicted free spots of one garage - the only source of forecasts in the app.

    Args:
        garage_id: Stable garage id (same as ``Garage.id``).
        timestamps: One ``datetime`` or a list of them. Naive datetimes are Zurich local time.

    Returns:
        Array of whole numbers in ``[0, capacity]``, one per timestamp
        (also an array for a single time). 0 if the garage is completely unknown.
    """
    if isinstance(timestamps, datetime):
        times = [timestamps]
    else:
        times = list(timestamps)
    garage = garages.get_garage(garage_id)  # any city (garages.py); Zurich via cities/zurich.py
    history = _history(garage_id)

    values = []
    capacity = None
    if history.empty:
        # No history at all (e.g. dummy garages while the API is down): the live value.
        live = 0
        if garage is not None and garage.free_spots is not None:
            live = garage.free_spots
        for _ in times:
            values.append(float(live))
    else:
        now = _now()
        # The models run only once, not once per time.
        forecast = _forecast_in_1h(history, garage_id, now)
        later = {}
        if forecast is not None:
            later = _forecasts_later(history, garage_id, now)
        for time in times:
            values.append(_value_at(_to_utc(time), now, history, forecast, later))
        capacity = history["capacity"].iloc[-1]

    # Limit to [0, capacity] and round. The live capacity is the most recent one.
    if garage is not None and garage.capacity:
        capacity = garage.capacity
    if not capacity or math.isnan(capacity):
        upper = math.inf  # unknown capacity: no upper limit
    else:
        upper = float(capacity)
    results = []
    for value in values:
        results.append(round(min(max(value, 0.0), upper)))
    return np.array(results, dtype=int)


def forecast_curve(garage_id: str, hours: float = FORECAST_CURVE_HOURS) -> pd.DataFrame:
    """Forecast from now until ``hours`` ahead, every 15 minutes (via ``predict_free``).

    Args:
        garage_id: Stable garage id.
        hours: Length of the curve in hours (default ``FORECAST_CURVE_HOURS``).

    Returns:
        DataFrame with ``timestamp`` (Zurich time) and ``free_pred``.
    """
    start = _now().tz_convert(ZURICH_TZ).floor("min")
    times = pd.date_range(start, start + pd.Timedelta(hours=hours), freq=FREQ)
    return pd.DataFrame({"timestamp": times, "free_pred": predict_free(garage_id, times)})


def _now() -> pd.Timestamp:
    """Current time in UTC (separate function, so tests can fake the time)."""
    return pd.Timestamp.now(tz="UTC")


# --- The four steps (see the top of the file) -----------------------------------------

def _value_at(target: pd.Timestamp, now: pd.Timestamp, history: pd.DataFrame,
              forecast: tuple | None, later: dict | None = None) -> float:
    """Unlimited estimate for one time, see the steps at the top of the file.

    Args:
        target: The time to estimate (UTC).
        now: The current time (UTC).
        history: Measurements of the garage (output of ``_history``).
        forecast: Output of ``_forecast_in_1h``: (free now, free in 1 hour), or None.
        later: Output of ``_forecasts_later``: {minutes ahead: forecast}, may be empty.

    Returns:
        The estimated free spaces (not yet rounded or limited to the capacity).
    """
    # A time in the past (a few minutes ago still counts as now): simply what was measured then.
    if target < now - NOW_TOLERANCE:
        known = history[history["timestamp"] <= target]
        if not known.empty and target - known["timestamp"].iloc[-1] <= MAX_AGE:
            return float(known["free_spots"].iloc[-1])

    if forecast is not None:
        # Steps 1 and 2: line from the measurement (now) to the model's forecast (in 1 hour).
        free_now, free_in_1h = forecast
        share = max(0.0, (target - now) / HORIZON)  # 0 = now, 1 = in 1 hour
        if share <= 1:
            return free_now + share * (free_in_1h - free_now)

        # Step 3: between two models. AI citation: added with Claude Code (Anthropic) on 2026-11-28.
        # "Anchors" = (time ahead, forecast) of all models, sorted: 1 h, 2 h, 3 h, ...
        anchors = [(HORIZON, free_in_1h)]
        if later:
            for minutes in sorted(later):
                anchors.append((pd.Timedelta(minutes=minutes), later[minutes]))
        for i in range(len(anchors) - 1):
            ahead_a, value_a = anchors[i]
            ahead_b, value_b = anchors[i + 1]
            if target - now <= ahead_b:  # the target lies between model i and model i + 1
                return _between_models(history, target, now + ahead_a, value_a, now + ahead_b, value_b)
        # Later than the last model: continue from the last one (step 4).
        anchor_time = now + anchors[-1][0]
        anchor = anchors[-1][1]
    else:
        # No model or no fresh value: the latest measurement is the best we have.
        anchor_time = history["timestamp"].iloc[-1]
        anchor = float(history["free_spots"].iloc[-1])

    # Step 4: typical week + fading difference between the anchor (last model) and normal.
    typical = _typical_value(history, target)
    typical_at_anchor = _typical_value(history, anchor_time)
    if typical is None:
        return anchor
    if typical_at_anchor is None:
        return typical
    minutes_ahead = max(0.0, (target - anchor_time).total_seconds() / 60)
    fading = math.exp(-minutes_ahead / DEVIATION_DECAY_MIN)  # 1 at the anchor, then smaller and smaller
    return typical + (anchor - typical_at_anchor) * fading


def _between_models(history: pd.DataFrame, target: pd.Timestamp, time_a: pd.Timestamp, value_a: float,
                    time_b: pd.Timestamp, value_b: float) -> float:
    """Step 3: estimate between two model forecasts (``time_a`` < ``target`` <= ``time_b``).

    AI citation: written with Claude Code (Anthropic) on 2026-11-28.

    The typical week gives the shape of the day, the two models say how much
    today differs from it. That difference is blended linearly from the first
    model to the second, so the curve meets both forecasts exactly.

    Args:
        history: Measurements of the garage, for the typical week.
        target: The time to estimate.
        time_a: Time of the first model's forecast.
        value_a: The first model's forecast.
        time_b: Time of the second model's forecast.
        value_b: The second model's forecast.

    Returns:
        The estimated free spaces at ``target``.
    """
    share = (target - time_a) / (time_b - time_a)  # 0 = first model, 1 = second model
    typical = _typical_value(history, target)
    typical_a = _typical_value(history, time_a)
    typical_b = _typical_value(history, time_b)
    if typical is None or typical_a is None or typical_b is None:
        return value_a + share * (value_b - value_a)  # no typical week: straight line between the models
    difference_a = value_a - typical_a
    difference_b = value_b - typical_b
    return typical + difference_a + share * (difference_b - difference_a)


# --- Asking the models ----------------------------------------------------------------

def _model_input(history: pd.DataFrame, garage_id: str, now: pd.Timestamp):
    """The model bundle, the latest measurement and the input row (X) for the models.

    A measurement of the last 30 minutes counts as "now". All models (1 hour and
    later) get the same input row.

    Args:
        history: Measurements of the garage.
        garage_id: Stable garage id.
        now: The current time (UTC).

    Returns:
        ``(bundle, latest, x)``, or ``None`` without a model, for a garage the
        model does not know, or if the latest measurement is too old.
    """
    bundle = _bundle_for(garage_id)
    known = history[history["timestamp"] <= now + NOW_TOLERANCE]
    if bundle is None or known.empty:
        return None
    latest = known.iloc[-1]
    if now - latest["timestamp"] > MAX_AGE:
        return None

    # One row in the same format as the training table.
    row = pd.DataFrame({
        "time": [latest["timestamp"].tz_convert(ZURICH_TZ)],
        "garage": [garage_id],
        "capacity": [latest["capacity"]],
        "free": [latest["free_spots"]],
    })
    city = bundle["info"].get("city", "zurich")  # older model files: Zurich
    row = add_features(row, bundle["garages"], city)
    x = row[bundle["features"]].astype(float)
    # Missing values are filled like in training: capacity of the garage, otherwise the median.
    x["capacity"] = x["capacity"].fillna(bundle["capacities"].get(garage_id))
    x = x.fillna(bundle["medians"])
    return bundle, latest, x


def _forecast_in_1h(history: pd.DataFrame, garage_id: str, now: pd.Timestamp) -> tuple | None:
    """Ask the 1-hour model for one garage.

    Args:
        history: Measurements of the garage.
        garage_id: Stable garage id.
        now: The current time (UTC).

    Returns:
        ``(free spaces now, predicted free spaces in 1 hour)``, or ``None`` if
        there is no usable model input (see ``_model_input``).
    """
    model_input = _model_input(history, garage_id, now)
    if model_input is None:
        return None
    bundle, latest, x = model_input
    prediction = bundle["model"].predict(x)[0]  # predict() returns a list with one value per row
    return float(latest["free_spots"]), float(prediction)


def _forecasts_later(history: pd.DataFrame, garage_id: str, now: pd.Timestamp) -> dict:
    """Ask the extra models for later arrivals.

    Args:
        history: Measurements of the garage.
        garage_id: Stable garage id.
        now: The current time (UTC).

    Returns:
        {minutes ahead: predicted free spaces}; empty for an older model file
        without extra models, or without usable input.
    """
    model_input = _model_input(history, garage_id, now)
    if model_input is None:
        return {}
    bundle, latest, x = model_input
    forecasts = {}
    long_models = bundle.get("long_models", {})  # older model files have no extra models
    for minutes, model in long_models.items():
        forecasts[minutes] = float(model.predict(x)[0])
    return forecasts


def _typical_value(history: pd.DataFrame, when: pd.Timestamp) -> float | None:
    """Mean free spots at the same weekday and time of day (±15 min; hourly data: interpolated).

    Public holidays count as Sundays (Zurich's calendar; Basel's differs only on 2 January).

    Args:
        history: Measurements of the garage (the last ``PROFILE_WEEKS`` weeks).
        when: The time to look up.

    Returns:
        The typical number of free spaces, or None if there is no measurement at that time of the week.
    """
    local = history["timestamp"].dt.tz_convert(ZURICH_TZ)
    when_local = when.tz_convert(ZURICH_TZ)
    years = list(local.dt.year.unique()) + [when_local.year]
    holidays = zurich_holidays(years)

    # Day type: 0 = Monday ... 6 = Sunday; a public holiday counts as 6 (Sunday).
    day_type = np.where(local.dt.date.isin(holidays), 6, local.dt.day_of_week)
    if when_local.date() in holidays:
        when_type = 6
    else:
        when_type = when_local.day_of_week

    # Minutes since midnight. The difference is measured around the clock, so that
    # 23:55 and 00:05 are 10 minutes apart and not 1430.
    minute = local.dt.hour * 60 + local.dt.minute
    when_minute = when_local.hour * 60 + when_local.minute
    difference = (minute - when_minute).abs()
    difference = np.minimum(difference, 1440 - difference)

    same_day = day_type == when_type
    if _is_hourly(history):
        # Basel's history has one value per hour. Weighted mean of the values less than 60 minutes
        # away, the nearer the heavier (weight 60 - minutes away): at 20:20 the 20:00 values count
        # twice as much as the 21:00 values - a straight line from one full hour to the next.
        near = same_day & (difference < 60)
        if not near.any():
            return None
        weights = 60 - difference[near]
        values = history.loc[near, "free_spots"].astype(float)
        return float((values * weights).sum() / weights.sum())

    values = history.loc[same_day & (difference <= 15), "free_spots"]
    if len(values) == 0:
        return None
    return float(values.mean())


def _is_hourly(history: pd.DataFrame) -> bool:
    """True if the measurements are about an hour apart (Basel), not a few minutes (Zurich)."""
    if len(history) < 3:
        return False
    return history["timestamp"].diff().median() > pd.Timedelta(minutes=30)


# --- Measurements ------------------------------------------------------------------------

def _history(garage_id: str) -> pd.DataFrame:
    """Measurements of the last weeks from the database plus the current live value (cached).

    The live value is skipped for a synthetic database: mixing invented
    history with a real current value would produce meaningless forecasts.

    Args:
        garage_id: Stable garage id.

    Returns:
        DataFrame with ``timestamp`` (UTC), ``garage_id``, ``free_spots`` and
        ``capacity``, sorted by time; empty if nothing is known.
    """
    cached = _HISTORY_CACHE.get(garage_id)
    if cached is not None:
        return cached

    since = _now() - pd.Timedelta(weeks=PROFILE_WEEKS)
    frames = []
    db_path = Path(DB_PATH)
    synthetic = False
    if db_path.exists():
        synthetic = _is_synthetic(db_path)
        from_db = database.load_history(garage_id, since=since.to_pydatetime(), db_path=db_path)
        if not from_db.empty:
            frames.append(from_db)

    garage = None
    if not synthetic:
        garage = garages.get_garage(garage_id)
    if garage is not None and garage.free_spots is not None and garage.updated_at is not None:
        frames.append(pd.DataFrame({
            "timestamp": [pd.Timestamp(garage.updated_at).tz_convert("UTC")],
            "garage_id": [garage_id],
            "free_spots": [garage.free_spots],
            "capacity": [garage.capacity],
        }))

    if not frames:
        history = pd.DataFrame(columns=database.COLUMNS)
    else:
        history = pd.concat(frames, ignore_index=True)
        history = history.astype({"free_spots": float, "capacity": float})
        # The live value may also be in the database: keep each time only once.
        history = history.drop_duplicates("timestamp", keep="last").sort_values("timestamp").reset_index(drop=True)
    _HISTORY_CACHE.put(garage_id, history)
    return history


def _is_synthetic(db_path: Path) -> bool:
    """Is the database synthetic? (Remembered until the file changes.)"""
    key = (str(db_path), db_path.stat().st_mtime)
    if key not in _SYNTHETIC_CHECKS:
        _SYNTHETIC_CHECKS[key] = database.is_synthetic(db_path)
    return _SYNTHETIC_CHECKS[key]


def _to_utc(dt) -> pd.Timestamp:
    """Convert to UTC (naive = Zurich time)."""
    timestamp = pd.Timestamp(dt)
    if timestamp.tzinfo is None:
        return timestamp.tz_localize(ZURICH_TZ).tz_convert("UTC")
    return timestamp.tz_convert("UTC")
