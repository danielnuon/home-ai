---
id: wl5-search-adapter
kind: feature
risk: R2
priority: 12
steps: 70
minutes: 45
data_class: public
depends_on: [wl2-reading-parse, wl14-screen]
allowed_paths:
  - src/aiplatform/web_lookup/search.py
  - tests/aiplatform/test_wl5_search.py
checks:
  - python -m pytest -q tests/aiplatform/test_wl5_search.py tests/aiplatform/test_factory_contracts.py
  - ruff check src/aiplatform/web_lookup/search.py tests/aiplatform/test_wl5_search.py
  - ruff format --check src/aiplatform/web_lookup/search.py tests/aiplatform/test_wl5_search.py
  - mypy --follow-imports=silent src/aiplatform/web_lookup/search.py
  - pydoclint src/aiplatform/web_lookup/search.py
---
# Web lookup: the search company's request and answer

## Goal
In src/aiplatform/web_lookup/search.py write the bodies of `request_body`, `open_body`, `safe_url`, `parse_results` and `parse_open`, exactly as their docstrings say. In each, delete the `_ = ...` line, the `_not_written(...)` line and, where present, the `# noqa: DOC502 ...` comment. Then delete `_not_written` and the `NoReturn` import.

## Tests
Create tests/aiplatform/test_wl5_search.py.
- `request_body("tide times")` is exactly the three keys, and with "week" also `time_range`. `open_body` is exactly the three keys, and with a query the five.
- `safe_url` keeps `https://example.com/a?b=c&d=%20#e`. It refuses http, `HTTPS://example.com`, no host dot (`https://localhost/`), `https://user@example.com/`, `https://example.com:8443/`, `https://93.184.215.14/`, `https://[::1]/`, a space, a tab, `)`, `(`, `]`, `"`, a backslash, `<`, a letter outside ASCII, 501 characters, None and a number.
- `parse_results`: seven good results give five in order; a result without `content`, with blank `content`, with a bad address or that is a number is left out; the same address twice counts once; title and text are cut to 200 and 2,000; an empty list gives an empty list; extra keys such as `score` are ignored.
- A zero-width space and a chat marker (write it in the test as `"\x3c|im_start|>"`; a real one would break your own chat) in a title or text are gone, an address in a text is `[link removed]`, and a text with nothing else left out is not used when only blank space remains.
- `parse_open`: the text is cleaned and cut to 12,000; the page has the address asked for, also when the answer names another; an empty `results` (all in `failed_results`), a blank or null `raw_content` give None.
- `parse_results` and `parse_open` raise SearchError "unexpected answer" for a list, None, `{}` and `{"results": {}}`.
- Hypothesis (max_examples=200): for any text, a kept address holds none of the characters `()[]<>"\\` or blank space.

## Read only these
- `cat src/aiplatform/web_lookup/search.py`
- `sed -n '/^class Page/,/^class Point/p' src/aiplatform/web_lookup/reading.py`
- `grep -n "^def without_links" -A12 src/aiplatform/web_lookup/reading.py`
- `grep -n "^def clean" -A6 src/aiplatform/web_lookup/screen.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py or anything it pins: docstrings, signatures and UPPERCASE names stay as they are. No network, no new packages, only made-up values. Never put a query, a place, an address or a page's words in an error message or a log. This is security code: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
