"""Download the occupancy history of the Basel garages (Open Data Basel-Stadt).

AI use: written with Claude Code (Anthropic) on 2026-12-03.

Usage:
    python -m src.data.download_basel                             # last 12 months
    python -m src.data.download_basel --start 2024-01-01 --end 2024-12-31
    python -m src.data.download_basel --no-db                     # only write the CSV file

Output:
    data/processed/history_basel.csv   timestamp, garage_id, garage_name, free, total
    + import into the SQLite database (config.DB_PATH), next to the Zurich history.
      The Basel model is then trained with: python -m src.ml.train --city basel

The source (checked on 2026-12-03):
- Dataset 100014 "Zeitreihe der Belegung öffentlicher Parkhäuser Basel",
  https://data.bs.ch/explore/dataset/100014/ , licence CC BY 4.0.
- One value per garage per HOUR, from February 2019 until today (Zurich: every ~5 minutes).
- The garage ids (e.g. ``baselparkhauscity``) are the same as in the live data
  (dataset 100088, ``src/data/cities/basel.py``), so the model can use the live values.
- Unlike ParkenDD (``download_history.py``), the whole period comes in ONE request:
  the "exports" address of the portal has no row limit (12 months: ~140,000 rows).
"""

import argparse
import io
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from src.config import BASEL_HISTORY_CSV_PATH, BASEL_HISTORY_URL, DB_PATH, ZURICH_TZ
from src.data.download_history import DEFAULT_DAYS, import_into_db, parse_day
from src.data.http_utils import get_text

logger = logging.getLogger(__name__)

TIMEOUT_S = 180  # the export of a whole year takes a while
COLUMNS = ["timestamp", "garage_id", "garage_name", "free", "total"]
# A value that stays exactly the same for more than this many hourly values in a row is left out
# (stuck sensor or closed garage). Checked on the data of Dec 2025 - Dec 2026: "Post Basel" shows
# 77 free all year, Rebgasse 0 free for 75 days; an empty garage over Christmas stays the same for
# at most ~2.5 days (Anfos), so 3 days is the limit.
STUCK_VALUES = 72


def fetch_history(start: datetime, end: datetime) -> pd.DataFrame | None:
    """All hourly values of all Basel garages between start (inclusive) and end (exclusive).

    Args:
        start: First day (only the date is used).
        end: Day after the last day (only the date is used).

    Returns:
        The raw table with the columns of the source (``published``, ``id``,
        ``title``, ``free``, ``total``), or ``None`` if the download failed.
    """
    params = {
        # The query language of the portal (Opendatasoft "ODSQL"): dates as date'YYYY-MM-DD'.
        "where": f"published >= date'{start:%Y-%m-%d}' and published < date'{end:%Y-%m-%d}'",
        "select": "published,id,title,free,total",
        "order_by": "published",
        "timezone": "UTC",
    }
    text = get_text(BASEL_HISTORY_URL, params=params, timeout=TIMEOUT_S, retries=2)
    if text is None:
        return None
    # The portal writes CSV with ";" between the values.
    return pd.read_csv(io.StringIO(text), sep=";")


def clean_history(raw: pd.DataFrame) -> pd.DataFrame:
    """Bring the raw Basel table into the same shape as the Zurich history.

    - Rows without garage or free spaces and negative counts are left out.
    - More free spaces than the capacity are cut to the capacity (the live
      data of ``src/data/cities/normalizer.py`` does the same).
    - A garage with two values at the same time keeps only one.
    - Values that are stuck for days are left out (``drop_stuck_values``).

    Args:
        raw: Output of ``fetch_history``.

    Returns:
        DataFrame with ``timestamp`` (Zurich time), ``garage_id``, ``garage_name``,
        ``free`` and ``total``, sorted by time and garage.
    """
    history = pd.DataFrame({
        "timestamp": pd.to_datetime(raw["published"], utc=True).dt.tz_convert(ZURICH_TZ),
        "garage_id": raw["id"],
        "garage_name": raw["title"],
        "free": pd.to_numeric(raw["free"], errors="coerce"),  # text that is not a number -> NaN
        "total": pd.to_numeric(raw["total"], errors="coerce"),
    })
    history = history.dropna(subset=["garage_id", "free"])
    history = history[history["free"] >= 0].copy()
    too_many = history["free"] > history["total"]  # False where the capacity is unknown
    history.loc[too_many, "free"] = history.loc[too_many, "total"]
    history = history.drop_duplicates(subset=["garage_id", "timestamp"])
    history = drop_stuck_values(history)
    history["free"] = history["free"].astype("Int64")
    history["total"] = history["total"].round().astype("Int64")  # whole numbers, empty if unknown
    history = history.sort_values(["timestamp", "garage_id"]).reset_index(drop=True)
    return history[COLUMNS]


def drop_stuck_values(history: pd.DataFrame, max_values: int = STUCK_VALUES) -> pd.DataFrame:
    """Leave out values that stay exactly the same more than ``max_values`` times in a row.

    A garage in use changes its number every hour or two. A number that stays the
    same for days comes from a stuck sensor or a closed garage, and would teach
    the model a wrong pattern.

    Args:
        history: Table with ``garage_id``, ``timestamp`` and ``free``.
        max_values: Longest allowed run of equal values (default 72 hourly values = 3 days).

    Returns:
        The history without the stuck runs (rows of each garage sorted by time).
    """
    parts = []
    for garage_id, rows in history.groupby("garage_id"):
        rows = rows.sort_values("timestamp")
        values = list(rows["free"])
        keep = []  # True or False for every row, in the same order as "values"
        start = 0
        while start < len(values):
            # A run is a block of equal values in a row, e.g. 5 5 5 in 5 5 5 7 7.
            end = start + 1
            while end < len(values) and values[end] == values[start]:
                end = end + 1
            run_length = end - start
            for i in range(run_length):
                keep.append(run_length <= max_values)
            start = end  # the next run starts where this one ended
        parts.append(rows[keep])
    if not parts:
        return history
    return pd.concat(parts)


def save_csv(history: pd.DataFrame, path: Path) -> None:
    """Write the history to a CSV file. Timestamps keep their UTC offset, e.g. 2026-11-22T13:00:00+01:00.

    Args:
        history: Output of ``clean_history``.
        path: The CSV file to write (its folder is created if needed).
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    out = history.copy()
    out["timestamp"] = out["timestamp"].map(pd.Timestamp.isoformat)
    out.to_csv(path, index=False)


def print_summary(history: pd.DataFrame) -> None:
    """Print a short report: period, rows and the values per garage.

    Args:
        history: Output of ``clean_history``.
    """
    print("\n=== Summary ===")
    print(f"Garages: {history['garage_id'].nunique()}")
    if not history.empty:
        print(f"Period:  {history['timestamp'].min():%Y-%m-%d %H:%M} – {history['timestamp'].max():%Y-%m-%d %H:%M} "
              "(Zurich time)")
    print(f"Rows:    {len(history):,}")
    per_garage = history.groupby("garage_name")["free"].count().sort_values()
    for name, count in per_garage.items():
        print(f"  - {name}: {count:,} hourly values")


def main() -> None:
    """Download, clean, save and import the history of the Basel garages (command line).

    Raises:
        SystemExit: If ``--start`` is not before ``--end`` or the download failed.
    """
    parser = argparse.ArgumentParser(description="Download historical occupancy of Basel garages (Open Data Basel-Stadt).")
    parser.add_argument("--start", type=parse_day, help="first day YYYY-MM-DD (default: 12 months ago)")
    parser.add_argument("--end", type=parse_day, help="last day YYYY-MM-DD, inclusive (default: yesterday)")
    parser.add_argument("--no-db", action="store_true", help="do not import into the SQLite database")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    # The same default period as the Zurich download: the 12 months up to today 00:00 UTC.
    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    if args.end:
        end = args.end + timedelta(days=1)  # --end is inclusive
    else:
        end = today
    if args.start:
        start = args.start
    else:
        start = end - timedelta(days=DEFAULT_DAYS)
    if start >= end:
        raise SystemExit("--start must be before --end")

    print(f"Downloading the Basel history from {start:%Y-%m-%d} to {end:%Y-%m-%d} …")
    raw = fetch_history(start, end)
    if raw is None:
        raise SystemExit(f"Could not download {BASEL_HISTORY_URL} – try again later.")
    history = clean_history(raw)
    save_csv(history, BASEL_HISTORY_CSV_PATH)
    print(f"Saved {BASEL_HISTORY_CSV_PATH}")
    print_summary(history)
    print(f"Left out: {len(raw) - len(history):,} of {len(raw):,} rows "
          f"(missing, duplicate, or the same value more than {STUCK_VALUES} hours in a row)")
    if not args.no_db:
        print(f"Imported {import_into_db(history, DB_PATH):,} new rows into {DB_PATH}")


if __name__ == "__main__":
    main()
