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

    def test_latitude_90_passes(self) -> None:
        """Latitude of 90 passes."""
        data = {
            "results": [
                {
                    "name": "North Pole",
                    "latitude": 90,
                    "longitude": 0,
                }
            ]
        }
        place = parse_place(data)
        assert place is not None
        assert place.latitude == 90

    def test_latitude_minus_90_passes(self) -> None:
        """Latitude of -90 passes."""
        data = {
            "results": [
                {
                    "name": "South Pole",
                    "latitude": -90,
                    "longitude": 0,
                }
            ]
        }
        place = parse_place(data)
        assert place is not None
        assert place.latitude == -90

    def test_latitude_90_5_raises(self) -> None:
        """Latitude of 90.5 raises WeatherError."""
        data = {
            "results": [
                {
                    "name": "Test",
                    "latitude": 90.5,
                    "longitude": 0,
                }
            ]
        }
        with pytest.raises(WeatherError):
            parse_place(data)

    def test_latitude_minus_90_5_raises(self) -> None:
        """Latitude of -90.5 raises WeatherError."""
        data = {
            "results": [
                {
                    "name": "Test",
                    "latitude": -90.5,
                    "longitude": 0,
                }
            ]
        }
        with pytest.raises(WeatherError):
            parse_place(data)

    def test_longitude_180_passes(self) -> None:
        """Longitude of 180 passes."""
        data = {
            "results": [
                {
                    "name": "Test",
                    "latitude": 0,
                    "longitude": 180,
                }
            ]
        }
        place = parse_place(data)
        assert place is not None
        assert place.longitude == 180

    def test_longitude_minus_180_passes(self) -> None:
        """Longitude of -180 passes."""
        data = {
            "results": [
                {
                    "name": "Test",
                    "latitude": 0,
                    "longitude": -180,
                }
            ]
        }
        place = parse_place(data)
        assert place is not None
        assert place.longitude == -180

    def test_longitude_180_5_raises(self) -> None:
        """Longitude of 180.5 raises WeatherError."""
        data = {
            "results": [
                {
                    "name": "Test",
                    "latitude": 0,
                    "longitude": 180.5,
                }
            ]
        }
        with pytest.raises(WeatherError):
            parse_place(data)

    def test_longitude_minus_180_5_raises(self) -> None:
        """Longitude of -180.5 raises WeatherError."""
        data = {
            "results": [
                {
                    "name": "Test",
                    "latitude": 0,
                    "longitude": -180.5,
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

    def test_wind_in_kmh_full_format(self) -> None:
        """Wind speed in km/h is formatted as '14 km/h'."""
        place = Place("Test", 40.0, -74.0, False)
        forecast_data = {
            "current": {
                "time": "2026-12-24T09:00",
                "interval": 900,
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
        result = parse_forecast(forecast_data, place, 1)
        assert result["now"]["wind"] == "14 km/h"

    def test_forecast_path_full_with_timezone(self) -> None:
        """forecast_path includes timezone=auto in full output."""
        place = Place("Test", 40.0, -74.0, False)
        url = forecast_path(place, 3)
        parsed = urlparse(url)
        qs = parse_qs(parsed.query, keep_blank_values=True)
        assert qs["timezone"] == ["auto"]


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


class TestWeatherErrorMessages:
    """Verify every WeatherError message matches ^unexpected answer$."""

    def test_parse_place_dict_error(self) -> None:
        """parse_place raises WeatherError with exact message for non-dict data."""
        with pytest.raises(WeatherError, match=r"^unexpected answer$"):
            parse_place([1, 2])

    def test_parse_place_non_list_results(self) -> None:
        """parse_place raises WeatherError for non-list results value."""
        with pytest.raises(WeatherError, match=r"^unexpected answer$"):
            parse_place({"results": "not a list"})

    def test_parse_place_non_dict_result(self) -> None:
        """parse_place raises WeatherError for non-dict result item."""
        with pytest.raises(WeatherError, match=r"^unexpected answer$"):
            parse_place({"results": ["string"]})

    def test_parse_forecast_non_dict(self) -> None:
        """parse_forecast raises WeatherError for non-dict data."""
        place = Place("Test", 0.0, 0.0, False)
        with pytest.raises(WeatherError, match=r"^unexpected answer$"):
            parse_forecast("not a dict", place, 1)

    def test_parse_forecast_missing_current(self) -> None:
        """parse_forecast raises WeatherError for missing current key."""
        data = {
            "daily": {
                "time": ["2026-12-24"],
                "weather_code": [0],
                "temperature_2m_max": [20],
                "temperature_2m_min": [10],
                "precipitation_probability_max": [0],
            }
        }
        place = Place("Test", 0.0, 0.0, False)
        with pytest.raises(WeatherError, match=r"^unexpected answer$"):
            parse_forecast(data, place, 1)

    def test_parse_forecast_missing_daily(self) -> None:
        """parse_forecast raises WeatherError for missing daily key."""
        data = {
            "current": {
                "time": "2026-12-24T09:00",
                "interval": 900,
                "temperature_2m": 20,
                "apparent_temperature": 18,
                "weather_code": 0,
                "wind_speed_10m": 5,
            }
        }
        place = Place("Test", 0.0, 0.0, False)
        with pytest.raises(WeatherError, match=r"^unexpected answer$"):
            parse_forecast(data, place, 1)


class TestMissingKeysRaise:
    """Missing keys in forecast data must raise WeatherError, not silently become defaults."""

    def test_missing_weather_code_raises(self) -> None:
        """Missing weather_code key raises WeatherError."""
        data = {
            "current": {
                "time": "2026-12-24T09:00",
                "interval": 900,
                "temperature_2m": 20,
                "apparent_temperature": 18,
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
        place = Place("Test", 0.0, 0.0, False)
        with pytest.raises(WeatherError):
            parse_forecast(data, place, 1)

    def test_missing_temperature_2m_raises(self) -> None:
        """Missing temperature_2m key raises WeatherError."""
        data = {
            "current": {
                "time": "2026-12-24T09:00",
                "interval": 900,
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
        place = Place("Test", 0.0, 0.0, False)
        with pytest.raises(WeatherError):
            parse_forecast(data, place, 1)

    def test_null_temperature_2m_is_unknown(self) -> None:
        """Null temperature_2m gives 'unknown'."""
        data = {
            "current": {
                "time": "2026-12-24T09:00",
                "interval": 900,
                "temperature_2m": None,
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
        place = Place("Test", 0.0, 0.0, False)
        result = parse_forecast(data, place, 1)
        assert result["now"]["temperature"] == "unknown"

    def test_missing_apparent_temperature_raises(self) -> None:
        """Missing apparent_temperature key raises WeatherError."""
        data = {
            "current": {
                "time": "2026-12-24T09:00",
                "interval": 900,
                "temperature_2m": 20,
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
        place = Place("Test", 0.0, 0.0, False)
        with pytest.raises(WeatherError):
            parse_forecast(data, place, 1)

    def test_null_apparent_temperature_is_unknown(self) -> None:
        """Null apparent_temperature gives 'unknown'."""
        data = {
            "current": {
                "time": "2026-12-24T09:00",
                "interval": 900,
                "temperature_2m": 20,
                "apparent_temperature": None,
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
        place = Place("Test", 0.0, 0.0, False)
        result = parse_forecast(data, place, 1)
        assert result["now"]["feels_like"] == "unknown"

    def test_missing_wind_speed_raises(self) -> None:
        """Missing wind_speed_10m key raises WeatherError."""
        data = {
            "current": {
                "time": "2026-12-24T09:00",
                "interval": 900,
                "temperature_2m": 20,
                "apparent_temperature": 18,
                "weather_code": 0,
            },
            "daily": {
                "time": ["2026-12-24"],
                "weather_code": [0],
                "temperature_2m_max": [20],
                "temperature_2m_min": [10],
                "precipitation_probability_max": [0],
            },
        }
        place = Place("Test", 0.0, 0.0, False)
        with pytest.raises(WeatherError):
            parse_forecast(data, place, 1)

    def test_null_wind_speed_is_unknown(self) -> None:
        """Null wind_speed_10m gives 'unknown'."""
        data = {
            "current": {
                "time": "2026-12-24T09:00",
                "interval": 900,
                "temperature_2m": 20,
                "apparent_temperature": 18,
                "weather_code": 0,
                "wind_speed_10m": None,
            },
            "daily": {
                "time": ["2026-12-24"],
                "weather_code": [0],
                "temperature_2m_max": [20],
                "temperature_2m_min": [10],
                "precipitation_probability_max": [0],
            },
        }
        place = Place("Test", 0.0, 0.0, False)
        result = parse_forecast(data, place, 1)
        assert result["now"]["wind"] == "unknown"


class TestWeatherCodeHelper:
    """Test the _parse_weather_code helper behavior."""

    def test_none_code_gives_unknown(self) -> None:
        """None weather_code gives 'unknown'."""
        data = {
            "current": {
                "time": "2026-12-24T09:00",
                "interval": 900,
                "temperature_2m": 20,
                "apparent_temperature": 18,
                "weather_code": None,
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
        place = Place("Test", 0.0, 0.0, False)
        result = parse_forecast(data, place, 1)
        assert result["now"]["sky"] == "unknown"

    def test_bool_code_raises(self) -> None:
        """Boolean weather_code raises WeatherError."""
        data = {
            "current": {
                "time": "2026-12-24T09:00",
                "interval": 900,
                "temperature_2m": 20,
                "apparent_temperature": 18,
                "weather_code": True,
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
        place = Place("Test", 0.0, 0.0, False)
        with pytest.raises(WeatherError):
            parse_forecast(data, place, 1)

    def test_string_code_raises(self) -> None:
        """String weather_code raises WeatherError."""
        data = {
            "current": {
                "time": "2026-12-24T09:00",
                "interval": 900,
                "temperature_2m": 20,
                "apparent_temperature": 18,
                "weather_code": "x",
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
        place = Place("Test", 0.0, 0.0, False)
        with pytest.raises(WeatherError):
            parse_forecast(data, place, 1)

    def test_nan_code_raises(self) -> None:
        """NaN weather_code raises WeatherError."""
        data = {
            "current": {
                "time": "2026-12-24T09:00",
                "interval": 900,
                "temperature_2m": 20,
                "apparent_temperature": 18,
                "weather_code": float("nan"),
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
        place = Place("Test", 0.0, 0.0, False)
        with pytest.raises(WeatherError):
            parse_forecast(data, place, 1)

    def test_infinity_code_raises(self) -> None:
        """Infinity weather_code raises WeatherError."""
        data = {
            "current": {
                "time": "2026-12-24T09:00",
                "interval": 900,
                "temperature_2m": 20,
                "apparent_temperature": 18,
                "weather_code": float("inf"),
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
        place = Place("Test", 0.0, 0.0, False)
        with pytest.raises(WeatherError):
            parse_forecast(data, place, 1)

    def test_non_whole_float_code_gives_unknown(self) -> None:
        """Non-whole float weather_code gives 'unknown'."""
        data = {
            "current": {
                "time": "2026-12-24T09:00",
                "interval": 900,
                "temperature_2m": 20,
                "apparent_temperature": 18,
                "weather_code": 3.7,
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
        place = Place("Test", 0.0, 0.0, False)
        result = parse_forecast(data, place, 1)
        assert result["now"]["sky"] == "unknown"

    def test_out_of_range_code_gives_unknown(self) -> None:
        """Weather code not in CODES gives 'unknown'."""
        data = {
            "current": {
                "time": "2026-12-24T09:00",
                "interval": 900,
                "temperature_2m": 20,
                "apparent_temperature": 18,
                "weather_code": 999,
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
        place = Place("Test", 0.0, 0.0, False)
        result = parse_forecast(data, place, 1)
        assert result["now"]["sky"] == "unknown"


class TestOverflowError:
    """Test that 10**400 raises OverflowError which is caught."""

    def test_huge_temperature_raises(self) -> None:
        """10**400 as temperature raises WeatherError (OverflowError caught)."""
        data = {
            "current": {
                "time": "2026-12-24T09:00",
                "interval": 900,
                "temperature_2m": 10**400,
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
        place = Place("Test", 0.0, 0.0, False)
        with pytest.raises(WeatherError):
            parse_forecast(data, place, 1)

    def test_huge_latitude_raises(self) -> None:
        """10**400 as latitude raises WeatherError (OverflowError caught)."""
        data = {
            "results": [
                {
                    "name": "Test",
                    "latitude": 10**400,
                    "longitude": 0,
                    "country_code": "US",
                }
            ]
        }
        with pytest.raises(WeatherError):
            parse_place(data)


class TestDateValidation:
    """Test date validation with fullmatch and re.ASCII."""

    def test_date_with_trailing_newline_raises(self) -> None:
        """A date with a final newline is rejected."""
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
                "time": ["2026-12-24\n"],
                "weather_code": [0],
                "temperature_2m_max": [20],
                "temperature_2m_min": [10],
                "precipitation_probability_max": [0],
            },
        }
        place = Place("Test", 0.0, 0.0, False)
        with pytest.raises(WeatherError):
            parse_forecast(data, place, 1)

    def test_date_with_arabic_digits_raises(self) -> None:
        """A date with Arabic digits is rejected."""
        arabic_digits = "٢٠٢٦-١٢-٢٤"  # Arabic-Indic digits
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
                "time": [arabic_digits],
                "weather_code": [0],
                "temperature_2m_max": [20],
                "temperature_2m_min": [10],
                "precipitation_probability_max": [0],
            },
        }
        place = Place("Test", 0.0, 0.0, False)
        with pytest.raises(WeatherError):
            parse_forecast(data, place, 1)


class TestGeocoderResultsEdgeCases:
    """Test geocoder results edge cases: null, 0, "", {"a": 1}."""

    def test_results_null_raises(self) -> None:
        """{'results': None} raises WeatherError."""
        with pytest.raises(WeatherError):
            parse_place({"results": None})

    def test_results_zero_raises(self) -> None:
        """{'results': 0} raises WeatherError."""
        with pytest.raises(WeatherError):
            parse_place({"results": 0})

    def test_results_empty_string_raises(self) -> None:
        """{'results': ''} raises WeatherError."""
        with pytest.raises(WeatherError):
            parse_place({"results": ""})

    def test_results_missing_key_returns_none(self) -> None:
        """{'a': 1} returns None (missing 'results' key)."""
        assert parse_place({"a": 1}) is None


class TestBlankAdminAndCountry:
    """Test blank admin1/country after _clean."""

    def test_blank_admin1_space(self) -> None:
        """admin1 of ' ' (space) is blank after _clean, so omitted."""
        data = {
            "results": [
                {
                    "name": "Springfield",
                    "latitude": 39.8,
                    "longitude": -89.64,
                    "country_code": "US",
                    "country": "United States",
                    "admin1": " ",
                }
            ]
        }
        result = parse_place(data)
        assert result is not None
        assert result.name == "Springfield, United States"

    def test_blank_admin1_null_char(self) -> None:
        """admin1 of '\u0000' is blank after _clean, so omitted."""
        data = {
            "results": [
                {
                    "name": "Springfield",
                    "latitude": 39.8,
                    "longitude": -89.64,
                    "country_code": "US",
                    "country": "United States",
                    "admin1": "\u0000",
                }
            ]
        }
        result = parse_place(data)
        assert result is not None
        assert result.name == "Springfield, United States"

    def test_blank_country_space(self) -> None:
        """Country of ' ' (space) is blank after _clean, so omitted."""
        data = {
            "results": [
                {
                    "name": "Springfield",
                    "latitude": 39.8,
                    "longitude": -89.64,
                    "country_code": "US",
                    "country": " ",
                    "admin1": "Illinois",
                }
            ]
        }
        result = parse_place(data)
        assert result is not None
        assert result.name == "Springfield, Illinois"

    def test_blank_country_null_char(self) -> None:
        """Country of '\u0000' is blank after _clean, so omitted."""
        data = {
            "results": [
                {
                    "name": "Springfield",
                    "latitude": 39.8,
                    "longitude": -89.64,
                    "country_code": "US",
                    "country": "\u0000",
                    "admin1": "Illinois",
                }
            ]
        }
        result = parse_place(data)
        assert result is not None
        assert result.name == "Springfield, Illinois"

    def test_blank_name_after_clean_raises(self) -> None:
        """A name that is blank after _clean raises WeatherError."""
        data = {
            "results": [
                {
                    "name": " \u0000 ",
                    "latitude": 39.8,
                    "longitude": -89.64,
                    "country_code": "US",
                }
            ]
        }
        with pytest.raises(WeatherError):
            parse_place(data)


class TestFullForecastResult:
    """Compare the whole result of the two-day sample forecast."""

    def test_full_two_day_result(self) -> None:
        """The two-day sample forecast matches the expected dict exactly."""
        place = Place("Springfield, Illinois, United States", 39.8, -89.64, True)
        result = parse_forecast(SAMPLE_FORECAST, place, 2)

        expected = {
            "place": "Springfield, Illinois, United States",
            "now": {
                "temperature": "42 °F",
                "feels_like": "35 °F",
                "wind": "9 mph",
                "sky": "overcast",
            },
            "days": [
                {
                    "date": "2026-12-24",
                    "sky": "light rain",
                    "high": "44 °F",
                    "low": "31 °F",
                    "rain_chance": "80%",
                },
                {
                    "date": "2026-12-25",
                    "sky": "clear sky",
                    "high": "48 °F",
                    "low": "28 °F",
                    "rain_chance": "unknown",
                },
            ],
        }

        assert result == expected
