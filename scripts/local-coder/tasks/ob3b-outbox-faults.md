---
id: ob3b-outbox-faults
kind: fix
risk: R2
priority: 4
steps: 50
minutes: 35
data_class: public
depends_on: [ob3-brain-outbox]
allowed_paths:
  - src/control_center/backends/outbox.py
  - tests/control_center/test_ob3b_outbox_faults.py
checks:
  - python -m pytest -q tests/control_center/test_ob3b_outbox_faults.py tests/control_center/test_ob3_brain_outbox.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/control_center/backends/outbox.py tests/control_center/test_ob3b_outbox_faults.py
  - ruff format --check src/control_center/backends/outbox.py tests/control_center/test_ob3b_outbox_faults.py
  - mypy --follow-imports=silent src/control_center/backends/outbox.py
  - pydoclint src/control_center/backends/outbox.py
---
# Brain's outbox: four faults in how a request is written

## Goal
Fix `Outbox.request` and `Outbox._drop` in src/control_center/backends/outbox.py. The review of ob3 found:
1. Text of only spaces or line breaks is accepted. "Not blank" means `text.strip()` is not empty.
2. Text that UTF-8 can't hold (`"a\ud800b"`) raises UnicodeEncodeError. Refuse it in `_validate_request` with `RefusedError("request text can't be saved")` and `from None`, so the text isn't in the error.
3. `os.write` may write only part of the bytes, and then half a request is handed over. Write in a loop until every byte is written.
4. The class docstring promises one lock per `Outbox` over the check and the write; there is none, so two requests at once can replace each other. Make `self._lock = threading.Lock()` in `__init__` and hold it in `_drop` from the `lexists` check to the end of the rename.
Also put the write and the rename in one `try`, so the cleanup and the ConflictError stand there once. Change nothing else.

## Tests
Create tests/control_center/test_ob3b_outbox_faults.py. Use tmp_path as the folder.
- " \n\t" is refused, and nothing is written.
- `"a\ud800b"` raises RefusedError, nothing is written, and `__cause__` is None.
- With `os.write` patched to write at most 3 bytes per call, the finished file holds every byte of "hello world é".
- `os.rename` patched to raise OSError: ConflictError, and the folder is empty.
- Two threads request the same item. Patch `os.fsync` to sleep 0.05 s first and start both with a `threading.Barrier`: exactly one succeeds, the other raises ConflictError with "already waiting", and the file holds the winner's text.

## Read only these
- `cat src/control_center/backends/outbox.py`
- `sed -n 1,40p src/control_center/backends/errors.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and constants stay as they are. No network, no new packages, only made-up values.

## Done when
All checks pass.
