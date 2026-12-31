---
id: rfm3e-tests-that-fail
kind: fix
risk: R1
priority: 5
steps: 30
minutes: 25
data_class: public
depends_on: [rfm3ct-matrix-call]
allowed_paths:
  - src/aiplatform/jobs/scan_run.py
  - tests/aiplatform/test_rfm3_scan_runner.py
checks:
  - python -m pytest -q tests/aiplatform/test_rfm3_scan_runner.py --deselect tests/aiplatform/test_rfm3_scan_runner.py::TestCheckRunner::test_scan_batch_returns_record_and_incomplete
  - ruff check src/aiplatform/jobs/scan_run.py tests/aiplatform/test_rfm3_scan_runner.py
  - ruff format --check src/aiplatform/jobs/scan_run.py tests/aiplatform/test_rfm3_scan_runner.py
  - mypy --follow-imports=silent src/aiplatform/jobs/scan_run.py
  - pydoclint src/aiplatform/jobs/scan_run.py
---
# Make three scan runner tests able to fail

## Goal
Two faults in tests/aiplatform/test_rfm3_scan_runner.py. The script of both endless-output tests is a syntax error (`import sys; for ...`), so its traceback goes over the limit and nothing ever prints without end: with the size check in the wait loop removed, both still pass. And the test for the hidden environment variable looks in findings that can never hold the printed value: with the whole environment passed on, it still passes. The script gives the tests a real loop and a real diagnostic line. In src/aiplatform/jobs/scan_run.py it also lets `_kill_process_group` ignore `PermissionError`, which macOS raises when only finished processes are left in the group; its docstring already says so. Run this script:
```python
from pathlib import Path

edits = {
    "src/aiplatform/jobs/scan_run.py": [
        (
            "    Ignores ``ProcessLookupError`` and ``OSError``.\n",
            "    Ignores ``ProcessLookupError``, and the ``PermissionError`` macOS raises when only finished\n    processes are left in the group.\n",
            1,
        ),
        (
            "    with suppress(ProcessLookupError):\n",
            "    with suppress(ProcessLookupError, PermissionError):\n",
            1,
        ),
    ],
    "tests/aiplatform/test_rfm3_scan_runner.py": [
        (
            '        script = (\n            "import sys; "\n            "for _ in range(200): "\n            \'    print("A", end="", flush=True); \'\n            "    time.sleep(0.1)"\n        )\n',
            '        script = (\n            "import time\\n"\n            "for _ in range(200):\\n"\n            \'    print("A", end="", flush=True)\\n\'\n            "    time.sleep(0.1)\\n"\n        )\n',
            2,
        ),
        ('"A", end=""', '"A" * 20, end=""', 2),
        (
            '            "import os; "\n            \'val = os.environ.get("SECRET_TOKEN", "NOT_FOUND"); \'\n            "print(val); "\n            \'print("DONE"); \'\n            "import sys; sys.exit(0)"\n',
            '            "import os; "\n            \'val = os.environ.get("SECRET_TOKEN", "NOT_FOUND"); \'\n            \'print("src/a.py:1:1: E501 " + val)\'\n',
            1,
        ),
        (
            '        found = any("secret_value" in f.detail for f in findings)\n        assert not found, "SECRET_TOKEN leaked into command environment"\n',
            '        assert [f.title for f in findings] == ["NOT_FOUND"]\n',
            1,
        ),
    ],
}
for name, pairs in edits.items():
    path = Path(name)
    text = path.read_text()
    for old, new, times in pairs:
        assert text.count(old) == times, old
        text = text.replace(old, new)
    path.write_text(text)
```

The one deselected test needs main's `scan_batch.py`, which this branch does not have yet; the reviewer runs it after the merge. Do not change it.

## How to work
- Save each script below as a file in /tmp and run it from /work with `python3`. Each stops with an error when its old text is not found the expected number of times. Change a listed file only this way: never write an existing file out again with `cat >`.
- Then run the checks. When all pass, submit.

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
