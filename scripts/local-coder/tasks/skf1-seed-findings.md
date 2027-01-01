---
id: skf1-seed-findings
kind: feature
risk: R2
priority: 8
steps: 20
minutes: 20
data_class: public
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_sf1_seed_findings.py
checks:
  - python -c "import hashlib, pathlib; assert hashlib.sha256(pathlib.Path('tests/aiplatform/test_sf1_seed_findings.py').read_bytes()).hexdigest() == '48505024b7cd2263649ca67c3a8c927793182d6296f090df8dde9da0841dc147'"
  - python -m pytest -q tests/aiplatform/test_sf1_seed_findings.py tests/aiplatform/test_se5_store_seed_result.py tests/aiplatform/test_se5_result_failure.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_sf1_seed_findings.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_sf1_seed_findings.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: keep what the reviewer said about a planted bug

## Goal
This is a finished edit. A review of a planted bug keeps only whether the bug was caught, so nobody can see why a catch was missed. Keep the findings on the review's own task, under `seed_review`. They are about public code, and Brain's export doesn't include them.

## Step 1
Run exactly this:

```bash
python - <<'EOF_SF1'
path = "scripts/local-coder/task_queue.py"
text = open(path).read()
old = """                self.save(task, "cancelled", task["note"])
                return True
        task.update(state="done" if outcome.get("ok")"""
new = """                self.save(task, "cancelled", task["note"])
                return True
            else:
                # Its own key: known-bug reviews stay out of the frontier comparison.
                task["seed_review"] = record
        task.update(state="done" if outcome.get("ok")"""
assert text.count(old) == 1
open(path, "w").write(text.replace(old, new))
EOF_SF1
```

## Step 2
Run exactly this:

```bash
cat > tests/aiplatform/test_sf1_seed_findings.py <<'EOF_SF1'
"""What the reviewer said about a planted bug stays on the review's own task (sf1)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq

from tests.aiplatform import test_se5_result_failure as fx

NAME = "rv-daily-20260102-1"
SAID = {"file": "src/made_up.py", "line": 7, "severity": "blocking", "why": "a made-up reason"}


def finished(monkeypatch: pytest.MonkeyPatch, root: Path) -> tq.Queue:
    """A queue after one review of a planted bug that made one finding."""
    q = fx._queue_with_seed(root)
    fx._agent(monkeypatch, root, fx.patch(fx._verdict_text("changes", [SAID], [])))
    q.finish(q.load(NAME), tq.review_attempt(q.load(NAME), q, root / "log", {}))
    return q


def test_the_findings_are_kept_on_the_review(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The task has the findings, and not under the key the frontier comparison reads."""
    task = finished(monkeypatch, tmp_path).load(NAME)
    assert task["state"] == "done"
    assert task["seed_review"]["findings"] == [SAID]
    assert "local_review" not in task


def test_the_results_file_still_holds_no_text(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The line for the brake says only whether the bug was caught."""
    q = finished(monkeypatch, tmp_path)
    assert "made-up" not in (q.root / "seeded-reviews.jsonl").read_text()


def test_brain_gets_no_findings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The export for Brain leaves them out."""
    q = finished(monkeypatch, tmp_path)
    task = q.load(NAME)
    seen = tq.export_task(task, {NAME: task}, q, tq.Hiding({NAME: task}, set(), b"salt", {}))
    assert seen["id"] == NAME
    assert SAID["why"] not in str(seen)
EOF_SF1
```

## Step 3
Run the checks. If the first one fails, the test was copied wrong: run step 2 again. If a test fails, change nothing else and say which one in your last message.

## Boundaries
Only the listed paths. No network, no new packages.

## Done when
All checks pass. Then submit.
