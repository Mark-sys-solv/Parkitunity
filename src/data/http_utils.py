"""Shared HTTP helpers: GET and POST requests that return JSON or text, and a small cache.

AI use: ``get_text`` was written with Claude Code (Anthropic) on 2026-12-03,
``post_json`` and ``TimedCache`` with Claude Opus 5.5 on 2026-12-02
Comment: to simplify the API request in each file get_json was written with
the help of Claude Code as well

All external API calls go through these functions (except the address search in
``geocoding.py``, which has its own rate limit), so timeouts, retries and error
messages are handled in one place. They never crash on network or API errors:
the caller gets ``None`` and decides what to do instead.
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

    Returns:
        The decoded JSON (usually a dict), or ``None`` if every attempt failed.
    """
    return _get(url, params, timeout, retries, backoff_s, as_json=True)


def get_text(url: str, params: dict | None = None, timeout: float = REQUEST_TIMEOUT_S,
             retries: int = 1, backoff_s: float = 1.0) -> str | None:
    """GET ``url`` and return the answer as text (e.g. XML), or ``None`` on failure.

    AI citation: written with Claude Code (Anthropic) on 2026-12-03, for XML
    services such as the WFS of Winterthur. Same arguments and retries as
    ``get_json``; an empty answer counts as a failure.

    Args:
        url: Address of the service.
        params: Query parameters.
        timeout: Seconds to wait for an answer, per attempt.
        retries: How many more attempts after the first one.
        backoff_s: Waiting time before the next attempt (grows with every attempt).

    Returns:
        The answer as text, or ``None`` if every attempt failed.
    """
    return _get(url, params, timeout, retries, backoff_s, as_json=False)


def _get(url: str, params: dict | None, timeout: float, retries: int, backoff_s: float, as_json: bool):
    """The common part of ``get_json`` and ``get_text`` (see there for the arguments).

    Returns:
        The JSON (``as_json=True``) or the text of the answer, or ``None`` on failure.
    """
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
            _sleep(backoff_s * attempt)  # wait a little longer after every failed attempt (1 s, 2 s, ...)
    logger.error("Giving up on GET %s", url)
    return None


def post_json(url: str, body: dict, headers: dict | None = None, timeout: float = REQUEST_TIMEOUT_S):
    """POST ``body`` as JSON to ``url`` and return the decoded answer, or ``None`` on failure.

    AI citation: written with Claude Opus 5.5 on 2026-12-02.

    Only one attempt: it is used for the routing API, whose free plan allows few
    requests per minute, and without an answer the app simply estimates.

    Args:
        url: Address of the API.
        body: The request body; sent as JSON.
        headers: Extra headers, e.g. the API key; our User-Agent is always added.
        timeout: Seconds to wait for an answer.

    Returns:
        The decoded JSON answer, or ``None`` if the request failed.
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

    AI citation: written with Claude Opus 5.5 on 2026-12-02 (replaces an
    older, more complicated cache decorator).

    Usage::

        CACHE = TimedCache(seconds=60)
        result = CACHE.get(key)
        if result is None:
            result = ask_the_api()
            CACHE.put(key, result)

    Empty results (``None``, ``[]``) are usually not stored, so that a failed
    API call is tried again next time. ``registry.load_city`` stores an empty
    table on purpose: a failing city API is then asked at most once per cache period.

    Attributes:
        seconds: How long an entry stays valid.
        saved: Key -> (time when it was saved, value).
    """

    def __init__(self, seconds: float) -> None:
        """Create an empty cache.

        Args:
            seconds: How long an entry stays valid.
        """
        self.seconds = seconds
        self.saved = {}  # key -> (time when it was saved, value)

    def get(self, key):
        """Look up a saved value.

        Args:
            key: Any hashable value, e.g. a tuple of the request parameters.

        Returns:
            The saved value, or ``None`` if there is none or it is too old.
        """
        if key not in self.saved:
            return None
        saved_at, value = self.saved[key]
        if _now() - saved_at >= self.seconds:
            del self.saved[key]  # too old: forget it
            return None
        return value

    def put(self, key, value) -> None:
        """Save ``value`` under ``key``, together with the current time.

        Args:
            key: Any hashable value.
            value: The result to remember.
        """
        self.saved[key] = (_now(), value)

    def clear(self) -> None:
        """Forget everything (used by the tests)."""
        self.saved = {}
