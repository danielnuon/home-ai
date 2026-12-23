---
id: mr1-read-closes
kind: feature
risk: R2
priority: 9
steps: 60
minutes: 40
data_class: public
allowed_paths:
  - src/aiplatform/operations/finance_closes.py
  - tests/aiplatform/test_mr1_read_closes.py
checks:
  - python -m pytest -q tests/aiplatform/test_mr1_read_closes.py tests/aiplatform/test_operations_finance.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/operations/finance_closes.py tests/aiplatform/test_mr1_read_closes.py
  - ruff format --check src/aiplatform/operations/finance_closes.py tests/aiplatform/test_mr1_read_closes.py
  - mypy --follow-imports=silent src/aiplatform/operations/finance_closes.py
  - pydoclint src/aiplatform/operations/finance_closes.py
---
# Finance: list and read the filed monthly closes

## Goal
In src/aiplatform/operations/finance_closes.py write the bodies of `list_closes` and `read_close`, exactly as their docstrings say, and delete `_not_written`. Put the shared part (known principal, open the store, find the store's id, check it with `monthly_job.SAFE_ID`) in one private helper that returns the id or None. The folder must not be touched before that helper has returned. Import modules, not their UPPERCASE names: `from aiplatform.operations import finance_ops, monthly_job`.

## Tests
Create tests/aiplatform/test_mr1_read_closes.py. Build the store as tests/aiplatform/test_operations_finance.py does, and file closes in a tmp_path folder.
- Three months for `owner` come back newest first; 25 give 24; `read_close` gives the exact text.
- Another principal's close never shows: with ids `owner` and `mom`, a file `2026-01-mom.md` is not in the owner's list and `read_close("owner", ...)` for that month gives None.
- Without the step-up both raise FinanceStepUpError, also for a month that doesn't exist, and the folder is not read (monkeypatch `os.open` and `os.listdir` or pass a folder that raises).
- An unknown principal raises FinanceRefusedError. No store, a principal the store lacks, and a missing folder give no months and None.
- A store id that `SAFE_ID` refuses gives no months and None.
- Months `2026-13`, `2026-1`, `../2026-01`, `2026-01\n` and `""` give None.
- A symbolic link, a hard-linked file, a folder with that name, a FIFO (must not hang), 262,145 bytes and bytes that are not UTF-8 give None. `list_closes` leaves out the link and the folder, and names like `2026-01-owner.md.tmp` and `.2026-01-owner.md.tmp`.

## Read only these
- `cat src/aiplatform/operations/finance_closes.py`
- `sed -n '/^def needs_step_up/,/^def sources/p' src/aiplatform/operations/finance_ops.py`
- `sed -n 18,32p src/aiplatform/operations/monthly_job.py`
- `sed -n 1,80p tests/aiplatform/test_operations_finance.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are, and importing an UPPERCASE name into a pinned module changes its pin, so import the module instead. No network, no new packages, only made-up values.

## Done when
Every check above passes in /work. Then submit.
