---
id: wl7-lookup-service
kind: feature
risk: R2
priority: 12
steps: 80
minutes: 50
data_class: public
depends_on: [wl1-lookup-query, wl4-weather, wl5-search-adapter, wl6-proxy-fetch]
allowed_paths:
  - src/aiplatform/web_lookup/service.py
  - tests/aiplatform/test_wl7_service.py
checks:
  - python -m pytest -q tests/aiplatform/test_wl7_service.py tests/aiplatform/test_factory_contracts.py
  - ruff check src/aiplatform/web_lookup/service.py tests/aiplatform/test_wl7_service.py
  - ruff format --check src/aiplatform/web_lookup/service.py tests/aiplatform/test_wl7_service.py
  - mypy --follow-imports=silent src/aiplatform/web_lookup/service.py
  - pydoclint src/aiplatform/web_lookup/service.py
---
# Web lookup: what the daemon lets out

## Goal
In src/aiplatform/web_lookup/service.py write the bodies of `LookupService.handle` and `load_config`, exactly as their docstrings say. In each, delete the `_ = ...` line, the `_not_written(...)` line and, where present, the `# noqa: DOC502 ...` comment. Then delete `_not_written` and the `NoReturn` import. Split `handle` into small private methods. Import the constants and functions of `search`, `weather`, `query` and `transport` rather than repeating them.

A search is `fetch(search.HOST, search.PATH, body=search.request_body(sent, when), headers=search.HEADERS)`. An open is `fetch(search.HOST, search.OPEN_PATH, body=search.open_body(url, query), headers=search.HEADERS)`. A forecast is two requests: `fetch(weather.GEOCODING_HOST, weather.place_path(place))`, then `fetch(weather.FORECAST_HOST, weather.forecast_path(found, days))`; it counts as one.

## Tests
Create tests/aiplatform/test_wl7_service.py. `fetch` is a fake that records calls and returns prepared answers or raises.
- A search, an open and a forecast that work, with the exact answer; the fake saw exactly the hosts, paths, body and headers.
- Another uid: `forbidden`, nothing sent, even for a bad request.
- `bad_request`: an unknown op, a missing key, an extra key, a number as query, 121 characters, a query with "https://x" or "a@b", `days` 0, 8 and true.
- `bad_request` too: `when` "hour", `near_home` 1, an open of `http://example.com/`, of `https://localhost/` and of a number.
- `near_home`: the town goes into the search only when `town_in_searches` is True and a town is set; `sent` says exactly what was sent. 121 characters after the town is added is still sent, since the query itself fits.
- An open: an address a search returned is not scanned; `https://example.com/?phone=415-555-0123` that no search returned is `private` and nothing is sent; the same address after a search returned it is opened; after 500 newer addresses it is `private` again. A page that could not be opened is `unopened`.
- `off` (also for an open), `no_place`, and a blank place that uses `home_place`.
- `private`, nothing sent and nothing counted: "call 415-555-0123", "plumber near 12 Oak Street", and the same phone number as a place. These are made-up values.
- The 101st search of a day is `limit`, forecasts and opens still work, the 151st open is `limit`, and the next day searches work again. A failed fetch still counts.
- FetchError 429, 432 and 433 are `busy`, FetchError 500 and an answer of the wrong shape `unreachable`, an unknown town `unknown_place`.
- Every audit event has exactly the three keys; neither the query, the place nor the address is in `repr(events)`; every error answer has exactly `ok`, `error` and `message`.
- `load_config`: a good file, a missing file, a broken file, version 2, a number as `home_place`, 61 characters, "true" as `search`, 1 as `town_in_searches`; without that key it is False.

## Read only these
- `cat src/aiplatform/web_lookup/service.py`
- `sed -n '/^class ProxyFetch/,$p' src/aiplatform/web_lookup/transport.py`
- `grep -n "^def \|^[A-Z_]* =" src/aiplatform/web_lookup/search.py src/aiplatform/web_lookup/weather.py src/aiplatform/web_lookup/query.py`
- `grep -n "^def scan" -A8 src/aiplatform/inference/scrubber.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py or anything it pins: docstrings, signatures and UPPERCASE names stay as they are. No network, no new packages, only made-up values. Never put a query, a place, an address or a page's words in an error message or a log. This is security code: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
