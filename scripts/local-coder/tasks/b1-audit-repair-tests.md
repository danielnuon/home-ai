---
id: b1-audit-repair-tests
kind: tests
allowed_paths:
  - tests/aiplatform/test_audit_repair.py
checks:
  - python -m pytest -q tests/aiplatform/test_audit_repair.py
  - ruff check tests/aiplatform/test_audit_repair.py
  - ruff format --check tests/aiplatform/test_audit_repair.py
---
# Add tests for the audit log's torn-tail repair

## Goal
`repair_torn_tail` in `src/aiplatform/audit_logger/log.py` and the `repair` command in
`src/aiplatform/audit_logger/__main__.py` are new and have no tests.

## How to work
- Read only: `sed -n 80,200p src/aiplatform/audit_logger/log.py` (the new code is at the end of
  the file), `cat src/aiplatform/audit_logger/__main__.py`, and
  `sed -n 1,60p tests/aiplatform/test_audit_logger.py` to see the style. Do not read other files.
- Write the file in two parts (`cat <<'EOF' > file`, then `>>`), running pytest after each.
- Never wrap lines by hand: finish with `ruff format <file>` and `ruff check --fix <file>`.

## Do
Create `tests/aiplatform/test_audit_repair.py` with a one-line module docstring naming R-47 and
spec 10.10. Imports:

```python
import json
import os
import stat
from pathlib import Path

import pytest

from aiplatform.audit_logger.__main__ import main as audit_main
from aiplatform.audit_logger.chain import Anchor, verify_file
from aiplatform.audit_logger.log import (
    AuditLog,
    ChainBrokenError,
    RepairRefusedError,
    repair_torn_tail,
)

TORN = b'{"seq":3,"event":"half'


def clock() -> str:
    """A fixed time, so the kept file's name is known."""
    return "2026-12-04T10:00:00Z"


def two_records(path: Path) -> AuditLog:
    """A log holding two records, closed; returns it for its anchor."""
    log = AuditLog(path, clock=clock)
    log.append("svc", {"event": "one"})
    log.append("svc", {"event": "two"})
    log.close()
    return log


def tear(path: Path) -> None:
    """Append a last line with no newline, as a crash mid-write leaves."""
    with path.open("ab") as f:
        f.write(TORN)
```

Tests (plain functions using pytest's `tmp_path`, each with a one-line docstring):
1. After `two_records` and `tear`, `AuditLog(path)` raises `ChainBrokenError`; after
   `repair_torn_tail(path, clock=clock)`, `verify_file(path).ok` is true, `AuditLog(path)` opens
   (close it), and the returned record has `seq == 3`, `event == "audit.repair"`,
   `result == "torn_tail_cut"`.
2. The torn bytes are kept: `tmp_path / "audit.log.torn-2026-12-04T100000Z"` holds exactly `TORN`
   and its mode is `0o600` (`stat.S_IMODE(os.stat(p).st_mode)`). Name the log `audit.log`.
3. The record's `detail` names the byte count and hash: it contains `str(len(TORN))` and
   `hashlib.sha256(TORN).hexdigest()` (add `import hashlib`), and `target` is the kept file's name.
4. An anchor taken before the tear still checks after the repair: take
   `a = log.anchor()` from `two_records`, then after tear and repair,
   `verify_file(path, Anchor(a["seq"], a["sha256"])).ok` is true.
5. Refused when there is nothing to repair: on an untouched two-record log,
   `repair_torn_tail` raises `RepairRefusedError` and the file's bytes are unchanged.
6. Refused when the file is missing (`tmp_path / "none.log"`).
7. Refused when an earlier line is broken: write the two records, change the first line's
   `"one"` to `"ONE"` in the file bytes, then tear; `RepairRefusedError` is raised, the file
   bytes are unchanged and no `*.torn-*` file exists (`list(tmp_path.glob("*.torn-*")) == []`).
8. The command line: after tear, `audit_main(["repair", str(path)])` returns 0 and prints JSON
   whose `event` is `"audit.repair"` (use `capsys`, `json.loads(capsys.readouterr().out)`); run it
   again and it returns 1 with `"repair refused"` in `capsys.readouterr().err`.

## Do not
Change any file other than the new test file. Do not change `log.py` or `__main__.py`.

## Done when
Every command under `checks` passes.
