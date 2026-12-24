---
id: ob1-read-checked
kind: feature
risk: R2
priority: 4
steps: 40
minutes: 35
data_class: public
depends_on: [ob1b-checked-json]
allowed_paths:
  - scripts/local-coder/outbox.py
  - tests/aiplatform/test_ob1_read_checked.py
checks:
  - python -m pytest -q tests/aiplatform/test_ob1_read_checked.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/outbox.py tests/aiplatform/test_ob1_read_checked.py
  - ruff format --check scripts/local-coder/outbox.py tests/aiplatform/test_ob1_read_checked.py
  - mypy --follow-imports=silent scripts/local-coder/outbox.py
  - pydoclint scripts/local-coder/outbox.py
---
# Queue: check one file from Brain's outbox

## Goal
Write the body of `read_checked` in scripts/local-coder/outbox.py, exactly as its docstring says. Two helpers are already there: `_read_text(path)` opens and reads the file safely, and `_checked_json(text, keys)` checks the JSON. Use them and don't change them. Order: raise ValueError "unknown kind" when `kind` is not in `KINDS`; read the text; for "request.md" raise ValueError "blank" when `text.strip()` is empty, "too long" above `MAX_REQUEST_CHARS` characters and "holds a NUL" for "\x00", else return the text; for "approved.json" call `_checked_json` with version and digest, for "cancelled.json" with version alone.
Delete only that function's `_ = ...` and `_not_written(...)` lines and its `# noqa: DOC502 ...` comment. If pydoclint then reports DOC502 or DOC503 for it, put the noqa comment back. Leave `_not_written` and `collect` alone.

## Tests
Create tests/aiplatform/test_ob1_read_checked.py. Copy the `LOCAL_CODER` and `sys.path.insert` lines of tests/aiplatform/test_factory_contracts.py, then `import outbox`. Use tmp_path for files.
- A request with spaces and line breaks around it comes back unchanged. So does one of exactly 16,000 four-byte characters.
- 16,001 characters, " \n\t" and a text with a NUL raise ValueError.
- A good approved.json comes back compact with a newline; so does a good cancelled.json. An approval sent as "cancelled.json" and a cancel sent as "approved.json" raise ValueError.
- An unknown kind raises ValueError without opening the file (the path doesn't exist).
- A symbolic link raises OSError, a hard-linked file ValueError.
- A request that holds "marker-word" and is too long: the message doesn't hold "marker-word".

## Read only these
- `sed -n '/^from pathlib/,/^def collect/p' scripts/local-coder/outbox.py`
- `sed -n 1,25p tests/aiplatform/test_factory_contracts.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and constants stay as they are. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
