---
id: wk2b-status-keeps-export
kind: fix
risk: R1
priority: 5
steps: 45
minutes: 40
data_class: public
replaces: [wk2-workers-in-export]
depends_on: [wk2a-export-workers]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_wk2b_status_keeps_export.py
checks:
  - python -m pytest -q tests/aiplatform/test_wk2b_status_keeps_export.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_wk2b_status_keeps_export.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_wk2b_status_keeps_export.py
---
# `task_queue.py status` must not rewrite Brain's export

## Goal
`status` builds its own queue, which doesn't know the worker count, and rewrites `queue.json`. The
count would vanish from Brain's Jobs page while a supervisor runs.

## Read only these
- `grep -n "^def main" -A14 scripts/local-coder/task_queue.py`

## Do
1. In `main`, replace `q = Queue(args.root, EXPORT_DIR)` with:
   ```python
   # Only the supervisor writes Brain's export: `status` doesn't know the worker count.
   q = Queue(args.root, None if args.command == "status" else EXPORT_DIR)
   ```
2. Create the test file with exactly this, then run the checks:
   ```python
   """Test that the queue's status command leaves Brain's export alone (wk2b)."""

   import sys
   from pathlib import Path

   import pytest

   sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
   import task_queue as tq


   def test_status_leaves_the_export_unchanged(
       tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
   ) -> None:
       """The supervisor's report survives a status run, which still prints the queue."""
       export = tmp_path / "export"
       export.mkdir()
       report = export / "queue.json"
       report.write_text('{"workers": 4}')
       monkeypatch.setattr(tq, "EXPORT_DIR", export)
       monkeypatch.setattr(sys, "argv", ["task_queue.py", "status", "--root", str(tmp_path / "q")])
       tq.main()
       assert report.read_text() == '{"workers": 4}'
       assert capsys.readouterr().out.strip()
   ```

## Do not
Change anything else in `main`. Add no other tests.

## Done when
Every check above passes in /work. Change only the listed paths. Then submit.
