"""Open-Meteo: a town's position and its forecast, as plain facts (spec v2 section 17.4).

Free for private use without a key or an account; the data is CC BY 4.0, so a reply names the
source. Only a town's name and position are ever sent. No model reads the answer: code turns the
numbers into facts and refuses anything that doesn't fit.

Queue task wl4 writes the bodies; the docstrings and constants are the contract (pinned in
``test_factory_contracts.py``).
"""

from dataclasses import dataclass
from typing import Any, NoReturn

GEOCODING_HOST = "geocoding-api.open-meteo.com"
FORECAST_HOST = "api.open-meteo.com"
SOURCE_URL = "https://open-meteo.com/"
MAX_NAME = 80
CODES = {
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


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


def place_path(place: str) -> str:
    """The geocoder request: ``/v1/search`` with ``name``, ``count=1``, ``language=en``,
    ``format=json``, in that order, encoded with ``urllib.parse.urlencode``.

    Args:
        place: A town, optionally with a comma and a state or country.

    Returns:
        The path and query.
    """  # noqa: D205
    _ = place
    _not_written("wl4")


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
    """  # noqa: DOC502 raised by the body the queue task writes
    _ = data
    _not_written("wl4")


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
    _ = (place, days)
    _not_written("wl4")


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
    """  # noqa: DOC502 raised by the body the queue task writes
    _ = (data, place, days)
    _not_written("wl4")
