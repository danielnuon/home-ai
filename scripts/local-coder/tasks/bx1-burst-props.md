---
id: bx1-burst-props
kind: test
priority: 31
steps: 90
minutes: 40
data_class: public
allowed_paths:
  - tests/aiplatform/test_burst_props.py
checks:
  - python -m pytest -q tests/aiplatform/test_burst_props.py
  - ruff check tests/aiplatform/test_burst_props.py
  - ruff format --check tests/aiplatform/test_burst_props.py
---
# Property tests for the burst decision

## Goal
Spec v2 §4.4: `aiplatform.inference.burst.decide` gates every prompt that could go to a free
external model. Add property tests in a new file `tests/aiplatform/test_burst_props.py`.

## How to work
- Read ONLY `sed -n 1,135p src/aiplatform/inference/burst.py`. Do not read other files.
- Write tests only. Do not change any file under `src/`. If a test you wrote fails
  because the code is wrong, keep the test, mark it `@pytest.mark.xfail(strict=True,
  reason="...")` with the reason in one line, and say so in your final message.
- Every test function has a one-line docstring and `-> None`. Use plain `assert`.
- Tests must check real values (exact results), not just "no exception" or "is a list".
- Run `ruff format` on your test file before finishing.

## Tests (about 7)
Build `Endpoint(name="t", url="https://x.example/v1", model="m", retention=r,
terms_checked=d, enabled=e)` and `Request(endpoint, data_class, workspace_allows, prompt,
today=date(2026, 12, 17))`.
1. `@given` over enabled, retention ("zdr"/"unknown"/anything else as a string), terms age
   0..400 days, data_class in ("public", "internal", "restricted", "secret"),
   workspace_allows, and prompt "hello": `decide` is allowed ONLY when enabled, class is
   public, or class is internal with workspace_allows, retention "zdr" and terms age <= 90.
2. Restricted is never allowed, for any other inputs.
3. A disabled endpoint gives reason "disabled" whatever else is set.
4. An unknown class gives "unknown_class".
5. Internal with terms 91 days old gives "endpoint_not_zdr"; 90 days is allowed.
6. An allowed setup with a prompt holding `"AKIAIOSFODNN7EXAMPLE"` gives a reason starting
   "scrubber:" and `allowed` False.
7. Decision order: a disabled endpoint with a restricted class says "disabled" (first check
   wins).

