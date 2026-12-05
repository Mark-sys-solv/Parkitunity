"""Shared HTTP helpers: GET and POST requests that return JSON, and a small cache.

All external API calls go through these functions, so timeouts, retries and
error messages are handled in one place. They never crash on network or API
errors: the caller gets ``None`` and decides what to do instead.
"""

import logging
import time

import requests

from src.config import REQUEST_TIMEOUT_S, USER_AGENT

logger = logging.getLogger(__name__)


def _now() -> float:
    """Seconds since some fixed point (a separate function, so tests can fake the time)."""
    return time.monotonic()


def _sleep(seconds: float) -> None:
    """Wait between retries (a separate function, so tests can skip the waiting)."""
    time.sleep(seconds)


def get_json(url: str, params: dict | None = None, timeout: float = REQUEST_TIMEOUT_S,
             retries: int = 1, backoff_s: float = 1.0):
    """GET ``url`` and return the decoded JSON answer, or ``None`` on failure.

    Tries again after timeouts, connection errors, server errors (5xx) and
    invalid or empty JSON (ParkenDD sometimes answers with an empty body).
    Client errors (4xx) are not repeated, because the same request will fail again.

    Args:
        url: Address of the API.
        params: Query parameters, e.g. ``{"from": "Zürich HB"}``.
        timeout: Seconds to wait for an answer, per attempt.
        retries: How many more attempts after the first one.
        backoff_s: Waiting time before the next attempt (grows with every attempt).
    """
    return _get(url, params, timeout, retries, backoff_s, as_json=True)


def get_text(url: str, params: dict | None = None, timeout: float = REQUEST_TIMEOUT_S,
             retries: int = 1, backoff_s: float = 1.0) -> str | None:
    """GET ``url`` and return the answer as text (e.g. XML), or ``None`` on failure.

    AI citation: written with Claude Code (Anthropic) on 2026-12-03, for XML
    services such as the WFS of Winterthur. Same arguments and retries as
    ``get_json``; an empty answer counts as a failure.
    """
    return _get(url, params, timeout, retries, backoff_s, as_json=False)


def _get(url: str, params: dict | None, timeout: float, retries: int, backoff_s: float, as_json: bool):
    """The common part of ``get_json`` and ``get_text`` (see there)."""
    attempts = retries + 1
    for attempt in range(1, attempts + 1):
        try:
            response = requests.get(url, params=params, timeout=timeout, headers={"User-Agent": USER_AGENT})
            response.raise_for_status()  # raises an HTTPError for 4xx and 5xx answers
            if as_json:
                return response.json()
            # Without a charset in the Content-Type (e.g. Winterthur sends only "text/xml"),
            # requests would read the text as ISO-8859-1 and "Archhöfe" would become "ArchhÃ¶fe".
            # XML and JSON are UTF-8 unless the server says otherwise.
            if "charset" not in response.headers.get("Content-Type", "").lower():
                response.encoding = "utf-8"
            if not response.text.strip():
                raise ValueError("empty answer")
            return response.text
        except requests.HTTPError as error:
            status = None
            if error.response is not None:
                status = error.response.status_code
            logger.warning("GET %s failed with HTTP %s (attempt %d/%d)", url, status, attempt, attempts)
            if status is not None and status < 500:
                break  # client error: trying again does not help
        except (requests.RequestException, ValueError) as error:
            # ValueError means the answer was not valid JSON (or was empty).
            logger.warning("GET %s failed (attempt %d/%d): %s", url, attempt, attempts, error)
        if attempt < attempts:
            _sleep(backoff_s * attempt)
    logger.error("Giving up on GET %s", url)
    return None


def post_json(url: str, body: dict, headers: dict | None = None, timeout: float = REQUEST_TIMEOUT_S):
    """POST ``body`` as JSON to ``url`` and return the decoded answer, or ``None`` on failure.

    AI citation: written with an AI coding assistant on 2026-12-02.

    Only one attempt: it is used for the routing API, whose free plan allows few
    requests per minute, and without an answer the app simply estimates.
    """
    all_headers = {"User-Agent": USER_AGENT}
    if headers is not None:
        all_headers.update(headers)
    try:
        response = requests.post(url, json=body, timeout=timeout, headers=all_headers)
        response.raise_for_status()
        return response.json()
    except requests.HTTPError as error:
        status = None
        if error.response is not None:
            status = error.response.status_code
        logger.warning("POST %s failed with HTTP %s", url, status)
    except (requests.RequestException, ValueError) as error:
        logger.warning("POST %s failed: %s", url, error)
    return None


class TimedCache:
    """Remembers results for a limited time, e.g. the answers of an API.

    AI citation: written with an AI coding assistant on 2026-12-02 (replaces an
    older, more complicated cache decorator).

    Usage::

        CACHE = TimedCache(seconds=60)
        result = CACHE.get(key)
        if result is None:
            result = ask_the_api()
            CACHE.put(key, result)

    Empty results (``None``, ``[]``) should not be stored, so that a failed
    API call is tried again next time.
    """

    def __init__(self, seconds: float) -> None:
        """Create an empty cache whose entries are valid for ``seconds``."""
        self.seconds = seconds
        self.saved = {}  # key -> (time when it was saved, value)

    def get(self, key):
        """The saved value for ``key``, or ``None`` if there is none or it is too old."""
        if key not in self.saved:
            return None
        saved_at, value = self.saved[key]
        if _now() - saved_at >= self.seconds:
            del self.saved[key]  # too old: forget it
            return None
        return value

    def put(self, key, value) -> None:
        """Save ``value`` under ``key``, together with the current time."""
        self.saved[key] = (_now(), value)

    def clear(self) -> None:
        """Forget everything (used by the tests)."""
        self.saved = {}
