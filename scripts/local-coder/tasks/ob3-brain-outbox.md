---
id: ob3-brain-outbox
kind: feature
risk: R2
priority: 4
steps: 70
minutes: 45
data_class: public
allowed_paths:
  - src/control_center/backends/outbox.py
  - tests/control_center/test_ob3_brain_outbox.py
checks:
  - python -m pytest -q tests/control_center/test_ob3_brain_outbox.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/control_center/backends/outbox.py tests/control_center/test_ob3_brain_outbox.py
  - ruff format --check src/control_center/backends/outbox.py tests/control_center/test_ob3_brain_outbox.py
  - mypy --follow-imports=silent src/control_center/backends/outbox.py
  - pydoclint src/control_center/backends/outbox.py
---
# Brain: hand a confirmed request to the queue

## Goal
In src/control_center/backends/outbox.py write the body of `Outbox.request`, exactly as its docstring says. Delete only that function's `_ = ...` and `_not_written(...)` lines and, where present, its `# noqa: DOC502 ...` comment. Leave `approve`, `cancel` and `_not_written` alone. Put the atomic write the class docstring describes in a private method `_drop(self, item, kind, text)` so the next task can reuse it.

## Tests
Create tests/control_center/test_ob3_brain_outbox.py. Use tmp_path as the folder.
- request writes <item>.request.md with the exact UTF-8 bytes, mode 0o644 even under umask 0o077, returns "queue/work/<item>/request.md" and leaves no other file.
- 16,000 characters pass and 16,001 are refused; blank text and a NUL are refused.
- Items "", "../x", "Idea-a", "-a", "idea-a\n" and 41 letters are refused; nothing is written, and the message doesn't hold the value.
- "idea-20260102-030405-a1b2c3" and "finding-0123456789abcdef" are accepted, and the finished file has one link (`st_nlink`).
- The same item twice raises ConflictError with "already waiting", and the first file keeps its bytes.
- A missing folder and `os.fsync` raising OSError (monkeypatch) raise ConflictError, and no .tmp- file is left.
- A symbolic link already at the final name is not followed or replaced.

## Read only these
- `cat src/control_center/backends/outbox.py`
- `sed -n 1,40p src/control_center/backends/errors.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and constants stay as they are. No network, no new packages, only made-up values.

## Done when
All checks pass.
