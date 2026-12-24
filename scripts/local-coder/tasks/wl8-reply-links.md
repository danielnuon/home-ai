---
id: wl8-reply-links
kind: feature
risk: R2
priority: 12
steps: 70
minutes: 45
data_class: public
allowed_paths:
  - src/aiplatform/pipeline_engine/reply_links.py
  - tests/aiplatform/test_wl8_reply_links.py
checks:
  - python -m pytest -q tests/aiplatform/test_wl8_reply_links.py tests/aiplatform/test_factory_contracts.py
  - ruff check src/aiplatform/pipeline_engine/reply_links.py tests/aiplatform/test_wl8_reply_links.py
  - ruff format --check src/aiplatform/pipeline_engine/reply_links.py tests/aiplatform/test_wl8_reply_links.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/reply_links.py
  - pydoclint src/aiplatform/pipeline_engine/reply_links.py
---
# Chat: a model's own links can't be tapped

## Goal
In src/aiplatform/pipeline_engine/reply_links.py write the bodies of `links_in`, `without_links` and `footer`, exactly as their docstrings say. In each, delete the `_ = ...` line, the `_not_written(...)` line and, where present, the `# noqa: DOC502 ...` comment. Then delete `_not_written` and the `NoReturn` import.

`without_links` must be linear: scan forward once per address, with no regular expression that can backtrack. 100,000 characters of `https:` must finish within 2 seconds.

## Tests
Create tests/aiplatform/test_wl8_reply_links.py. Write A for `https://example.com/a`.
- `links_in`: `see [x](https://example.com/a).` gives {A}; `HTTPS://b.example` and `mailto:a@example.com` are found; none in plain text.
- `without_links(text, {A})` keeps `[x](https://example.com/a)`, `https://example.com/a.` and `**https://example.com/a**`.
- It breaks: `https://example.com/a?d=1`, `https://example.com/a)?d=1`, `https://example.com/a](https://evil.example)`, `https://example.com/a\x1f?d=1`, `https://example.com/a\u00a0b`, `HtTpS:\\evil.example`, `https:evil.example`, `mailto:a@evil.example?body=1`.
- `hthttps:tps://evil.example` has no address left after one call.
- An address that is being written (`https://exam`) is broken and the finished allowed one is kept.
- Hypothesis (max_examples=200), text built from the pieces `ht`, `tps:`, `https:`, `HTTP:`, `mailto:`, `//`, `\\`, A, `)`, `]`, `(`, blank space and letters: `links_in(without_links(text, [A])) <= {A}`, and a second call changes nothing.
- `footer(["tide times", "high tide today"], [A, "https://www.example.org/b"], 1)` in full; one search has no "then"; no addresses gives no "Sources"; nine give eight; 0 ignored gives no last paragraph and 2 gives "2 pages"; `"a](https://x) *b*\n c"` as a search shows none of the listed characters.

## Read only these
- `cat src/aiplatform/pipeline_engine/reply_links.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py or anything it pins: docstrings, signatures and UPPERCASE names stay as they are. No network, no new packages, only made-up values. Never put a query, a place, an address or a page's words in an error message or a log. This is security code: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
