"""SQLite storage for logged garage occupancy.

AI use: The following code was written with the help of Claude Code

Timestamps are stored as UTC ISO 8601 strings (``2026-11-20T12:41:21Z``), so
they sort and compare correctly as text. ``(garage_id, timestamp)`` is the
primary key: inserting a measurement twice (e.g. when the downloaded history
is imported again) is silently ignored.
"""

import math
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from src.config import DB_PATH

COLUMNS = ["timestamp", "garage_id", "free_spots", "capacity"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS occupancy (
    timestamp   TEXT    NOT NULL,  -- UTC, ISO 8601
    garage_id   TEXT    NOT NULL,
    free_spots  INTEGER NOT NULL,
    capacity    INTEGER,           -- NULL if unknown
    PRIMARY KEY (garage_id, timestamp)
);
-- Key/value metadata about the dataset, e.g. synthetic = "true".
CREATE TABLE IF NOT EXISTS dataset_info (
    key    TEXT PRIMARY KEY,
    value  TEXT NOT NULL
);
"""


def get_connection(db_path: Path = DB_PATH) -> sqlite3.Connection:
    """Open a connection to the SQLite database (creates the folder if needed).

    Args:
        db_path: The database file; default ``config.DB_PATH``.

    Returns:
        An open connection. The caller must close it.
    """
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(db_path)


def init_db(db_path: Path = DB_PATH) -> None:
    """Create the tables if they do not exist yet (safe to call repeatedly).

    Args:
        db_path: The database file; default ``config.DB_PATH``.
    """
    conn = get_connection(db_path)
    try:
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        conn.close()  # always close the file, even after an error


def insert_records(records, db_path: Path = DB_PATH) -> int:
    """Store occupancy measurements, skipping ones that already exist.

    Args:
        records: A list of dicts with at least ``timestamp`` (datetime or ISO
            string), ``garage_id``, ``free_spots`` and optionally ``capacity``,
            e.g. the output of ``cities.zurich.fetch_occupancy()``. Extra keys are ignored.
        db_path: The database file; default ``config.DB_PATH``.

    Returns:
        Number of newly inserted rows.
    """
    rows = []
    for record in records:
        rows.append((
            to_utc_iso(record["timestamp"]),
            str(record["garage_id"]),
            int(record["free_spots"]),
            _optional_int(record.get("capacity")),
        ))
    if not rows:
        return 0

    conn = get_connection(db_path)
    try:
        conn.executescript(SCHEMA)
        before = conn.total_changes
        # "OR IGNORE": a row that already exists (same garage and time) is skipped.
        conn.executemany(
            "INSERT OR IGNORE INTO occupancy (timestamp, garage_id, free_spots, capacity) VALUES (?, ?, ?, ?)",
            rows,
        )
        conn.commit()
        return conn.total_changes - before
    finally:
        conn.close()


def load_history(garage_id: str | None = None, since=None, db_path: Path = DB_PATH) -> pd.DataFrame:
    """Load occupancy history, sorted by garage and time.

    Args:
        garage_id: Only this garage (default: all).
        since: Only measurements at or after this time (datetime or ISO string).
            Datetimes without time zone are treated as UTC.
        db_path: The database file; default ``config.DB_PATH``.

    Returns:
        DataFrame with columns ``timestamp`` (datetime64, UTC), ``garage_id``,
        ``free_spots`` and ``capacity`` (whole numbers, may be missing).
    """
    query = "SELECT timestamp, garage_id, free_spots, capacity FROM occupancy"
    conditions = []
    params = []  # the values for the "?" in the query (safer than putting them into the text)
    if garage_id is not None:
        conditions.append("garage_id = ?")
        params.append(garage_id)
    if since is not None:
        conditions.append("timestamp >= ?")
        params.append(to_utc_iso(since))
    if conditions:
        query = query + " WHERE " + " AND ".join(conditions)
    query = query + " ORDER BY garage_id, timestamp"

    init_db(db_path)
    conn = get_connection(db_path)
    try:
        df = pd.read_sql_query(query, conn, params=params)
    finally:
        conn.close()
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    # "Int64" (capital I) is pandas' whole-number type that also allows missing values.
    df["free_spots"] = df["free_spots"].astype("Int64")
    df["capacity"] = df["capacity"].astype("Int64")
    return df


def set_dataset_info(info: dict, db_path: Path = DB_PATH) -> None:
    """Store metadata about the dataset (e.g. ``{"synthetic": "true"}``).

    Args:
        info: Key -> value; values are stored as text. Existing keys are overwritten.
        db_path: The database file; default ``config.DB_PATH``.
    """
    rows = []
    for key, value in info.items():
        rows.append((key, str(value)))
    conn = get_connection(db_path)
    try:
        conn.executescript(SCHEMA)
        conn.executemany("INSERT OR REPLACE INTO dataset_info (key, value) VALUES (?, ?)", rows)
        conn.commit()
    finally:
        conn.close()


def get_dataset_info(db_path: Path = DB_PATH) -> dict:
    """Read the dataset metadata.

    Args:
        db_path: The database file; default ``config.DB_PATH``.

    Returns:
        Key -> value (both text); an empty dict if there is none or the file does not exist.
    """
    if not Path(db_path).exists():
        return {}
    init_db(db_path)
    conn = get_connection(db_path)
    try:
        rows = conn.execute("SELECT key, value FROM dataset_info").fetchall()
    finally:
        conn.close()
    info = {}
    for key, value in rows:
        info[key] = value
    return info


def is_synthetic(db_path: Path = DB_PATH) -> bool:
    """Check whether the database was filled by the synthetic data generator.

    Args:
        db_path: The database file; default ``config.DB_PATH``.

    Returns:
        True for synthetic development data, False for real data or a missing file.
    """
    return get_dataset_info(db_path).get("synthetic") == "true"


def to_utc_iso(value) -> str:
    """Turn a datetime or ISO string into ``YYYY-MM-DDTHH:MM:SSZ`` (UTC).

    Args:
        value: A datetime or an ISO 8601 string; without time zone it counts as UTC.

    Returns:
        The time as UTC text, e.g. "2026-11-20T12:41:21Z".
    """
    if isinstance(value, str):
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))  # "Z" means UTC
    else:
        dt = value
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)  # no time zone: assume UTC
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _optional_int(value) -> int | None:
    """Convert to int; ``None``, empty text and NaN (e.g. from a CSV file) become ``None``."""
    if value is None or value == "":
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    return int(value)
