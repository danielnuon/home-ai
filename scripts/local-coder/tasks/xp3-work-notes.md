---
id: xp3-work-notes
kind: feature
risk: R2
priority: 4
steps: 20
minutes: 20
data_class: public
depends_on: [xp2-export-redaction]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_xp3_work_notes.py
checks:
  - python -m pytest -q tests/aiplatform/test_xp3_work_notes.py tests/aiplatform/test_xp2_export_redaction.py tests/aiplatform/test_wp4_export_items.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_xp3_work_notes.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_xp3_work_notes.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue: hide private jobs in the requests' notes

## Goal
`queue.json` already leaves out a private job's id and title. `work.json`, which Brain reads for the requests, still carries the notes as they are; now both follow one rule. The work below is finished and tested: apply it exactly and change nothing else. Never write a file named in the script as a whole.

## Step 1
Save this as /tmp/edit.py and run `python3 /tmp/edit.py` once from the repository's top folder. It prints nothing.
```python
"""Apply the finished edit once."""

from pathlib import Path

EDITS = [
    (
        "scripts/local-coder/task_queue.py",
        r"""lambda: work | {"items": work_items.view(self.root)})""",
        r"""lambda: work | {"items": request_rows(self.root, tasks)})""",
    ),
    (
        "scripts/local-coder/task_queue.py",
        r"""def export_task(task: Task,""",
        r'''def request_rows(root: Path, tasks: list[Task]) -> list[dict[str, Any]]:
    """The work items for Brain, their notes without any private job's id or title.

    The requirements stay as they are, because the Owner's approval names their digest. When the
    queue's key can't be trusted the notes are left empty and the items are still shown.
    """
    rows = work_items.view(root)
    try:
        hide = hiding(root, tasks)
    except OSError:
        return [row | {"note": ""} for row in rows]
    return [row | {"note": clean_note(hide.text(row["note"]))} for row in rows]


def export_task(task: Task,''',
    ),
]
for name, old, new in EDITS:
    path = Path(name)
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, name
    path.write_text(text.replace(old, new), encoding="utf-8")
```

## Step 2
Write tests/aiplatform/test_xp3_work_notes.py with this text.
```python
"""A private job's words stay out of the requests' notes for Brain too (xp3)."""

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq

SHOWN = "# What will be built\nNear zq-private-7.\n"


@pytest.fixture
def q(tmp_path: Path) -> Any:
    """A queue with one private job and one request whose note names it."""
    out = tmp_path / "export"
    out.mkdir()
    queue = tq.Queue(tmp_path / "q", None)
    job = tq.new_task("zq-private-7", {"data_class": "restricted"}, None)
    queue.save(job | {"title": "Zebra quartz ledger review"}, "queued")
    folder = queue.root / "work" / "idea-1"
    folder.mkdir(parents=True)
    note = "ZQ-private-7 failed: Zebra quartz ledger review. " + "x" * 500
    state = {"version": 1, "state": "parked", "note": note, "updated": tq.now()}
    (folder / "state.json").write_text(json.dumps(state))
    (folder / tq.work_items.SHOWN).write_text(SHOWN)
    queue.export_dir = out
    return queue


def item(q: Any) -> dict[str, Any]:
    """The request as Brain reads it, after a write of the status."""
    q.write_status()
    [found] = json.loads((q.export_dir / "work.json").read_text())["items"]
    assert isinstance(found, dict)
    return found


def test_the_note_names_no_private_job(q: Any) -> None:
    """Its id and title are replaced before the note is cut to length."""
    note = item(q)["note"]
    privacy = tq.export_privacy
    neutral = privacy.neutral_id("zq-private-7", privacy.load_salt(q.root))
    assert note.startswith(f"{neutral} failed: {privacy.PRIVATE_TITLE}. xxx")
    assert len(note) == tq.EXPORT_TEXT_CAP


def test_the_rest_stays(q: Any) -> None:
    """The requirements still match their digest, which the Owner's approval sends back."""
    found = item(q)
    assert (found["id"], found["state"]) == ("idea-1", "parked")
    assert found["requirements"] == SHOWN
    assert found["digest"] == hashlib.sha256(SHOWN.encode()).hexdigest()


def test_without_its_key_the_note_is_empty(q: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """The request is still shown, so it can be approved or cancelled."""

    def fail(_root: Path) -> bytes:
        raise OSError("wrong size")

    monkeypatch.setattr(tq.export_privacy, "load_salt", fail)
    found = item(q)
    assert (found["note"], found["state"], found["requirements"]) == ("", "parked", SHOWN)
```

## Step 3
Run the checks above. If one fails, compare your file with the text here first; a copying slip is the likely cause.

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never edit a pin test. This handles private data: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
