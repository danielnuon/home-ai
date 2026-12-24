"""Open-Meteo: a town's position and its forecast, as plain facts (spec v2 section 17.4).

Free for private use without a key or an account; the data is CC BY 4.0, so a reply names the
source. Only a town's name and position are ever sent. No model reads the answer: code turns the
numbers into facts and refuses anything that doesn't fit.

Queue task wl4 writes the bodies; the docstrings and constants are the contract (pinned in
``test_factory_contracts.py``).
"""

import math
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

GEOCODING_HOST = "geocoding-api.open-meteo.com"
FORECAST_HOST = "api.open-meteo.com"
SOURCE_URL = "https://open-meteo.com/"
MAX_NAME = 80
CODES: dict[int, str] = {
    0: "clear sky", 1: "mainly clear", 2: "partly cloudy", 3: "overcast", 45: "fog",
    48: "freezing fog", 51: "light drizzle", 53: "drizzle", 55: "heavy drizzle",
    56: "light freezing drizzle", 57: "freezing drizzle", 61: "light rain", 63: "rain",
    65: "heavy rain", 66: "light freezing rain", 67: "freezing rain", 71: "light snow",
    73: "snow", 75: "heavy snow", 77: "snow grains", 80: "light showers", 81: "showers",
    82: "violent showers", 85: "light snow showers", 86: "heavy snow showers",
    95: "thunderstorm", 96: "thunderstorm with hail", 97: "heavy thunderstorm",
    99: "thunderstorm with heavy hail",
}  # fmt: skip
"""WMO weather codes in plain words; any other code is ``"unknown"``."""


class WeatherError(ValueError):
    """The service's answer doesn't have the expected shape. The message holds none of it."""


@dataclass(frozen=True)
class Place:
    """A town as the geocoder knows it."""

    name: str
    """Name, then region and country where given: ``Springfield, Illinois, United States``."""
    latitude: float
    longitude: float
    fahrenheit: bool
    """True in the United States, where degrees are F and wind is mph; else C and km/h."""


def _clean(text: str) -> str:
    """Remove non-printable characters from *text*."""
    return "".join(ch for ch in text if ch.isprintable())


def _is_finite_number(val: Any) -> bool:
    """Return True if *val* is a finite number (not bool, not NaN, not inf)."""
    if isinstance(val, bool):
        return False
    if not isinstance(val, (int, float)):
        return False
    if math.isnan(val):
        return False
    return not math.isinf(val)


def place_path(place: str) -> str:
    """The geocoder request: ``/v1/search`` with ``name``, ``count=1``, ``language=en``,
    ``format=json``, in that order, encoded with ``urllib.parse.urlencode``.

    Args:
        place: A town, optionally with a comma and a state or country.

    Returns:
        The path and query.
    """  # noqa: D205
    params: dict[str, str | int] = {
        "name": place,
        "count": 1,
        "language": "en",
        "format": "json",
    }
    return f"/v1/search?{urlencode(params)}"


def _validate_result(result: dict[str, Any]) -> tuple[str, float, float, str]:
    """Validate a single geocoder result and return (name, lat, lon, country_code)."""
    name = result.get("name")
    if not isinstance(name, str):
        raise WeatherError("unexpected answer")

    latitude = result.get("latitude")
    if not _is_finite_number(latitude):
        raise WeatherError("unexpected answer")
    lat = float(latitude)  # type: ignore[arg-type]
    if not (-90 <= lat <= 90):
        raise WeatherError("unexpected answer")

    longitude = result.get("longitude")
    if not _is_finite_number(longitude):
        raise WeatherError("unexpected answer")
    lon = float(longitude)  # type: ignore[arg-type]
    if not (-180 <= lon <= 180):
        raise WeatherError("unexpected answer")

    country_code = result.get("country_code", "")
    if not isinstance(country_code, str):
        country_code = ""

    return name, lat, lon, country_code


def parse_place(data: Any) -> Place | None:
    """The first result of the geocoder's answer.

    ``data`` is an object. Without ``results``, or with an empty list, the town is unknown: None.
    The first result needs text ``name``, and ``latitude`` (-90 to 90) and ``longitude`` (-180 to
    180) as finite numbers that are not bools. ``admin1`` and ``country`` are added to the name
    after ``", "`` when they are text and not blank. In each part, characters that are not
    ``str.isprintable()`` are removed; the whole name is cut to :data:`MAX_NAME`. Positions are
    rounded to 2 decimals. ``fahrenheit`` is ``country_code == "US"``.

    Args:
        data: The decoded JSON.

    Returns:
        The place, or None when no town matches.

    Raises:
        WeatherError: ``"unexpected answer"`` for any other shape.
    """
    if not isinstance(data, dict):
        raise WeatherError("unexpected answer")

    results = data.get("results")
    if not results:
        return None

    if not isinstance(results, list) or len(results) == 0:
        return None

    result = results[0]
    if not isinstance(result, dict):
        raise WeatherError("unexpected answer")

    name, latitude, longitude, country_code = _validate_result(result)

    parts: list[str] = [_clean(name)]

    admin1 = result.get("admin1")
    if isinstance(admin1, str) and admin1:
        parts.append(_clean(admin1))

    country = result.get("country")
    if isinstance(country, str) and country:
        parts.append(_clean(country))

    full_name = ", ".join(parts)
    full_name = full_name[:MAX_NAME]

    fahrenheit = country_code == "US"

    return Place(
        name=full_name,
        latitude=round(latitude, 2),
        longitude=round(longitude, 2),
        fahrenheit=fahrenheit,
    )


def forecast_path(place: Place, days: int) -> str:
    """The forecast request: ``/v1/forecast`` with these keys in this order.

    ``latitude``, ``longitude``, ``current=temperature_2m,apparent_temperature,weather_code,
    wind_speed_10m``, ``daily=weather_code,temperature_2m_max,temperature_2m_min,
    precipitation_probability_max`` (no blank space in either list), ``temperature_unit``
    (``fahrenheit`` or ``celsius``), ``wind_speed_unit`` (``mph`` or ``kmh``), ``timezone=auto``
    and ``forecast_days``. Encoded with ``urlencode(..., safe=",")``.

    Args:
        place: Where.
        days: 1 to 7, today first.

    Returns:
        The path and query.
    """
    temp_unit = "fahrenheit" if place.fahrenheit else "celsius"
    wind_unit = "mph" if place.fahrenheit else "kmh"

    params: dict[str, str] = {
        "latitude": str(place.latitude),
        "longitude": str(place.longitude),
        "current": "temperature_2m,apparent_temperature,weather_code,wind_speed_10m",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        "temperature_unit": temp_unit,
        "wind_speed_unit": wind_unit,
        "timezone": "auto",
        "forecast_days": str(days),
    }
    return f"/v1/forecast?{urlencode(params, safe=',')}"


def _fmt_temp(val: Any, fahrenheit: bool) -> str:
    """Format a temperature value."""
    if val is None:
        return "unknown"
    if not _is_finite_number(val):
        raise WeatherError("unexpected answer")
    unit = "°F" if fahrenheit else "°C"
    rounded = round(float(val))
    return f"{rounded} {unit}"


def _fmt_wind(val: Any, fahrenheit: bool) -> str:
    """Format a wind speed value."""
    if val is None:
        return "unknown"
    if not _is_finite_number(val):
        raise WeatherError("unexpected answer")
    unit = "mph" if fahrenheit else "km/h"
    rounded = round(float(val))
    return f"{rounded} {unit}"


def _fmt_rain(val: Any) -> str:
    """Format a precipitation probability value."""
    if val is None:
        return "unknown"
    if not _is_finite_number(val):
        raise WeatherError("unexpected answer")
    return f"{round(float(val))}%"


def _validate_daily_list(daily: dict[str, Any], key: str, days: int) -> list[Any]:
    """Validate a daily list has at least *days* entries."""
    lst = daily.get(key)
    if not isinstance(lst, list) or len(lst) < days:
        raise WeatherError("unexpected answer")
    return lst


def parse_forecast(data: Any, place: Place, days: int) -> dict[str, Any]:
    """The forecast as facts for Atlas.

    Returns ``{"place", "now": {"temperature", "feels_like", "wind", "sky"}, "days": [{"date",
    "sky", "high", "low", "rain_chance"}, ...]}``. Temperatures are rounded to whole degrees and
    written like ``"72 °F"`` or ``"22 °C"``, wind like ``"9 mph"`` or ``"14 km/h"``, the chance
    like ``"40%"``; ``sky`` comes from :data:`CODES`. A value that is null is ``"unknown"``. Each
    daily list must hold at least ``days`` entries and only the first ``days`` are used. ``date``
    must be ``YYYY-MM-DD``. Rounding is ``round``; ``-0`` is written ``0``.

    Args:
        data: The decoded JSON.
        place: Where it is for.
        days: How many days were asked for.

    Returns:
        The facts.

    Raises:
        WeatherError: ``"unexpected answer"`` for a missing key, a list that is too short, or a
            value that is not a finite number.
    """
    if not isinstance(data, dict):
        raise WeatherError("unexpected answer")

    current = data.get("current")
    if current is None or not isinstance(current, dict):
        raise WeatherError("unexpected answer")

    daily = data.get("daily")
    if daily is None or not isinstance(daily, dict):
        raise WeatherError("unexpected answer")

    daily_times = _validate_daily_list(daily, "time", days)
    daily_codes = _validate_daily_list(daily, "weather_code", days)
    daily_max = _validate_daily_list(daily, "temperature_2m_max", days)
    daily_min = _validate_daily_list(daily, "temperature_2m_min", days)
    daily_rain = _validate_daily_list(daily, "precipitation_probability_max", days)

    now: dict[str, str] = {
        "temperature": _fmt_temp(current.get("temperature_2m"), place.fahrenheit),
        "feels_like": _fmt_temp(current.get("apparent_temperature"), place.fahrenheit),
        "wind": _fmt_wind(current.get("wind_speed_10m"), place.fahrenheit),
        "sky": CODES.get(int(current.get("weather_code", 0)), "unknown"),
    }

    date_re = re.compile(r"^\d{4}-\d{2}-\d{2}$")

    days_list: list[dict[str, str]] = []
    for i in range(days):
        date_str = daily_times[i]
        if not isinstance(date_str, str) or not date_re.match(date_str):
            raise WeatherError("unexpected answer")

        days_list.append(
            {
                "date": date_str,
                "sky": CODES.get(int(daily_codes[i]), "unknown"),
                "high": _fmt_temp(daily_max[i], place.fahrenheit),
                "low": _fmt_temp(daily_min[i], place.fahrenheit),
                "rain_chance": _fmt_rain(daily_rain[i]),
            }
        )

    return {
        "place": place.name,
        "now": now,
        "days": days_list,
    }
