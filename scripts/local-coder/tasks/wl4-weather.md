---
id: wl4-weather
kind: feature
risk: R2
priority: 12
steps: 70
minutes: 45
data_class: public
allowed_paths:
  - src/aiplatform/web_lookup/weather.py
  - tests/aiplatform/test_wl4_weather.py
checks:
  - python -m pytest -q tests/aiplatform/test_wl4_weather.py tests/aiplatform/test_factory_contracts.py
  - ruff check src/aiplatform/web_lookup/weather.py tests/aiplatform/test_wl4_weather.py
  - ruff format --check src/aiplatform/web_lookup/weather.py tests/aiplatform/test_wl4_weather.py
  - mypy --follow-imports=silent src/aiplatform/web_lookup/weather.py
  - pydoclint src/aiplatform/web_lookup/weather.py
---
# Web lookup: a town and its forecast

## Goal
In src/aiplatform/web_lookup/weather.py write the bodies of `place_path`, `parse_place`, `forecast_path` and `parse_forecast`, exactly as their docstrings say. In each, delete the `_ = ...` line, the `_not_written(...)` line and, where present, the `# noqa: DOC502 ...` comment. Then delete `_not_written` and the `NoReturn` import. Private helpers may be added.

A geocoder answer: `{"results": [{"name": "Springfield", "latitude": 39.80172, "longitude": -89.64371, "country_code": "US", "country": "United States", "admin1": "Illinois"}]}`. A forecast answer: `{"current": {"time": "2026-12-24T09:00", "interval": 900, "temperature_2m": 41.6, "apparent_temperature": 35.2, "weather_code": 3, "wind_speed_10m": 9.4}, "daily": {"time": ["2026-12-24", "2026-12-25"], "weather_code": [61, 0], "temperature_2m_max": [44.1, 47.9], "temperature_2m_min": [30.6, 28.2], "precipitation_probability_max": [80, null]}}`.

## Tests
Create tests/aiplatform/test_wl4_weather.py.
- `place_path("Paris, France")` decodes with `parse_qs` to the four keys and values, and starts with `/v1/search?`.
- `parse_place`: the answer above gives "Springfield, Illinois, United States", 39.8, -89.64 and True; without `admin1`; a French town gives False; `{}` and `{"results": []}` give None; a control character in the name is removed; a long name is cut to 80.
- `parse_place` refuses a list, a result without a name, a latitude of 91, true, "39" and NaN.
- `forecast_path` has the keys in the order of the docstring, with real commas, for both units.
- `parse_forecast`: the answer above in full for 2 days ("42 °F", "35 °F", "9 mph", "overcast", "80%", "unknown"); 1 day gives one entry; -0.4 is "0 °C"; code 42 is "unknown".
- `parse_forecast` refuses a missing `current`, a daily list shorter than `days`, a text temperature, true, infinity, and a date "24 Dec".

## Read only these
- `cat src/aiplatform/web_lookup/weather.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py or anything it pins: docstrings, signatures and UPPERCASE names stay as they are. No network, no new packages, only made-up values. Never put a query, a place, an address or a page's words in an error message or a log. This is security code: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
