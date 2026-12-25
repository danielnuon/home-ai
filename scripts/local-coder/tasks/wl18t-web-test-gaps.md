---
id: wl18t-web-test-gaps
kind: test
risk: R1
priority: 12
steps: 40
minutes: 30
data_class: public
allowed_paths:
  - tests/aiplatform/test_wl18t_web_test_gaps.py
checks:
  - python -m pytest -q tests/aiplatform/test_wl18t_web_test_gaps.py
  - ruff check tests/aiplatform/test_wl18t_web_test_gaps.py
  - ruff format --check tests/aiplatform/test_wl18t_web_test_gaps.py
---
# Web lookup: five missing tests

## Goal
Create tests/aiplatform/test_wl18t_web_test_gaps.py. The code is right already, so every test passes as soon as it is written. Change no other file.

## Tests
From `aiplatform.web_lookup.weather` import `Place`, `WeatherError`, `forecast_path`, `parse_forecast`. Use `PLACE = Place("Testville", 40.0, -74.0, False)` and a helper that returns this made-up answer for one day:
`{"current": {"temperature_2m": 20.0, "apparent_temperature": 18.0, "weather_code": 0, "wind_speed_10m": 14.0}, "daily": {"time": ["2026-12-24"], "weather_code": [0], "temperature_2m_max": [22.0], "temperature_2m_min": [12.0], "precipitation_probability_max": [30]}}`
1. `10**400` as the current `weather_code` gives `["now"]["sky"] == "unknown"`; as the daily code it gives `["days"][0]["sky"] == "unknown"`.
2. `"current"` replaced by `[]` and by `[1]`, and the same for `"daily"`: each raises WeatherError with `match=r"^unexpected answer$"`.
3. `forecast_path(PLACE, 3)` equals this whole text: `/v1/forecast?latitude=40.0&longitude=-74.0&current=temperature_2m,apparent_temperature,weather_code,wind_speed_10m&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max&temperature_unit=celsius&wind_speed_unit=kmh&timezone=auto&forecast_days=3`

From `aiplatform.web_lookup` import `transport`. Replace with `monkeypatch.setattr`: `transport.time.monotonic` by a function that returns `clock[0]` (a list that starts as `[0.0]`), `transport.ipc.call` by a function that keeps each request's `"op"` and returns `{"ok": True, "token": "made-up"}`, and `transport.http.client.HTTPSConnection` by a small class with `set_tunnel`, `request`, `close` (counts its calls) and `getresponse`.
4. `getresponse` sets `clock[0] = 21.0` and returns an object with `status = 500`. `transport.ProxyFetch()("site.example", "/")` raises `transport.FetchError` with the text `the site took too long` and `status` 0, not the site's error.
5. After it, the kept ops are `["issue", "revoke"]` and `close` was called once.

## Read only these
- `sed -n 150,230p src/aiplatform/web_lookup/transport.py`

## Boundaries
Only the listed path. No network, no new packages, only made-up values. The file starts with a comment that says what it is for, and every test has a one-line docstring.

## Done when
Every check above passes in /work. Then submit.
