"""Tests for five missing web_lookup gaps (task wl18t)."""

import pytest

from aiplatform.web_lookup import transport
from aiplatform.web_lookup.weather import (
    Place,
    WeatherError,
    forecast_path,
    parse_forecast,
)

PLACE = Place("Testville", 40.0, -74.0, False)

ONE_DAY = {
    "current": {
        "temperature_2m": 20.0,
        "apparent_temperature": 18.0,
        "weather_code": 0,
        "wind_speed_10m": 14.0,
    },
    "daily": {
        "time": ["2026-12-24"],
        "weather_code": [0],
        "temperature_2m_max": [22.0],
        "temperature_2m_min": [12.0],
        "precipitation_probability_max": [30],
    },
}


def test_current_weather_code_10_pow_400_gives_unknown_sky():
    """10**400 as the current weather_code gives ["now"]["sky"] == "unknown"."""
    data = {
        "current": {
            "temperature_2m": 20.0,
            "apparent_temperature": 18.0,
            "weather_code": 10**400,
            "wind_speed_10m": 14.0,
        },
        "daily": {
            "time": ["2026-12-24"],
            "weather_code": [0],
            "temperature_2m_max": [22.0],
            "temperature_2m_min": [12.0],
            "precipitation_probability_max": [30],
        },
    }
    result = parse_forecast(data, PLACE, 1)
    assert result["now"]["sky"] == "unknown"


def test_daily_weather_code_10_pow_400_gives_unknown_sky():
    """10**400 as the daily code gives ["days"][0]["sky"] == "unknown"."""
    data = {
        "current": {
            "temperature_2m": 20.0,
            "apparent_temperature": 18.0,
            "weather_code": 0,
            "wind_speed_10m": 14.0,
        },
        "daily": {
            "time": ["2026-12-24"],
            "weather_code": [10**400],
            "temperature_2m_max": [22.0],
            "temperature_2m_min": [12.0],
            "precipitation_probability_max": [30],
        },
    }
    result = parse_forecast(data, PLACE, 1)
    assert result["days"][0]["sky"] == "unknown"


def test_current_replaced_by_list_raises_weather_error():
    """current" replaced by [] raises WeatherError with match=r"^unexpected answer$"."""
    data = {
        "current": [],
        "daily": ONE_DAY["daily"],
    }
    with pytest.raises(WeatherError, match=r"^unexpected answer$"):
        parse_forecast(data, PLACE, 1)


def test_current_replaced_by_int_raises_weather_error():
    """current" replaced by [1] raises WeatherError with match=r"^unexpected answer$"."""
    data = {
        "current": [1],
        "daily": ONE_DAY["daily"],
    }
    with pytest.raises(WeatherError, match=r"^unexpected answer$"):
        parse_forecast(data, PLACE, 1)


def test_daily_replaced_by_list_raises_weather_error():
    """daily" replaced by [] raises WeatherError with match=r"^unexpected answer$"."""
    data = {
        "current": ONE_DAY["current"],
        "daily": [],
    }
    with pytest.raises(WeatherError, match=r"^unexpected answer$"):
        parse_forecast(data, PLACE, 1)


def test_daily_replaced_by_int_raises_weather_error():
    """daily" replaced by [1] raises WeatherError with match=r"^unexpected answer$"."""
    data = {
        "current": ONE_DAY["current"],
        "daily": [1],
    }
    with pytest.raises(WeatherError, match=r"^unexpected answer$"):
        parse_forecast(data, PLACE, 1)


def test_forecast_path():
    """forecast_path(PLACE, 3) equals the expected full path string."""
    expected = (
        "/v1/forecast?latitude=40.0&longitude=-74.0&current=temperature_2m,"
        "apparent_temperature,weather_code,wind_speed_10m&daily=weather_code,"
        "temperature_2m_max,temperature_2m_min,precipitation_probability_max"
        "&temperature_unit=celsius&wind_speed_unit=kmh&timezone=auto"
        "&forecast_days=3"
    )
    assert forecast_path(PLACE, 3) == expected


def test_timeout_on_500_response(monkeypatch):
    """getresponse sets clock[0]=21.0 and returns status 500, raising FetchError with 'the site took too long' and status 0."""
    clock = [0.0]
    close_count = [0]
    ops: list[str] = []

    def mock_monotonic() -> float:
        return clock[0]

    def mock_call(control: str, msg: dict) -> dict:
        ops.append(msg.get("op"))
        return {"ok": True, "token": "made-up"}

    class MockHTTPSConnection:
        def __init__(self, *args, **kwargs):
            pass

        def set_tunnel(self, *args, **kwargs):
            pass

        def request(self, *args, **kwargs):
            pass

        def close(self):
            close_count[0] += 1

        def getresponse(self):
            clock[0] = 21.0
            resp = type("Resp", (), {"status": 500})()
            return resp

    monkeypatch.setattr(transport.time, "monotonic", mock_monotonic)
    monkeypatch.setattr(transport.ipc, "call", mock_call)
    monkeypatch.setattr(transport.http.client, "HTTPSConnection", MockHTTPSConnection)

    with pytest.raises(transport.FetchError) as exc_info:
        transport.ProxyFetch()("site.example", "/")
    assert exc_info.value.args[0] == "the site took too long"
    assert exc_info.value.status == 0

    assert ops == ["issue", "revoke"]

    assert close_count[0] == 1


def test_close_was_called_once(monkeypatch):
    """After ProxyFetch call, close was called once."""
    clock = [0.0]
    close_count = [0]

    def mock_monotonic() -> float:
        return clock[0]

    class MockHTTPSConnection:
        def __init__(self, *args, **kwargs):
            pass

        def set_tunnel(self, *args, **kwargs):
            pass

        def request(self, *args, **kwargs):
            pass

        def close(self):
            close_count[0] += 1

        def getresponse(self):
            clock[0] = 21.0
            resp = type("Resp", (), {"status": 500})()
            return resp

    monkeypatch.setattr(transport.time, "monotonic", mock_monotonic)
    monkeypatch.setattr(transport.ipc, "call", lambda *a, **k: {"ok": True, "token": "made-up"})
    monkeypatch.setattr(transport.http.client, "HTTPSConnection", MockHTTPSConnection)

    with pytest.raises(transport.FetchError):
        transport.ProxyFetch()("site.example", "/")

    assert close_count[0] == 1
