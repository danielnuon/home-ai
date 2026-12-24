"""Tests for src/aiplatform/web_lookup/weather.py."""

from urllib.parse import parse_qs, urlparse

import pytest

from aiplatform.web_lookup.weather import (
    Place,
    WeatherError,
    forecast_path,
    parse_forecast,
    parse_place,
    place_path,
)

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


class TestPlacePath:
    """Tests for place_path."""

    def test_starts_with_v1_search(self) -> None:
        """The path starts with /v1/search?."""
        url = place_path("Paris, France")
        assert url.startswith("/v1/search?")

    def test_decodes_to_four_keys(self) -> None:
        """Decodes with parse_qs to the four keys and values."""
        url = place_path("Paris, France")
        parsed = urlparse(url)
        qs = parse_qs(parsed.query)
        assert set(qs.keys()) == {"name", "count", "language", "format"}
        assert qs["name"] == ["Paris, France"]
        assert qs["count"] == ["1"]
        assert qs["language"] == ["en"]
        assert qs["format"] == ["json"]


class TestParsePlace:
    """Tests for parse_place."""

    def test_full_result(self) -> None:
        """The sample geocoder answer gives the expected Place."""
        result = parse_place(SAMPLE_GEOCODER)
        assert result is not None
        assert result.name == "Springfield, Illinois, United States"
        assert result.latitude == 39.8
        assert result.longitude == -89.64
        assert result.fahrenheit is True

    def test_without_admin1(self) -> None:
        """Without admin1 the name omits the region."""
        data = {
            "results": [
                {
                    "name": "Berlin",
                    "latitude": 52.52,
                    "longitude": 13.405,
                    "country_code": "DE",
                    "country": "Germany",
                }
            ]
        }
        result = parse_place(data)
        assert result is not None
        assert result.name == "Berlin, Germany"
        assert result.fahrenheit is False

    def test_french_town_gives_false(self) -> None:
        """A French town has fahrenheit=False."""
        data = {
            "results": [
                {
                    "name": "Paris",
                    "latitude": 48.8566,
                    "longitude": 2.3522,
                    "country_code": "FR",
                    "country": "France",
                    "admin1": "Ile-de-France",
                }
            ]
        }
        result = parse_place(data)
        assert result is not None
        assert result.fahrenheit is False

    def test_empty_results_gives_none(self) -> None:
        """Empty results list returns None."""
        assert parse_place({"results": []}) is None

    def test_no_results_key_gives_none(self) -> None:
        """Missing results key returns None."""
        assert parse_place({}) is None

    def test_control_char_removed(self) -> None:
        """Control characters in the name are removed."""
        data = {
            "results": [
                {
                    "name": "Spring\x00field",
                    "latitude": 39.8,
                    "longitude": -89.64,
                    "country_code": "US",
                    "country": "United States",
                    "admin1": "Illinois",
                }
            ]
        }
        result = parse_place(data)
        assert result is not None
        assert "\x00" not in result.name

    def test_long_name_cut_to_80(self) -> None:
        """A long name is cut to MAX_NAME (80)."""
        long_name = "A" * 100
        data = {
            "results": [
                {
                    "name": long_name,
                    "latitude": 39.8,
                    "longitude": -89.64,
                    "country_code": "US",
                    "country": "United States",
                    "admin1": "Illinois",
                }
            ]
        }
        result = parse_place(data)
        assert result is not None
        assert len(result.name) == 80

    def test_refuses_list(self) -> None:
        """A list as data raises WeatherError."""
        with pytest.raises(WeatherError):
            parse_place([1, 2])

    def test_refuses_result_without_name(self) -> None:
        """A result without a name raises WeatherError."""
        data = {"results": [{"latitude": 1.0, "longitude": 2.0}]}
        with pytest.raises(WeatherError):
            parse_place(data)

    def test_refuses_latitude_91(self) -> None:
        """Latitude of 91 raises WeatherError."""
        data = {
            "results": [
                {
                    "name": "Test",
                    "latitude": 91,
                    "longitude": 0,
                }
            ]
        }
        with pytest.raises(WeatherError):
            parse_place(data)

    def test_refuses_bool_latitude(self) -> None:
        """A boolean latitude raises WeatherError."""
        data = {
            "results": [
                {
                    "name": "Test",
                    "latitude": True,
                    "longitude": 0,
                }
            ]
        }
        with pytest.raises(WeatherError):
            parse_place(data)

    def test_refuses_string_latitude(self) -> None:
        """A string latitude raises WeatherError."""
        data = {
            "results": [
                {
                    "name": "Test",
                    "latitude": "39",
                    "longitude": 0,
                }
            ]
        }
        with pytest.raises(WeatherError):
            parse_place(data)

    def test_refuses_nan_latitude(self) -> None:
        """NaN latitude raises WeatherError."""
        data = {
            "results": [
                {
                    "name": "Test",
                    "latitude": float("nan"),
                    "longitude": 0,
                }
            ]
        }
        with pytest.raises(WeatherError):
            parse_place(data)


class TestForecastPath:
    """Tests for forecast_path."""

    def test_fahrenheit_keys_order(self) -> None:
        """Keys are in the docstring order with fahrenheit/mph."""
        place = Place("Test", 40.0, -74.0, True)
        url = forecast_path(place, 3)
        parsed = urlparse(url)
        qs = parse_qs(parsed.query, keep_blank_values=True)
        keys = list(qs.keys())
        assert keys == [
            "latitude",
            "longitude",
            "current",
            "daily",
            "temperature_unit",
            "wind_speed_unit",
            "timezone",
            "forecast_days",
        ]
        assert qs["temperature_unit"] == ["fahrenheit"]
        assert qs["wind_speed_unit"] == ["mph"]
        assert qs["current"] == ["temperature_2m,apparent_temperature,weather_code,wind_speed_10m"]
        assert qs["daily"] == [
            "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max"
        ]

    def test_celsius_keys_order(self) -> None:
        """Keys are in the docstring order with celsius/kmh."""
        place = Place("Test", 40.0, -74.0, False)
        url = forecast_path(place, 3)
        parsed = urlparse(url)
        qs = parse_qs(parsed.query, keep_blank_values=True)
        keys = list(qs.keys())
        assert keys == [
            "latitude",
            "longitude",
            "current",
            "daily",
            "temperature_unit",
            "wind_speed_unit",
            "timezone",
            "forecast_days",
        ]
        assert qs["temperature_unit"] == ["celsius"]
        assert qs["wind_speed_unit"] == ["kmh"]


class TestParseForecast:
    """Tests for parse_forecast."""

    def test_full_two_days(self) -> None:
        """The sample forecast gives expected values for 2 days."""
        place = Place("Springfield, Illinois, United States", 39.8, -89.64, True)
        result = parse_forecast(SAMPLE_FORECAST, place, 2)

        assert result["place"] == "Springfield, Illinois, United States"
        assert result["now"]["temperature"] == "42 °F"
        assert result["now"]["feels_like"] == "35 °F"
        assert result["now"]["wind"] == "9 mph"
        assert result["now"]["sky"] == "overcast"

        assert len(result["days"]) == 2
        assert result["days"][0]["sky"] == "light rain"
        assert result["days"][0]["high"] == "44 °F"
        assert result["days"][0]["low"] == "31 °F"
        assert result["days"][0]["rain_chance"] == "80%"

        assert result["days"][1]["sky"] == "clear sky"
        assert result["days"][1]["high"] == "48 °F"
        assert result["days"][1]["low"] == "28 °F"
        assert result["days"][1]["rain_chance"] == "unknown"

    def test_one_day(self) -> None:
        """One day gives one entry."""
        one_day = {
            "current": {
                "time": "2026-12-24T09:00",
                "interval": 900,
                "temperature_2m": 41.6,
                "apparent_temperature": 35.2,
                "weather_code": 3,
                "wind_speed_10m": 9.4,
            },
            "daily": {
                "time": ["2026-12-24"],
                "weather_code": [61],
                "temperature_2m_max": [44.1],
                "temperature_2m_min": [30.6],
                "precipitation_probability_max": [80],
            },
        }
        place = Place("Test", 40.0, -74.0, True)
        result = parse_forecast(one_day, place, 1)
        assert len(result["days"]) == 1

    def test_negative_zero(self) -> None:
        """-0.4 is written as 0 °C."""
        data = {
            "current": {
                "time": "2026-12-24T09:00",
                "interval": 900,
                "temperature_2m": -0.4,
                "apparent_temperature": 0,
                "weather_code": 0,
                "wind_speed_10m": 0,
            },
            "daily": {
                "time": ["2026-12-24"],
                "weather_code": [0],
                "temperature_2m_max": [-0.4],
                "temperature_2m_min": [0],
                "precipitation_probability_max": [0],
            },
        }
        place = Place("Test", 40.0, -74.0, False)
        result = parse_forecast(data, place, 1)
        assert result["now"]["temperature"] == "0 °C"

    def test_unknown_code(self) -> None:
        """Code 42 is 'unknown'."""
        data = {
            "current": {
                "time": "2026-12-24T09:00",
                "interval": 900,
                "temperature_2m": 20,
                "apparent_temperature": 18,
                "weather_code": 42,
                "wind_speed_10m": 5,
            },
            "daily": {
                "time": ["2026-12-24"],
                "weather_code": [42],
                "temperature_2m_max": [22],
                "temperature_2m_min": [18],
                "precipitation_probability_max": [10],
            },
        }
        place = Place("Test", 40.0, -74.0, False)
        result = parse_forecast(data, place, 1)
        assert result["now"]["sky"] == "unknown"
        assert result["days"][0]["sky"] == "unknown"

    def test_refuses_missing_current(self) -> None:
        """Missing current raises WeatherError."""
        data = {
            "daily": {
                "time": ["2026-12-24"],
                "weather_code": [0],
                "temperature_2m_max": [20],
                "temperature_2m_min": [10],
                "precipitation_probability_max": [0],
            }
        }
        place = Place("Test", 40.0, -74.0, False)
        with pytest.raises(WeatherError):
            parse_forecast(data, place, 1)

    def test_refuses_daily_shorter_than_days(self) -> None:
        """Daily list shorter than days raises WeatherError."""
        data = {
            "current": {
                "time": "2026-12-24T09:00",
                "interval": 900,
                "temperature_2m": 20,
                "apparent_temperature": 18,
                "weather_code": 0,
                "wind_speed_10m": 5,
            },
            "daily": {
                "time": ["2026-12-24"],
                "weather_code": [0],
                "temperature_2m_max": [20],
                "temperature_2m_min": [10],
                "precipitation_probability_max": [0],
            },
        }
        place = Place("Test", 40.0, -74.0, False)
        with pytest.raises(WeatherError):
            parse_forecast(data, place, 2)

    def test_refuses_text_temperature(self) -> None:
        """A text temperature raises WeatherError."""
        data = {
            "current": {
                "time": "2026-12-24T09:00",
                "interval": 900,
                "temperature_2m": "hot",
                "apparent_temperature": 18,
                "weather_code": 0,
                "wind_speed_10m": 5,
            },
            "daily": {
                "time": ["2026-12-24"],
                "weather_code": [0],
                "temperature_2m_max": [20],
                "temperature_2m_min": [10],
                "precipitation_probability_max": [0],
            },
        }
        place = Place("Test", 40.0, -74.0, False)
        with pytest.raises(WeatherError):
            parse_forecast(data, place, 1)

    def test_refuses_bool_temperature(self) -> None:
        """A boolean temperature raises WeatherError."""
        data = {
            "current": {
                "time": "2026-12-24T09:00",
                "interval": 900,
                "temperature_2m": True,
                "apparent_temperature": 18,
                "weather_code": 0,
                "wind_speed_10m": 5,
            },
            "daily": {
                "time": ["2026-12-24"],
                "weather_code": [0],
                "temperature_2m_max": [20],
                "temperature_2m_min": [10],
                "precipitation_probability_max": [0],
            },
        }
        place = Place("Test", 40.0, -74.0, False)
        with pytest.raises(WeatherError):
            parse_forecast(data, place, 1)

    def test_refuses_infinity(self) -> None:
        """Infinity raises WeatherError."""
        data = {
            "current": {
                "time": "2026-12-24T09:00",
                "interval": 900,
                "temperature_2m": float("inf"),
                "apparent_temperature": 18,
                "weather_code": 0,
                "wind_speed_10m": 5,
            },
            "daily": {
                "time": ["2026-12-24"],
                "weather_code": [0],
                "temperature_2m_max": [20],
                "temperature_2m_min": [10],
                "precipitation_probability_max": [0],
            },
        }
        place = Place("Test", 40.0, -74.0, False)
        with pytest.raises(WeatherError):
            parse_forecast(data, place, 1)

    def test_refuses_bad_date(self) -> None:
        """A date like '24 Dec' raises WeatherError."""
        data = {
            "current": {
                "time": "2026-12-24T09:00",
                "interval": 900,
                "temperature_2m": 20,
                "apparent_temperature": 18,
                "weather_code": 0,
                "wind_speed_10m": 5,
            },
            "daily": {
                "time": ["24 Dec"],
                "weather_code": [0],
                "temperature_2m_max": [20],
                "temperature_2m_min": [10],
                "precipitation_probability_max": [0],
            },
        }
        place = Place("Test", 40.0, -74.0, False)
        with pytest.raises(WeatherError):
            parse_forecast(data, place, 1)
