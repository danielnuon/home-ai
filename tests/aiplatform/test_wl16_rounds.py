"""Tests for Rounds.run in web_lookup (spec v2 section 17.1).

Uses synthetic callbacks only; never makes a network request or uses wall time.
"""

import json
from datetime import date
from unittest.mock import Mock

import pytest

from aiplatform.web_lookup import weather
from aiplatform.web_lookup.rounds import (
    DaemonRefused,
    Found,
    Rounds,
)


def _make_rounds(
    call_side_effect: list[dict],
    write_side_effect: list[str],
    reader_side_effect: list[str] | None = None,
) -> Rounds:
    """Build a Rounds instance whose callbacks record their calls."""
    call_mock = Mock(side_effect=call_side_effect)
    write_mock = Mock(side_effect=write_side_effect)
    reader_mock = Mock(side_effect=reader_side_effect or [])
    clock_mock = Mock(return_value=0.0)
    return Rounds(write=write_mock, reader=reader_mock, call=call_mock, clock=clock_mock)


class TestWeatherLookup:
    """A successful weather lookup with a valid forecast."""

    def test_successful_weather_lookup(self) -> None:
        """A weather request returns Found with forecast, settled True, searched and urls."""
        forecast = {
            "place": "Testville",
            "now": {"sky": "clear sky"},
            "days": [
                {"sky": "clear sky"},
                {"sky": "partly cloudy"},
            ],
        }
        call_side_effect = [
            {"ok": True, "forecast": forecast},
        ]
        write_side_effect = [
            json.dumps({"kind": "weather", "place": "", "days": 2}),
        ]
        rounds = _make_rounds(call_side_effect, write_side_effect)
        result = rounds.run(["tree question"], [], date(2026, 1, 1))

        expected = Found(
            searched=("weather in Testville",),
            forecast=forecast,
            settled=True,
            urls=(weather.SOURCE_URL,),
        )
        assert result == expected
        assert rounds.call.call_count == 1
        assert rounds.write.call_count == 1
        assert rounds.reader.call_count == 0

        call_args = rounds.call.call_args[0][0]
        assert call_args["op"] == "weather"
        assert call_args["place"] == ""
        assert call_args["days"] == 2


class TestDaemonRefusedWeather:
    """DaemonRefused when the daemon returns an invalid weather response."""

    def test_refused_when_ok_is_false(self) -> None:
        """An ok=False response raises DaemonRefused with blank code."""
        call_side_effect = [
            {"ok": False},
        ]
        write_side_effect = [
            json.dumps({"kind": "weather", "place": "", "days": 2}),
        ]
        rounds = _make_rounds(call_side_effect, write_side_effect)
        with pytest.raises(DaemonRefused) as exc_info:
            rounds.run(["tree question"], [], date(2026, 1, 1))
        assert exc_info.value.code == ""

    def test_refused_when_no_forecast_key(self) -> None:
        """A response without a forecast key raises DaemonRefused with blank code."""
        call_side_effect = [
            {"ok": True, "other": "data"},
        ]
        write_side_effect = [
            json.dumps({"kind": "weather", "place": "", "days": 2}),
        ]
        rounds = _make_rounds(call_side_effect, write_side_effect)
        with pytest.raises(DaemonRefused) as exc_info:
            rounds.run(["tree question"], [], date(2026, 1, 1))
        assert exc_info.value.code == ""

    def test_refused_when_forecast_is_not_dict(self) -> None:
        """A forecast that is not a dict raises DaemonRefused with blank code."""
        call_side_effect = [
            {"ok": True, "forecast": "not a dict"},
        ]
        write_side_effect = [
            json.dumps({"kind": "weather", "place": "", "days": 2}),
        ]
        rounds = _make_rounds(call_side_effect, write_side_effect)
        with pytest.raises(DaemonRefused) as exc_info:
            rounds.run(["tree question"], [], date(2026, 1, 1))
        assert exc_info.value.code == ""

    def test_refused_when_forecast_missing_place(self) -> None:
        """A forecast dict without a place key raises DaemonRefused with blank code."""
        forecast = {
            "now": {"sky": "clear sky"},
            "days": [{"sky": "clear sky"}, {"sky": "partly cloudy"}],
        }
        call_side_effect = [
            {"ok": True, "forecast": forecast},
        ]
        write_side_effect = [
            json.dumps({"kind": "weather", "place": "", "days": 2}),
        ]
        rounds = _make_rounds(call_side_effect, write_side_effect)
        with pytest.raises(DaemonRefused) as exc_info:
            rounds.run(["tree question"], [], date(2026, 1, 1))
        assert exc_info.value.code == ""
