---
id: pf2b-older-preflight-test
kind: tests
risk: R0
priority: 0
steps: 20
minutes: 15
data_class: public
depends_on: [pf2-preflight-folder]
allowed_paths:
  - tests/aiplatform/test_pf1g_preflight_base.py
checks:
  - python -m pytest -q tests/aiplatform/test_pf1g_preflight_base.py tests/aiplatform/test_pf2_preflight_folder.py tests/aiplatform/test_pf1_baseline_checks.py tests/aiplatform/test_pf1f_baseline_fixes.py
  - sh -c "ruff check tests/aiplatform/test_pf1g_preflight_base.py"
  - sh -c "ruff format --check tests/aiplatform/test_pf1g_preflight_base.py"
---
# Queue: an older test of the baseline check needs the new folder

## Goal
`preflight` now makes its clone inside `run.TASKS`. The made-up `run` module in this test file has no `TASKS`, so two tests fail. Give it one. Run this script:
```python
from pathlib import Path

path = Path("tests/aiplatform/test_pf1g_preflight_base.py")
text = path.read_text()
old = """def _setup_task_queue(monkeypatch: pytest.MonkeyPatch) -> Any:
"""
new = """def _setup_task_queue(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Any:
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """            "IMAGE": "fake-image",
"""
new = """            "IMAGE": "fake-image",
            "TASKS": tmp_path / "work",
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
```

## How to work
- Save each script below as a file in /tmp and run it from /work with `python3`. Each stops with an error when its old text is not found exactly once. Change a listed file only this way: never write an existing file out again with `cat >`, because you have not read all of it.
- A docstring's first line is one whole sentence on that line. When ruff names D205, shorten the sentence.
- After each step run the checks. When all pass, submit.

## Tests

No new test: the two failing tests must pass again.

## Read only these
- `sed -n '/^def _setup_task_queue/,/return tq/p' tests/aiplatform/test_pf1g_preflight_base.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
