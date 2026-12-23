---
id: mh3-case-file
kind: feature
risk: R2
priority: 7
steps: 75
minutes: 45
data_class: public
depends_on: [mh2-fix-item]
allowed_paths:
  - scripts/local-coder/main_heal.py
  - tests/aiplatform/test_mh3_case_file.py
checks:
  - python -m pytest -q tests/aiplatform/test_mh3_case_file.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/main_heal.py tests/aiplatform/test_mh3_case_file.py
  - ruff format --check scripts/local-coder/main_heal.py tests/aiplatform/test_mh3_case_file.py
  - mypy --follow-imports=silent scripts/local-coder/main_heal.py
  - pydoclint scripts/local-coder/main_heal.py
---
# Heal main: keep the case

## Goal
Write the bodies of `read_case`, `save_case`, `close_case` and `past_cases` in scripts/local-coder/main_heal.py, exactly as their docstrings say. Read files with `os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)` and check `stat.S_ISREG`, the way `work_items.read_file` does. Check the types strictly: a bool is no int, `jobs` is a list of strings, `opened` and `since` are ISO times with a zone. Append to `CLOSED` with `os.open(..., os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600)`. Delete only each function's `_ = ...` and `_not_written(...)` lines and, where present, the `# noqa: DOC502 ...` comment; keep `_not_written` for the other stubs.

## Tests
Create tests/aiplatform/test_mh3_case_file.py.
Import the module as tests/aiplatform/test_factory_contracts.py does: copy its `LOCAL_CODER` and `sys.path.insert` lines, then `import main_heal`. Use tmp_path and made-up ids.
- `save_case` then `read_case` gives the same object, `heal` is made, and no temporary file is left. A `heal` that is a symbolic link: OSError, and nothing is written behind it.
- `read_case` gives None for: no file, a symbolic link, a folder, 16,385 bytes, broken JSON, a list, a missing key, an extra key, `version` 2, `version` True, `step` "other", `jobs` "lint", `opened` or `since` without a zone.
- `close_case`: "rerun" is recorded as "flaky", "parked" as "parked", "fix" as "healed" or "cleared" with `drop_item` patched to True and False; the line has exactly the documented keys; `CASE` is gone. "waiting" leaves no line and no `CASE`. A second close adds a second line.
- `past_cases`: two good lines among a flaky one, a broken one, a list and one without a zone give two rows; the times are aware and `open` is False. 205 lines give the last 200. No file and a symbolic link give [].
- `heal.limits_ok(past_cases(queue), <signature>, now)` is False after three cases of one signature that had a fix, opened within 48 hours, and True after three flaky ones.

## Read only these
- `sed -n '/^def read_case(/,/^def watch(/p' scripts/local-coder/main_heal.py`
- `sed -n '/^CASE/,/^DEADLINE/p' scripts/local-coder/main_heal.py`
- `sed -n '/^def read_file(/,/^def write_file(/p' scripts/local-coder/work_items.py`
- `sed -n '/^def limits_ok(/,/^def _none(/p' scripts/local-coder/heal.py`
- `sed -n 1,25p tests/aiplatform/test_factory_contracts.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and constants stay as they are. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
