---
id: xp1b-redact
kind: feature
risk: R2
priority: 4
steps: 90
minutes: 55
data_class: public
depends_on: [xp1a-private-ids]
allowed_paths:
  - scripts/local-coder/export_privacy.py
  - tests/aiplatform/test_xp1b_redact.py
checks:
  - python -m pytest -q tests/aiplatform/test_xp1b_redact.py tests/aiplatform/test_xp1a_private_ids.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/export_privacy.py tests/aiplatform/test_xp1b_redact.py
  - ruff format --check scripts/local-coder/export_privacy.py tests/aiplatform/test_xp1b_redact.py
  - mypy --follow-imports=silent scripts/local-coder/export_privacy.py
  - pydoclint scripts/local-coder/export_privacy.py
---
# Export privacy: private words and redaction

## Goal
Write the bodies of `private_words`, `redact` and `redact_lines` in scripts/local-coder/export_privacy.py, exactly as their docstrings say, then delete `_not_written` and the `NoReturn` import. Do not change any docstring, signature or constant: tests/aiplatform/test_factory_contracts.py pins them. Never edit that pin test. Standard library only (`re`), plus `import run_export` inside the functions (a sibling module; its `plain` folds text). This handles private data: an independent reviewer reads every line.

How to build `redact`, in one pass:
- `text = run_export.plain(text)` first (in `private_words`, fold each key the same way: `run_export.plain(word).lower()`).
- With no words, return that text.
- Sort the words longest first. For each word build `(?<![A-Za-z0-9_])` + `re.escape(word)` + (`(?![A-Za-z0-9_])` unless `words[word] == PRIVATE_TITLE`). Join all with `|` into one pattern compiled with `re.IGNORECASE`; replace with a function that returns `words.get(m.group(0).lower(), PRIVATE_TITLE)`.
- Then the cut rule: for each word, longest first, for each prefix length from `len(word) - 1` down to `MIN_CUT`, if the text (lowercased) ends with that prefix and the character before it is not in `WORD_CHARS` (or the prefix starts the text), replace that tail with `words[word]` and stop.

Create tests/aiplatform/test_xp1b_redact.py. Load the module as tests/aiplatform/test_xp1a_private_ids.py does. Use a fixed key `b"k" * 32` and made-up words. Tests:
- `private_words`: a private task `{"id": "zq-secret-1", "title": "Zebra quartz worksheet", "data_class": "restricted"}` and a public `{"id": "pub-1", "title": "Fix lint", "data_class": "public"}` with `private={"zq-secret-1"}`: keys are `"zq-secret-1"` (its neutral id) and `"zebra quartz worksheet"` (`"Private task"`), nothing for pub-1. A private task with no heading (title equal to its id) keeps its id mapped to the neutral id, never to "Private task". A private title equal to another task's id, a private title equal to a public title in another case, and one under 8 characters are not keys.
- `redact`: `"waiting on zq-secret-1."` -> neutral id; `"review-zq-secret-1"` and `"zq-secret-1-1.log"` and `"REVIEW-ZQ-SECRET-1"` are redacted (dash and case); `"zq-secret-10"` and `"zq-secret-1_b"` are not; `"zq-se\x01cret-1"` is redacted (control character); a title is replaced inside a longer sentence and when followed by letters (`"Zebra quartz worksheets"`); one pass: with words `{"ab-1": "private-xyz", "private-xyz": "private-bad"}` the text `"ab-1"` becomes `"private-xyz"`, not `"private-bad"`; longest first: `{"ab-1": "X", "ab-1-c": "Y"}` on `"ab-1-c ab-1"` gives `"Y X"`.
- Folding: `"zq-\u200bsecret-1"` (zero-width space inside) is redacted; a long s (`"\u017f"`) in a text matched by a title containing `s` does not raise and is replaced; `redact("\u017f", words)` with any words never raises.
- Cut rule: `"failed on zq-secr"` (ends with a 7-character prefix) becomes `"failed on " + neutral`; `"failed on zq-se"` (5 characters, under MIN_CUT) is unchanged; a prefix that does not start at a boundary (`"xzq-secr"`) is unchanged.
- `redact_lines`: `"ok line\nsee zq-secret-1 here\nZEBRA QUARTZ WORKSHEET notes\nwait\u2026 then\u00a0go\nlast"` returns `"ok line\nwait\u2026 then\u00a0go\nlast"` (a line that only folding changes, an ellipsis or a non-breaking space, is kept unchanged).
- A Hypothesis property (max_examples=200): for text drawn from letters, digits, spaces, `-` and `.`, `redact(a + " zq-secret-1 " + b, words).lower()` never contains `"zq-secret-1"` bounded by non-word characters (check with a regex using the same boundaries).

## Read only these
- `sed -n 1,40p scripts/local-coder/export_privacy.py`
- `sed -n '/^def plain(/,/^def scrub(/p' scripts/local-coder/run_export.py`
- `sed -n '/^def private_words(/,$p' scripts/local-coder/export_privacy.py`
- `sed -n 1,30p tests/aiplatform/test_xp1a_private_ids.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
