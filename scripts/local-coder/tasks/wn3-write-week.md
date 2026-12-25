---
id: wn3-write-week
kind: feature
risk: R2
priority: 5
steps: 20
minutes: 20
data_class: public
depends_on: [wn2-numbers]
allowed_paths:
  - scripts/local-coder/weekly_numbers.py
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_wn3_write_week.py
checks:
  - python -m pytest -q tests/aiplatform/test_wn3_write_week.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_su3_restart_exit.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/weekly_numbers.py scripts/local-coder/task_queue.py tests/aiplatform/test_wn3_write_week.py
  - ruff format --check scripts/local-coder/weekly_numbers.py scripts/local-coder/task_queue.py tests/aiplatform/test_wn3_write_week.py
  - mypy --follow-imports=silent scripts/local-coder/weekly_numbers.py
  - pydoclint scripts/local-coder/weekly_numbers.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
  - pydoclint scripts/local-coder/task_queue.py
---
# Weekly numbers: once a week from the queue

## Goal
Write the body of `write` in scripts/local-coder/weekly_numbers.py, the last stub, and let the queue call it when it stops. The work below is finished and tested: apply it exactly and change nothing else. Never write a file named in the script as a whole.

## Step 1
Save this as /tmp/edit.py and run `python3 /tmp/edit.py` once from the repository's top folder. It prints nothing.
```python
"""Apply the finished edit once."""

from pathlib import Path

EDITS = [
    (
        "scripts/local-coder/weekly_numbers.py",
        r"""import json
import math
""",
        r"""import datetime as dt
import json
import math
""",
    ),
    (
        "scripts/local-coder/weekly_numbers.py",
        r"""from typing import Any, NoReturn
""",
        r"""from typing import Any
""",
    ),
    (
        "scripts/local-coder/weekly_numbers.py",
        r'''def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


''',
        r"""""",
    ),
    (
        "scripts/local-coder/weekly_numbers.py",
        r'''    """  # noqa: DOC502 the queue task writing the body raises it
    _ = root, now
    _not_written("wn3-write-week")
''',
        r'''    """
    import main_heal
    import work_items

    today = now.astimezone(dt.UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    end = today - timedelta(days=today.weekday())
    folder = root / FOLDER
    if folder.is_symlink():
        raise OSError(f"{FOLDER} is a symbolic link")
    file = folder / f"{end - timedelta(days=1):%G-W%V}.json"
    if file.exists():
        return False
    attempts, samples, closed = (
        tail_rows(root / name) for name in ("metrics.jsonl", "occupancy.jsonl", main_heal.CLOSED)
    )
    figures = numbers(attempts, samples, closed, end)
    text = json.dumps(figures, indent=2, allow_nan=False) + "\n"
    folder.mkdir(exist_ok=True)
    work_items.write_file(root / PAGE, page(figures))
    work_items.write_file(file, text)
    return True
''',
    ),
    (
        "scripts/local-coder/task_queue.py",
        r"""import verify_gates
""",
        r"""import verify_gates
import weekly_numbers
""",
    ),
    (
        "scripts/local-coder/task_queue.py",
        r'''signal supervisor to restart."""
    q.write_status()
''',
        r'''signal supervisor to restart."""
    # The queue stops many times a day, so this is often enough for a page a week.
    try:
        weekly_numbers.write(q.root, datetime.datetime.now(datetime.UTC))
    except Exception as err:  # noqa: BLE001 (a page must never stop the queue)
        q.log(f"weekly numbers failed: {type(err).__name__}")
    q.write_status()
''',
    ),
]
for name, old, new in EDITS:
    path = Path(name)
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, name
    path.write_text(text.replace(old, new), encoding="utf-8")
```

## Step 2
Write tests/aiplatform/test_wn3_write_week.py with this text.
```python
"""Weekly numbers: once a week from the queue (wn3)."""

import importlib.util
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))
import main_heal  # noqa: E402
import weekly_numbers  # noqa: E402
import work_items  # noqa: E402

_SPEC = importlib.util.spec_from_file_location("task_queue", LOCAL_CODER / "task_queue.py")
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)

WEDNESDAY = datetime(2026, 12, 23, 12, tzinfo=UTC)
MARKER = "made-up-marker"


@pytest.fixture
def root(tmp_path: Path) -> Path:
    """A queue folder with one row in each file, all in the week to 2026-12-21."""
    root = tmp_path / "q"
    (root / main_heal.CLOSED).parent.mkdir(parents=True)
    day = "2026-12-20T10:00:00+00:00"
    rows: dict[str, dict[str, Any]] = {
        "metrics.jsonl": {"time": day, "result": "review", "wall_s": 60},
        "occupancy.jsonl": {"time": day, "running": 1, "ready": 0, "eligible": 0},
        main_heal.CLOSED: {"closed": day, "state": "healed"},
    }
    for name, row in rows.items():
        (root / name).write_text(json.dumps(row) + "\n")
    return root


def weeks(root: Path) -> list[str]:
    """Everything in the folder of the weeks."""
    return sorted(path.name for path in (root / weekly_numbers.FOLDER).iterdir())


def test_the_week_that_ended(root: Path) -> None:
    """All three files are read, and a second call in the week changes nothing."""
    assert weekly_numbers.write(root, WEDNESDAY) is True
    file, page = root / "weekly" / "2026-W51.json", root / weekly_numbers.PAGE
    figures = json.loads(file.read_text())
    assert figures["end"] == "2026-12-21T00:00:00+00:00"
    assert (figures["totals"]["review"], figures["occupancy"]["active"]) == (1, 1)
    assert figures["heals"] == {"healed": 1}
    assert page.read_text() == weekly_numbers.page(figures)
    page.write_text("kept")
    assert weekly_numbers.write(root, datetime(2026, 12, 27, 23, 59, tzinfo=UTC)) is False
    assert (page.read_text(), weeks(root)) == ("kept", ["2026-W51.json"])


@pytest.mark.parametrize(
    ("now", "name"),
    [
        ("2026-12-28T00:00:00+00:00", "2026-W52.json"),
        ("2026-12-28T01:00:00+02:00", "2026-W51.json"),
        ("2027-01-05T09:30:15.5+00:00", "2026-W53.json"),
    ],
)
def test_the_name_of_the_week(root: Path, now: str, name: str) -> None:
    """The ISO week of the Sunday before, in UTC."""
    assert weekly_numbers.write(root, datetime.fromisoformat(now)) is True
    assert weeks(root) == [name]
    assert "T00:00:00+00:00" in json.loads((root / "weekly" / name).read_text())["end"]


def test_an_interrupted_run_is_done_again(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The JSON comes last, so without it the week is not done."""
    real = work_items.write_file

    def full(path: Path, text: str) -> None:
        """A disk that is full after the page."""
        if path.suffix == ".json":
            raise OSError(MARKER)
        real(path, text)

    monkeypatch.setattr(work_items, "write_file", full)
    with pytest.raises(OSError):
        weekly_numbers.write(root, WEDNESDAY)
    assert ((root / weekly_numbers.PAGE).exists(), weeks(root)) == (True, [])
    monkeypatch.setattr(work_items, "write_file", real)
    assert weekly_numbers.write(root, WEDNESDAY) is True
    assert weeks(root) == ["2026-W51.json"]


def test_a_linked_folder_is_refused(root: Path, tmp_path: Path) -> None:
    """Nothing is written behind it, nor beside it."""
    (tmp_path / "outside").mkdir()
    (root / weekly_numbers.FOLDER).symlink_to(tmp_path / "outside")
    with pytest.raises(OSError):
        weekly_numbers.write(root, WEDNESDAY)
    assert os.listdir(tmp_path / "outside") == []
    assert not (root / weekly_numbers.PAGE).exists()


def test_the_queue_writes_it_when_it_stops(root: Path, tmp_path: Path) -> None:
    """Brain gets the page with that same stop."""
    export = tmp_path / "export"
    export.mkdir()
    tq._finish(tq.Queue(root, export), None)
    assert len(weeks(root)) == 1
    shown = json.loads((export / "queue.json").read_text())["reviews"]
    assert [(row["name"], row["text"][:14]) for row in shown] == [
        ("REVIEW-weekly-numbers", "# The week to ")
    ]


def test_a_fault_never_stops_the_queue(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The log names the kind of fault and not its text."""

    def broken(*_arguments: object) -> bool:
        """Fail in a way nobody planned for."""
        raise RuntimeError(MARKER)

    monkeypatch.setattr(weekly_numbers, "write", broken)
    tq._finish(tq.Queue(root), "new code")
    log = (root / "logs" / "supervisor.log").read_text()
    assert "weekly numbers failed: RuntimeError" in log
    assert MARKER not in log
    assert (root / "status.json").exists()
    assert (root / "control" / "supervisor.restart").exists()
```

## Step 3
Run the checks above. If one fails, compare your file with the text here first; a copying slip is the likely cause.

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never edit a pin test. This touches a protected path: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
