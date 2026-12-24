---
id: ob5b-quiet-outbox
kind: fix
risk: R2
priority: 4
steps: 20
minutes: 20
data_class: public
depends_on: [ob5-queue-collects]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_ob5_queue_collects.py
checks:
  - python -m pytest -q tests/aiplatform/test_ob5_queue_collects.py tests/aiplatform/test_local_queue.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_ob5_queue_collects.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_ob5_queue_collects.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
  - pydoclint scripts/local-coder/task_queue.py
---
# Queue: don't repeat the outbox's lines on every pass

## Goal
The review of ob5 found that a folder that can't be read, or a full disk, would add the same lines to the log every ten seconds. A line of the pass before is no longer logged again, and the tests are written again. The work below is finished and tested: apply it exactly and change nothing else. Never write a file named in the script as a whole.

## Step 1
Save this as /tmp/edit.py and run `python3 /tmp/edit.py` once from the repository's top folder. It prints nothing.
```python
"""Apply the finished edit once."""

from pathlib import Path

EDITS = [
    (
        "scripts/local-coder/task_queue.py",
        r"""        self.outbox_dir = outbox_dir
""",
        r"""        self.outbox_dir = outbox_dir  # what Brain leaves here is collected; None: nothing is
        self.outbox_said: set[str] = set()  # the lines of the last pass, not logged twice
""",
    ),
    (
        "scripts/local-coder/task_queue.py",
        r'''    """Collect Brain's decisions from the outbox and log each line.

    Returns immediately when ``q.outbox_dir`` is None.  On OSError or
    ValueError the error is logged as ``outbox: failed`` with no other
    text, and the supervisor continues.
    """
''',
        r'''    """Collect Brain's decisions from the outbox and log each line.

    An error is logged as ``outbox: failed`` without its text, and the supervisor goes on. This
    runs every few seconds, so a line that the last pass gave too is not logged again.
    """
''',
    ),
    (
        "scripts/local-coder/task_queue.py",
        r"""        for line in outbox.collect(q.outbox_dir, q.root / "work"):
            q.log(line)
    except (OSError, ValueError):
        q.log("outbox: failed")
""",
        r"""        lines = outbox.collect(q.outbox_dir, q.root / "work")
    except (OSError, ValueError):
        lines = ["outbox: failed"]
    for line in lines:
        if line not in q.outbox_said:
            q.log(line)
    q.outbox_said = set(lines)
""",
    ),
]
for name, old, new in EDITS:
    path = Path(name)
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, name
    path.write_text(text.replace(old, new), encoding="utf-8")
```

## Step 2
Write tests/aiplatform/test_ob5_queue_collects.py with this text.
```python
"""The queue collects Brain's decisions on every pass (ob5)."""

import importlib.util
import plistlib
import sys
from pathlib import Path

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
_SPEC = importlib.util.spec_from_file_location("task_queue", LOCAL_CODER / "task_queue.py")
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)

MARKER = "made-up-marker"


@pytest.fixture
def q(tmp_path: Path) -> tq.Queue:
    """A queue with an empty outbox."""
    (tmp_path / "outbox").mkdir()
    return tq.Queue(tmp_path / "q", outbox_dir=tmp_path / "outbox")


def said(q: tq.Queue) -> list[str]:
    """The supervisor's log without its times."""
    path = q.root / "logs" / "supervisor.log"
    lines = path.read_text().splitlines() if path.exists() else []
    return [line.split(" ", 1)[1] for line in lines]


def test_a_request_becomes_a_work_item(q: tq.Queue) -> None:
    """Also when no task is waiting."""
    (q.outbox_dir / "idea-a.request.md").write_text("Build a thing")
    tq.supervise(q, 1, tq.execute, idle_poll_s=0.01)
    assert (q.root / "work" / "idea-a" / "request.md").read_text() == "Build a thing"
    assert "idea-a: took request.md" in said(q)


def test_decisions_come_before_new_tasks(q: tq.Queue, monkeypatch: pytest.MonkeyPatch) -> None:
    """The outbox first, then the inbox, once per pass."""
    order: list[str] = []
    monkeypatch.setattr(tq, "_collect_decisions", lambda _q: order.append("outbox"))
    monkeypatch.setattr(q, "ingest", lambda: order.append("inbox"))
    tq.supervise(q, 1, tq.execute, idle_poll_s=0.01)
    assert order == ["outbox", "inbox"]


def test_without_an_outbox_nothing_is_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A queue in a test never touches the real folder."""
    calls: list[object] = []
    monkeypatch.setattr(tq.outbox, "collect", lambda *args: calls.append(args) or [])
    tq._collect_decisions(tq.Queue(tmp_path / "q"))
    assert calls == []


@pytest.mark.parametrize("error", [PermissionError(MARKER), ValueError(MARKER)])
def test_an_outbox_that_cannot_be_read(
    q: tq.Queue, monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    """The queue goes on, and the log says so once and without the error's text."""

    def broken(*_args: object) -> list[str]:
        """Fail as an unreadable folder does."""
        raise error

    with monkeypatch.context() as patch:
        patch.setattr(tq.outbox, "collect", broken)
        tq.supervise(q, 1, tq.execute, idle_poll_s=0.01)
        tq._collect_decisions(q)
        assert said(q) == ["outbox: failed"]
    tq._collect_decisions(q)
    monkeypatch.setattr(tq.outbox, "collect", broken)
    tq._collect_decisions(q)
    assert said(q) == ["outbox: failed"] * 2


def test_a_line_is_not_repeated_on_the_next_pass(
    q: tq.Queue, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A full disk must not fill further with the same line every ten seconds."""
    passes = [["a: failed"], ["a: failed", "b: took"], ["b: took", "a: failed"], [], ["a: failed"]]
    monkeypatch.setattr(tq.outbox, "collect", lambda *_args: passes.pop(0))
    while passes:
        tq._collect_decisions(q)
    assert said(q) == ["a: failed", "b: took", "a: failed"]


@pytest.mark.parametrize(("command", "read"), [("run", True), ("status", False)])
def test_only_the_supervisor_reads_the_outbox(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, command: str, read: bool
) -> None:
    """`status` runs beside the supervisor and must not take its files."""
    outbox = tmp_path / "outbox"
    outbox.mkdir()
    (outbox / "idea-a.request.md").write_text("Build a thing")
    monkeypatch.setattr(tq, "OUTBOX_DIR", outbox)
    monkeypatch.setattr(tq, "EXPORT_DIR", tmp_path / "export")
    monkeypatch.setattr(tq, "Window", lambda _q: None)
    monkeypatch.setattr(sys, "argv", ["task_queue", command, "--root", str(tmp_path / "q")])
    tq.main()
    assert (outbox / "idea-a.request.md").exists() is not read
    assert (tmp_path / "q" / "work" / "idea-a").exists() is read


def test_a_decision_wakes_the_queue() -> None:
    """The LaunchAgent watches the folder that Brain writes to."""
    text = (LOCAL_CODER / "com.aiplatform.local-queue.plist").read_bytes()
    assert plistlib.loads(text)["WatchPaths"] == [
        "OWNER_HOME/home-ai/queue/inbox",
        "OWNER_HOME/home-ai/queue/control",
        tq.outbox.OUTBOX,
    ]
```

## Step 3
Run the checks above. If one fails, compare your file with the text here first; a copying slip is the likely cause.

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never edit a pin test. This touches a protected path: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
