---
id: sx1-scrubber-props
kind: test
priority: 30
steps: 90
minutes: 40
data_class: public
allowed_paths:
  - tests/aiplatform/test_scrubber_props.py
checks:
  - python -m pytest -q tests/aiplatform/test_scrubber_props.py
  - ruff check tests/aiplatform/test_scrubber_props.py
  - ruff format --check tests/aiplatform/test_scrubber_props.py
---
# Property tests for the outgoing-prompt scrubber

## Goal
Spec v2 §4.3: `aiplatform.inference.scrubber.scan` decides whether a prompt may leave the Mac.
Add Hypothesis property tests in a new file `tests/aiplatform/test_scrubber_props.py`.

## How to work
- Read ONLY `sed -n 1,60p src/aiplatform/inference/scrubber.py` and the `scan` docstring
  (`grep -n "def scan" -A 25`). Do not read `tests/aiplatform/test_scrubber.py`.
- Write tests only. Do not change any file under `src/`. If a test you wrote fails
  because the code is wrong, keep the test, mark it `@pytest.mark.xfail(strict=True,
  reason="...")` with the reason in one line, and say so in your final message.
- Every test function has a one-line docstring and `-> None`. Use plain `assert`.
- Tests must check real values (exact results), not just "no exception" or "is a list".
- Run `ruff format` on your test file before finishing.

## Tests (about 8)
`from aiplatform.inference.scrubber import MAX_CHARS, scan`.
1. `@given(st.text(max_size=500))`: `scan` never raises; every finding has
   `0 <= start < end`;
   `result.clear` equals `not result.findings`.
2. Embedding: for any text `t` from `st.text(alphabet=string.ascii_letters + " .,", max_size=80)`,
   `scan(t + " AKIAIOSFODNN7EXAMPLE " + t)` is not clear and its kinds include "aws_key".
3. Same for `"ghp_" + "a" * 36` (github_token) and `"-----BEGIN PRIVATE KEY-----"`
   (private_key), parametrized.
4. Zero-width hiding: inserting `"\u200b"` between every character of
   `"AKIAIOSFODNN7EXAMPLE"` is still caught.
5. A valid test card number `"4111 1111 1111 1111"` is caught as card_number; the same with
   one digit changed so Luhn fails is not caught as card_number.
6. `scan("x" * (MAX_CHARS + 1))` is not clear and its kinds include "too_large".
7. Emails at `example.com` are clear; `pat@gmail.com` is not (kind "email").
8. A known name passed in `known_names=("Pat Doe",)` is caught in any case ("PAT DOE").

