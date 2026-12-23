---
id: ob1-read-checked
kind: feature
risk: R2
priority: 4
steps: 70
minutes: 45
data_class: public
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
Write the body of `read_checked` in scripts/local-coder/outbox.py, exactly as its docstring says. Delete only that function's `_ = ...` and `_not_written(...)` lines and, where present, its `# noqa: DOC502 ...` comment. Leave `_not_written` and `collect` alone. Use `os.open`, `os.fstat`, `stat.S_ISREG` and `os.read` in a loop until end of file or `MAX_BYTES + 1` bytes, and close the descriptor in `finally`. Use `json.loads` with an `object_pairs_hook` that raises ValueError on a repeated key; turn `RecursionError` into ValueError. Small private helpers are fine.

## Tests
Create tests/aiplatform/test_ob1_read_checked.py. Load the module by path as `_load` does in the file below. Use tmp_path.
- A good request comes back unchanged, also one of exactly 16,000 four-byte characters.
- 16,001 characters, blank text, a NUL and broken UTF-8 raise ValueError.
- `{"digest": "<64 a's>", "version": 1}` with odd spacing comes back compact with sorted keys and a newline; cancelled works the same way.
- Refused for approved.json: version 2, version true, version 1.0, a missing or extra key, an upper-case or 63-digit digest, a digest with a trailing newline, a list, a repeated `digest` key, deeply nested JSON (50,000 `[`).
- A symbolic link raises OSError. A hard-linked file, a folder and a file of MAX_BYTES + 1 bytes raise ValueError. A FIFO raises ValueError and does not hang.
- An unknown kind raises ValueError. No ValueError message contains a marker word placed in the content. For the bytes b"\xff" and for bad JSON the error is a plain ValueError (`type(error) is ValueError`) with no byte value in its text and `__suppress_context__` true.

## Read only these
- `cat scripts/local-coder/outbox.py`
- `sed -n '/^def _load/,/^def _contract/p' tests/aiplatform/test_factory_contracts.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and constants stay as they are. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
