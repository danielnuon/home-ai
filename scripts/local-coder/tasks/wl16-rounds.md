---
id: wl16-rounds
kind: feature
risk: R2
priority: 12
steps: 100
minutes: 60
data_class: public
depends_on: [wl1-lookup-query, wl4-weather, wl15-sift]
allowed_paths:
  - src/aiplatform/web_lookup/rounds.py
  - tests/aiplatform/test_wl16_rounds.py
checks:
  - python -m pytest -q tests/aiplatform/test_wl16_rounds.py tests/aiplatform/test_factory_contracts.py
  - ruff check src/aiplatform/web_lookup/rounds.py tests/aiplatform/test_wl16_rounds.py
  - ruff format --check src/aiplatform/web_lookup/rounds.py tests/aiplatform/test_wl16_rounds.py
  - mypy --follow-imports=silent src/aiplatform/web_lookup/rounds.py
  - pydoclint src/aiplatform/web_lookup/rounds.py
---
# Web lookup: search, open pages, search again

## Goal
In src/aiplatform/web_lookup/rounds.py write the bodies of `Rounds.run`, exactly as their docstrings say. In each, delete the `_ = ...` line, the `_not_written(...)` line and, where present, the `# noqa: DOC502 ...` comment. Then delete `_not_written` and the `NoReturn` import. Put the state of one run in a private dataclass and each step in its own small method.

## Tests
Create tests/aiplatform/test_wl16_rounds.py. `write`, `reader`, `call` and `clock` are fakes that record what they get.
- Settled by the first search: one `write`, one `call`, the exact `Found`.
- Not settled, `open` [2, 1, 3]: the second and the first page are opened with this query, each read alone; the third is not. Settled by the first opened page: the second is not opened.
- Three searches that settle nothing: three `write` calls, the later ones with `tried`; no fourth; at most three pages opened in all.
- **A page can't steer a search**: pages and reader answers full of "PAGE-SECRET" and `https://evil.example/x`: neither is in anything `write` received nor in any `call` request, and only addresses that a search returned are opened.
- The same query again (other capitals), `{"kind": "none"}`, weather, or two bad replies on the second writing: stop, and the first search's answers are kept.
- Weather, in full. A page question with two links: both opened with an empty query, the question is the last text; one can't be opened: the other is used; none can: DaemonRefused with the first code. No links: NothingToLookUp.
- First writing bad twice, or none: NothingToLookUp and no `call`.
- First request `{"ok": False, "error": "limit"}`: DaemonRefused with code "limit"; an OSError, a ValueError and `{"ok": True}`: DaemonRefused with an empty code. The same on the second search: what is known is returned. A RuntimeError from `reader` on the first search comes out; on the second it is a stop.
- A clock that passes 75 seconds after the first search: no more calls.
- A page ignored in the search and one whose full text was caught count as 2; no answer, point or address of theirs is in `Found`.
- `urls` and `source` agree for points from three pages over two searches; a tenth address is left out with its points; without points the first five addresses.

## Read only these
- `cat src/aiplatform/web_lookup/rounds.py`
- `sed -n '/^class Sifted/,/^def _not_written/p' src/aiplatform/web_lookup/sift.py`
- `grep -n "^def \|^class \|^    [a-z_]*:" src/aiplatform/web_lookup/query.py src/aiplatform/web_lookup/sift.py`
- `grep -n "^SOURCE_URL" src/aiplatform/web_lookup/weather.py`
- `sed -n '/        ``{"op": "search"/,/        The checks run/p' src/aiplatform/web_lookup/service.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py or anything it pins: docstrings, signatures and UPPERCASE names stay as they are. No network, no new packages, only made-up values. Never put a query, a place, an address or a page's words in an error message or a log. This is security code: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
