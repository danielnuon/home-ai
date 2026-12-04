---
id: canonical-tests
kind: tests
allowed_paths:
  - tests/aiplatform/test_approval_gate_canonical.py
checks:
  - python -m pytest -q tests/aiplatform/test_approval_gate_canonical.py
  - ruff check tests/aiplatform/test_approval_gate_canonical.py
  - ruff format --check tests/aiplatform/test_approval_gate_canonical.py
---
# Add unit tests for the approval gate's canonical JSON and hashes

## Goal
`src/aiplatform/approval_gate/canonical.py` has no test file of its own. Add one.

## Do
Create `tests/aiplatform/test_approval_gate_canonical.py` with plain pytest functions (no
classes, no fixtures needed) covering:
1. `canonical_json` sorts keys at every nesting level and has no spaces: `{"b": 1, "a": {"d": 2, "c": 3}}` gives `b'{"a":{"c":3,"d":2},"b":1}'`.
2. `canonical_json` keeps non-ASCII text as UTF-8, not `\u` escapes (for example `"café"`).
3. `canonical_json` raises `ValueError` for `float("nan")` and `float("inf")` (use `pytest.raises` with `pytest.mark.parametrize`).
4. `action_hash` is the same for two dicts that differ only in key order, differs when one argument value changes, and is 64 lowercase hex characters.
5. `token_hash` equals `hashlib.sha256(token.encode()).hexdigest()` for a sample token and never equals the token itself.

Give the file a one-line module docstring that names spec 11.3, like the other test files, and a
one-line docstring on each test saying what it proves.

## Do not
Change any file other than the new test file. Do not change `canonical.py`.

## Done when
Every command under `checks` passes.
