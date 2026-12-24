---
id: ob1b-checked-json
kind: feature
risk: R2
priority: 4
steps: 50
minutes: 35
data_class: public
depends_on: [ob1a-read-file]
allowed_paths:
  - scripts/local-coder/outbox.py
  - tests/aiplatform/test_ob1b_checked_json.py
checks:
  - python -m pytest -q tests/aiplatform/test_ob1b_checked_json.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/outbox.py tests/aiplatform/test_ob1b_checked_json.py
  - ruff format --check scripts/local-coder/outbox.py tests/aiplatform/test_ob1b_checked_json.py
  - mypy --follow-imports=silent scripts/local-coder/outbox.py
  - pydoclint scripts/local-coder/outbox.py
---
# Queue: check an approval's JSON

## Goal
Add two private functions to scripts/local-coder/outbox.py, above `read_checked`, each with a docstring. Leave `_read_text`, `read_checked`, `collect` and `_not_written` alone.
1. `_no_repeats(pairs: list[tuple[str, object]]) -> dict[str, object]`: the pairs as a dict; a repeated key raises ValueError "repeated key".
2. `_checked_json(text: str, keys: frozenset[str]) -> str`: `json.loads(text, object_pairs_hook=_no_repeats)`. A ValueError or RecursionError from it becomes ValueError "not valid JSON" `from None`. Then raise ValueError "wrong fields" unless the value is a dict with exactly `keys`; "wrong version" unless `type(value["version"]) is int` and it is 1; and, when "digest" is in `keys`, "wrong digest" unless it is a str and `re.fullmatch("[0-9a-f]{64}", ...)` matches. Return `json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n"`.

## Tests
Create tests/aiplatform/test_ob1b_checked_json.py. Copy the `LOCAL_CODER` and `sys.path.insert` lines of tests/aiplatform/test_factory_contracts.py, then `import outbox`. Use tmp_path for files.
Below, BOTH is `frozenset({"version", "digest"})` and ONE is `frozenset({"version"})`.
- `{ "version" : 1, "digest": "<64 a's>" }` with BOTH comes back compact, sorted and with one newline. `{"version": 1}` with ONE too.
- With BOTH, each raises ValueError: version 2, version true, version 1.0, version "1", a missing key, an extra key, a digest of 63 digits, one in upper case, one that ends in "\n" inside the string, digest 5, a list, null.
- A repeated `digest` key raises ValueError, also when both values are the same.
- 50,000 `[` characters raise ValueError and not RecursionError.
- `{"version": 1, "marker-word": 2}` and `marker-word` as bad JSON: the message doesn't hold "marker-word", and `type(error) is ValueError`. For bad JSON `__suppress_context__` is True.

## Read only these
- `sed -n '/^from pathlib/,/^def read_checked/p' scripts/local-coder/outbox.py`
- `sed -n 1,25p tests/aiplatform/test_factory_contracts.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and constants stay as they are. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
