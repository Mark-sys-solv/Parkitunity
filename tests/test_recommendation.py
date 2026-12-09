"""Tests for the comparison car / public transport (transit is mocked)."""

from datetime import datetime, timedelta

import pytest

from src import config
from src.data import transit_api
from src.models import CarOption, Location, TransitOption
from src.recommendation.mode_compare import (
    NO_TRANSIT,
    car_option,
    compare_modes,
    decide,
    savings,
    transit_option,
)
from src.ui.backend import TZ
from src.ui.mode_cards import (
    car_time_text,
    footnote,
    leave_text,
    savings_items,
    short_place,
    transfers_text,
    transit_time_text,
)

DEPARTURE = datetime(2026, 11, 24, 14, 0, tzinfo=TZ)
DEST = Location(47.3697, 8.5391, "Paradeplatz")
ORIGIN = Location(47.4115, 8.5441, "Oerlikon")
# Rank 1 of the ranking.
BEST = {"garage_id": "near", "drive_min": 15.4, "drive_km": 5.0, "walk_min": 4, "price_per_hour": 4.0, "free_at_arrival": 80}


def _car(minutes: int, chf: float) -> CarOption:
    """An invented car option."""
    return CarOption(available=True, total_min=minutes, cost_chf=chf, garage=BEST)


def _transit(minutes: int) -> TransitOption:
    """An invented public transport option."""
    return TransitOption(available=True, total_min=minutes, wait_min=0, transfers=1)


# --- options -----------------------------------------------------------------------


def test_car_time_and_costs() -> None:
    car = car_option(BEST, parking_hours=3)
    assert car["total_min"] == 19  # 15.4 + 4
    assert car["cost_chf"] == 4.0 * 3  # only parking: hourly rate x hours, no km costs
    assert car["garage"] is BEST


def test_car_unknown_price_and_no_garage() -> None:
    unknown = car_option({**BEST, "price_per_hour": float("nan")}, 2)
    assert unknown["cost_chf"] == 2 * config.ASSUMED_RATE_IF_UNKNOWN_CHF_PER_H
    assert car_option(None, 2)["available"] is False


def test_transit_time_includes_waiting(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake(origin, destination, departure, arrive_by=False):
        start = departure + timedelta(minutes=10)
        return {"duration_min": 12, "transfers": 1, "departure": start, "arrival": start + timedelta(minutes=12), "sections": []}

    monkeypatch.setattr(transit_api, "get_transit_options", fake)
    option = transit_option(ORIGIN, DEST, DEPARTURE)
    assert (option["wait_min"], option["total_min"], option["transfers"]) == (10, 22, 1)
    assert "cost_chf" not in option  # the app has no ticket prices


def test_transit_time_with_arrival_time_includes_the_buffer(monkeypatch: pytest.MonkeyPatch) -> None:
    asked = []

    def fake(origin, destination, when, arrive_by=False):
        asked.append(arrive_by)
        # Leaves 30 minutes before the wanted arrival and arrives 8 minutes early.
        return {"duration_min": 22, "transfers": 0, "departure": when - timedelta(minutes=30),
                "arrival": when - timedelta(minutes=8), "sections": []}

    monkeypatch.setattr(transit_api, "get_transit_options", fake)
    option = transit_option(ORIGIN, DEST, DEPARTURE, arrive_by=True)
    assert asked == [True]
    assert (option["wait_min"], option["total_min"]) == (8, 30)  # 22 min ride + 8 min buffer


def test_transit_api_down() -> None:
    assert transit_option(ORIGIN, DEST, DEPARTURE) == NO_TRANSIT  # network is blocked in tests


# --- decision ----------------------------------------------------------------------


def test_the_faster_option_wins() -> None:
    assert decide(_car(20, 50.0), _transit(22)) == "car"  # the car costs are not compared
    assert decide(_car(20, 2.0), _transit(19)) == "transit"


def test_ties_and_missing_data_have_no_winner() -> None:
    assert decide(_car(20, 5.0), _transit(20)) is None
    assert decide(_car(20, 5.0), NO_TRANSIT) is None
    assert decide(car_option(None, 2), _transit(20)) is None


# --- savings -----------------------------------------------------------------------


def test_savings_of_the_winner() -> None:
    saved = savings({"car": _car(20, 11.35), "transit": _transit(14), "recommendation": "transit"})
    assert saved == {"minutes": 6, "percent": 30}  # 6 / 20
    assert savings_items(saved) == [("6 min", "Time saved"), ("30 %", "Shorter travel time")]
    by_car = savings(compare_modes(BEST, _transit(30), 2))  # the car needs 19 min
    assert by_car == {"minutes": 11, "percent": 37}  # 11 / 30


def test_no_savings_without_recommendation() -> None:
    assert savings(compare_modes(BEST, NO_TRANSIT, 2)) is None


# --- texts -------------------------------------------------------------------------


def test_texts(monkeypatch: pytest.MonkeyPatch) -> None:
    assert [transfers_text(n) for n in (0, 1, 2)] == ["Direct", "1 change", "2 changes"]
    assert short_place("Bahnhof Oerlikon, Zürich") == "Bahnhof Oerlikon"
    assert short_place("47.39, 8.515") == "47.39, 8.515"
    assert "parking time of 2.5 hours" in footnote(2.5) and "first-hour price" in footnote(2.5)
    assert "placeholder" not in footnote(2)  # the prices are real now (data/garage_prices.csv)
    monkeypatch.setattr(config, "ASSUMED_RATE_IF_UNKNOWN_CHF_PER_H", 6.0)
    assert "CHF 6.00/h if no price is known" in footnote(2)
    assert "Parking costs" in footnote(2) and "there and back" not in footnote(2)


def test_time_breakdown_texts_add_up() -> None:
    car = {"available": True, "total_min": 20, "cost_chf": 10.0, "garage": {"walk_min": 4}}
    assert car_time_text(car, estimated=True) == "16 min drive + 4 min walk · estimated, without traffic"
    assert car_time_text(car, estimated=False).endswith("without live traffic")
    transit = {"available": True, "total_min": 22, "wait_min": 4, "transfers": 1}
    assert transit_time_text(transit) == "18 min ride + 4 min wait"
    assert transit_time_text(transit | {"wait_min": 0}) == "Leaves right away"
    assert "Google Maps calculates from now" in footnote(2)


def test_texts_for_an_arrival_time() -> None:
    transit = {"available": True, "total_min": 22, "wait_min": 4, "transfers": 1}
    assert transit_time_text(transit, arrive_by=True) == "18 min ride + 4 min buffer"
    assert transit_time_text(transit | {"wait_min": 0}, arrive_by=True) == "Arrives just in time"
    assert leave_text(DEPARTURE, 22) == "Leave at 13:38"  # 22 minutes before 14:00
    assert "buffer until your arrival time" in footnote(2, arrive_by=True)
    assert "waiting from your departure time" in footnote(2)
