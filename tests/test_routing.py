import pytest

from src import config
from src.data import routing
from src.models import Location

HB = (47.3779, 8.5403)
PARADEPLATZ = (47.3697, 8.5389)


@pytest.fixture(autouse=True)
def _empty_routes_cache():
    """Every test starts without remembered routes."""
    routing._ROUTES_CACHE.clear()


def test_haversine_distance_is_plausible() -> None:
    # Zürich HB -> Paradeplatz is roughly 0.9 km in a straight line.
    assert routing.haversine_km(HB, PARADEPLATZ) == pytest.approx(0.92, abs=0.05)
    assert routing.haversine_km(HB, HB) == 0


def test_drive_time_formula() -> None:
    expected = routing.haversine_km(HB, PARADEPLATZ) * 1.4 / 25 * 60
    assert routing.get_drive_time(HB, PARADEPLATZ) == pytest.approx(expected)
    assert routing.get_drive_time(HB, HB) == 0
    assert routing.is_estimate()  # the tests run without an API key


def test_accepts_location_and_tuple() -> None:
    assert routing.get_drive_time(Location(*HB), Location(*PARADEPLATZ)) == pytest.approx(
        routing.get_drive_time(HB, PARADEPLATZ)
    )


# --- OpenRouteService (AI citation: tests written with an AI coding assistant on 2026-12-02) ---

@pytest.fixture
def fake_ors(monkeypatch: pytest.MonkeyPatch) -> list[dict]:
    """Set an API key and replace the HTTP call with a fake ORS answer.

    Returns the list of sent requests.
    """
    sent = []

    def fake_post(url, body, headers=None):
        sent.append({"url": url, "body": body, "headers": headers})
        n = len(body["destinations"])
        # 2 km and 300 s per destination; the last destination has no route (None).
        return {"distances": [[2.0] * (n - 1) + [None]], "durations": [[300.0] * (n - 1) + [None]]}

    monkeypatch.setattr(config, "ROUTING_API_KEY", "test-key")
    monkeypatch.setattr(routing, "post_json", fake_post)
    return sent


def test_ors_asks_all_garages_in_one_request(fake_ors: list[dict]) -> None:
    garages = [PARADEPLATZ, (47.38, 8.53), (47.39, 8.52)]
    drives = routing.get_drives(HB, garages)
    assert len(fake_ors) == 1  # one request, not one per garage
    body = fake_ors[0]["body"]
    assert body["locations"][0] == [HB[1], HB[0]]  # ORS wants [lon, lat]
    assert body["sources"] == [0] and body["destinations"] == [1, 2, 3]
    assert fake_ors[0]["headers"] == {"Authorization": "test-key"}
    assert drives[:2] == [(2.0, 5.0), (2.0, 5.0)]  # 300 seconds = 5 minutes
    # No route to the last garage: estimated instead.
    assert drives[2] == routing.estimate_drive(HB, garages[2])
    routing.get_drives(HB, garages)
    assert len(fake_ors) == 1  # the same question again comes from the cache
    assert not routing.is_estimate()


def test_ors_failure_falls_back_to_the_estimate(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "ROUTING_API_KEY", "test-key")

    def api_down(url, body, headers=None):
        return None

    monkeypatch.setattr(routing, "post_json", api_down)
    assert routing.get_drives(HB, [PARADEPLATZ]) == [routing.estimate_drive(HB, PARADEPLATZ)]
    assert routing.get_drive_time(HB, PARADEPLATZ) == pytest.approx(routing.estimate_drive(HB, PARADEPLATZ)[1])
