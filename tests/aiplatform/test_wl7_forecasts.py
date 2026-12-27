"""Synthetic tests for src/aiplatform/web_lookup/service.py - weather flows."""

from datetime import date

import pytest

from aiplatform.web_lookup.service import MESSAGES, LookupService
from aiplatform.web_lookup.transport import FetchError
from aiplatform.web_lookup.weather import (
    FORECAST_HOST,
    GEOCODING_HOST,
    Place,
    parse_forecast,
    place_path,
)

CALLERS = frozenset({71})
TODAY = date(2026, 12, 24)

SAMPLE_GEOCODER = {
    "results": [
        {
            "name": "Springfield",
            "latitude": 39.80172,
            "longitude": -89.64371,
            "country_code": "US",
            "country": "United States",
            "admin1": "Illinois",
        }
    ]
}

SAMPLE_FORECAST = {
    "current": {
        "time": "2026-12-24T09:00",
        "interval": 900,
        "temperature_2m": 41.6,
        "apparent_temperature": 35.2,
        "weather_code": 3,
        "wind_speed_10m": 9.4,
    },
    "daily": {
        "time": ["2026-12-24", "2026-12-25"],
        "weather_code": [61, 0],
        "temperature_2m_max": [44.1, 47.9],
        "temperature_2m_min": [30.6, 28.2],
        "precipitation_probability_max": [80, None],
    },
}


class RecordingAudit:
    """An audit sink that keeps what it was given."""

    def __init__(self) -> None:
        """Start empty."""
        self.events: list[dict[str, object]] = []

    def emit(self, event: dict[str, object]) -> bool:
        """Keep the event and return True."""
        self.events.append(event)
        return True


def make_service(
    fetch: callable,
    audit: RecordingAudit | None = None,
    home_place: str = "",
    search_on: bool = True,
    town_in_searches: bool = False,
) -> LookupService:
    """Build a LookupService with injected fetch and audit."""
    if audit is None:
        audit = RecordingAudit()
    return LookupService(
        fetch=fetch,
        audit=audit,
        callers=CALLERS,
        today=lambda: TODAY,
        home_place=home_place,
        search_on=search_on,
        town_in_searches=town_in_searches,
    )


def test_forbidden_uid() -> None:
    """A uid not in callers gets forbidden."""
    audit = RecordingAudit()
    svc = make_service(fetch=lambda *a, **k: None, audit=audit)
    result = svc.handle(999, {"op": "weather", "place": "Springfield", "days": 1})
    assert result == {"ok": False, "error": "forbidden", "message": MESSAGES["forbidden"]}
    assert len(audit.events) == 1
    evt = audit.events[0]
    assert evt == {"event": "web.lookup", "op": "other", "result": "forbidden"}


def test_weather_with_geocoder_and_forecast() -> None:
    """Explicit place triggers geocoder then forecast calls."""
    calls: list[tuple[str, str]] = []

    def fake_fetch(host: str, path: str, *, body=None, headers=None):
        calls.append((host, path))
        if host == GEOCODING_HOST:
            return SAMPLE_GEOCODER
        return SAMPLE_FORECAST

    audit = RecordingAudit()
    svc = make_service(fetch=fake_fetch, audit=audit)
    request = {"op": "weather", "place": "Springfield", "days": 1}
    result = svc.handle(71, request)

    assert result["ok"] is True
    assert len(audit.events) == 1
    evt = audit.events[0]
    assert evt == {"event": "web.lookup", "op": "weather", "result": "ok"}
    assert len(calls) == 2
    assert calls[0][0] == GEOCODING_HOST
    assert calls[0][1] == place_path("Springfield")
    assert calls[1][0] == FORECAST_HOST

    place = Place(
        name="Springfield, Illinois, United States",
        latitude=39.8,
        longitude=-89.64,
        fahrenheit=True,
    )
    expected = parse_forecast(SAMPLE_FORECAST, place, 1)
    assert result["forecast"] == expected


def test_weather_blank_place_uses_home_place() -> None:
    """A blank place uses the configured home_place fallback."""
    calls: list[tuple[str, str]] = []

    def fake_fetch(host: str, path: str, *, body=None, headers=None):
        calls.append((host, path))
        if host == GEOCODING_HOST:
            return SAMPLE_GEOCODER
        return SAMPLE_FORECAST

    audit = RecordingAudit()
    svc = make_service(fetch=fake_fetch, audit=audit, home_place="Springfield")
    request = {"op": "weather", "place": "", "days": 1}
    result = svc.handle(71, request)

    assert result["ok"] is True
    assert len(calls) == 2
    assert calls[0][0] == GEOCODING_HOST
    assert calls[0][1] == place_path("Springfield")


def test_weather_when_search_off() -> None:
    """A weather request when search is switched off is refused."""
    audit = RecordingAudit()
    svc = make_service(fetch=lambda *a, **k: None, audit=audit, search_on=False)
    result = svc.handle(71, {"op": "weather", "place": "Springfield", "days": 1})
    assert result == {"ok": False, "error": "off", "message": MESSAGES["off"]}
    assert len(audit.events) == 1
    evt = audit.events[0]
    assert evt == {"event": "web.lookup", "op": "weather", "result": "off"}


def test_weather_no_place_no_home() -> None:
    """No place and no home_place returns no_place."""
    audit = RecordingAudit()
    svc = make_service(fetch=lambda *a, **k: None, audit=audit, home_place="")
    result = svc.handle(71, {"op": "weather", "place": "", "days": 1})
    assert result == {"ok": False, "error": "no_place", "message": MESSAGES["no_place"]}
    assert len(audit.events) == 1


def test_unknown_place_returns_unknown_place() -> None:
    """A town the geocoder does not know returns unknown_place."""
    calls: list[tuple[str, str]] = []

    def fake_fetch(host: str, path: str, *, body=None, headers=None):
        calls.append((host, path))
        return {"results": []}

    audit = RecordingAudit()
    svc = make_service(fetch=fake_fetch, audit=audit)
    result = svc.handle(71, {"op": "weather", "place": "Nowhere", "days": 1})
    assert result == {
        "ok": False,
        "error": "unknown_place",
        "message": MESSAGES["unknown_place"],
    }
    assert len(audit.events) == 1
    evt = audit.events[0]
    assert evt == {"event": "web.lookup", "op": "weather", "result": "unknown_place"}


def test_invalid_geocoder_shape_returns_unreachable() -> None:
    """An invalid geocoder response shape returns unreachable."""
    calls: list[tuple[str, str]] = []

    def fake_fetch(host: str, path: str, *, body=None, headers=None):
        calls.append((host, path))
        return "not a dict"

    audit = RecordingAudit()
    svc = make_service(fetch=fake_fetch, audit=audit)
    result = svc.handle(71, {"op": "weather", "place": "Springfield", "days": 1})
    assert result == {
        "ok": False,
        "error": "unreachable",
        "message": MESSAGES["unreachable"],
    }
    assert len(audit.events) == 1


@pytest.mark.parametrize("status", [429, 432, 433])
def test_busy_status_produces_busy(status: int) -> None:
    """FetchError with status 429, 432 or 433 produces busy."""
    marker = "fake marker"

    def fake_fetch(host: str, path: str, *, body=None, headers=None):
        raise FetchError(marker, status)

    audit = RecordingAudit()
    svc = make_service(fetch=fake_fetch, audit=audit)
    result = svc.handle(71, {"op": "weather", "place": "Springfield", "days": 1})
    assert result == {"ok": False, "error": "busy", "message": MESSAGES["busy"]}
    assert len(audit.events) == 1
    evt = audit.events[0]
    assert evt == {"event": "web.lookup", "op": "weather", "result": "busy"}
    assert marker not in str(result)
    assert "Springfield" not in str(result)


@pytest.mark.parametrize("status", [500, 0])
def test_unreachable_status_produces_unreachable(status: int) -> None:
    """FetchError with status 500 or 0 produces unreachable."""
    marker = "fake marker"

    def fake_fetch(host: str, path: str, *, body=None, headers=None):
        raise FetchError(marker, status)

    audit = RecordingAudit()
    svc = make_service(fetch=fake_fetch, audit=audit)
    result = svc.handle(71, {"op": "weather", "place": "Springfield", "days": 1})
    assert result == {
        "ok": False,
        "error": "unreachable",
        "message": MESSAGES["unreachable"],
    }
    assert len(audit.events) == 1
    evt = audit.events[0]
    assert evt == {"event": "web.lookup", "op": "weather", "result": "unreachable"}
    assert marker not in str(result)
    assert "Springfield" not in str(result)


def test_bad_request_missing_days() -> None:
    """Missing days key returns bad_request."""
    audit = RecordingAudit()
    svc = make_service(fetch=lambda *a, **k: None, audit=audit)
    result = svc.handle(71, {"op": "weather", "place": "Springfield"})
    assert result == {
        "ok": False,
        "error": "bad_request",
        "message": MESSAGES["bad_request"],
    }
    assert len(audit.events) == 1


def test_weather_op_with_search_off() -> None:
    """A weather request when search is off is refused with off."""
    audit = RecordingAudit()
    svc = make_service(fetch=lambda *a, **k: None, audit=audit, search_on=False)
    result = svc.handle(71, {"op": "weather", "place": "Springfield", "days": 1})
    assert result == {"ok": False, "error": "off", "message": MESSAGES["off"]}
    assert len(audit.events) == 1
    evt = audit.events[0]
    assert evt == {"event": "web.lookup", "op": "weather", "result": "off"}
