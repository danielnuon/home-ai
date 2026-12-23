"""The queue's spec check at ingest, feedback retries and the step-limit bonus attempt."""

import importlib.util
import json
from pathlib import Path
from typing import Any

import pytest

_DIR = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
_SPEC = importlib.util.spec_from_file_location("task_queue", _DIR / "task_queue.py")
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)
sc = tq.spec_check

GOOD = """---
id: {id}
data_class: public
allowed_paths:
  - src/real.py
  - tests/aiplatform/test_new.py
checks:
  - '! grep -n "a\\|b" src/real.py'
---
# Task {id}
"""


def _queue(tmp_path: Path, exists: bool = True) -> Any:
    q = tq.Queue(tmp_path / "q")
    q.path_exists = lambda path: exists and path == "src/real.py"  # type: ignore[method-assign]
    return q


def _drop(q: Any, task_id: str, text: str) -> dict[str, Any]:
    (q.root / "inbox" / f"{task_id}.md").write_text(text)
    q.ingest()
    return q.load(task_id)


def test_good_spec_is_queued(tmp_path: Path) -> None:
    """A spec whose paths exist (or are new tests) and whose YAML is valid is pending."""
    task = _drop(_queue(tmp_path), "a", GOOD.format(id="a"))
    assert task["state"] == "pending"


def test_bad_yaml_escape_blocks_at_once(tmp_path: Path) -> None:
    """A double-quoted check with a bad escape is blocked at ingest, spending no attempt."""
    text = GOOD.format(id="b").replace(
        """'! grep -n "a\\|b" src/real.py'""", """"! grep -n 'a\\|b' src/real.py\""""
    )
    task = _drop(_queue(tmp_path), "b", text)
    assert task["state"] == "blocked" and task["attempts"] == 0
    assert "not a YAML escape" in task["note"]
    events = [json.loads(x) for x in (tmp_path / "q" / "events.jsonl").read_text().splitlines()]
    assert events[-1]["event"] == "spec_refused"


def test_missing_path_blocks_unless_new_or_dependent(tmp_path: Path) -> None:
    """A path that doesn't exist blocks, unless the body says to create it or a dep builds it."""
    q = _queue(tmp_path)
    text = GOOD.format(id="c").replace("src/real.py\n  - tests", "src/Area.tsx\n  - tests", 1)
    assert "src/Area.tsx does not exist" in _drop(q, "c", text)["note"]
    made = text.replace("# Task c", "# Task c\nCreate `src/Area.tsx`.").replace("id: c", "id: d")
    assert _drop(q, "d", made)["state"] == "pending"
    chained = text.replace("id: c", "id: e\ndepends_on: [d]")
    assert _drop(q, "e", chained)["state"] == "pending"


def test_spec_check_problems_and_warnings() -> None:
    """problems() catches no front matter and no id; warnings() counts read lines."""
    assert sc.problems("# no front matter", lambda _p: True) == [
        "no front matter: the spec must start with a --- block"
    ]
    assert "no id in the front matter" in sc.problems("---\nkind: x\n---\n", lambda _p: True)
    big = "---\nid: x\n---\n## Read only these\n- `sed -n 1,700p a.py`\n- `cat b.py`\n## Next\n"
    assert sc.read_lines(big, lambda p: 50 if p == "b.py" else None) == 750
    assert any("750 lines" in w for w in sc.warnings(big, lambda _p: 50))
    assert sc.problems("---\nid: j\njob: draft\n---\n", lambda _p: False) == []


def _finish(q: Any, task_id: str, **outcome: Any) -> dict[str, Any]:
    task = q.load(task_id)
    task.update(state="running", attempts=task["attempts"] + 1)
    q.save(task, "test")
    q.finish(q.load(task_id), {"ok": False, **outcome})
    return q.load(task_id)


def test_step_limit_gets_one_bonus_attempt(tmp_path: Path) -> None:
    """After max attempts, a step-limit failure gets one more try, once, with higher limits."""
    q = _queue(tmp_path)
    _drop(q, "s", GOOD.format(id="s").replace("id: s", "id: s\nsteps: 100\nminutes: 40"))
    for _ in range(2):
        task = _finish(q, "s", exit_status="LimitsExceeded", note="agent ended LimitsExceeded")
    assert task["state"] == "pending" and task["max_attempts"] == 3
    assert tq.attempt_limits(task) == (200, 90)  # 100 * 1.5**2 capped at 200; 40 * 2.25
    task = _finish(q, "s", exit_status="LimitsExceeded", note="agent ended LimitsExceeded")
    assert task["state"] == "blocked"
    events = [
        json.loads(x)["event"] for x in (tmp_path / "q" / "events.jsonl").read_text().splitlines()
    ]
    assert events.count("auto_retry") == 1


def test_other_failures_get_no_bonus(tmp_path: Path) -> None:
    """A failure that is not the step limit blocks at max attempts as before."""
    q = _queue(tmp_path)
    _drop(q, "o", GOOD.format(id="o"))
    for _ in range(2):
        task = _finish(q, "o", exit_status="Submitted", note="check failed")
    assert task["state"] == "blocked"


def test_feedback_reaches_the_retry_spec_only(tmp_path: Path) -> None:
    """The retry's spec gains the feedback; the front matter (and so the checks) is unchanged."""
    q = _queue(tmp_path)
    _drop(q, "f", GOOD.format(id="f"))
    task = _finish(q, "f", note="edited files outside allowed_paths: x.py", feedback="Only src.")
    retry = tq.attempt_spec(task, q)
    assert retry.name == "f.retry.md"
    original = (q.root / "tasks" / "f.md").read_text()
    text = retry.read_text()
    assert text.startswith(original.rstrip("\n")) and text.endswith(
        "## Your previous attempt failed\nOnly src.\n"
    )
    assert tq.parse_front(text) == tq.parse_front(original)


def test_no_feedback_runs_the_original_spec(tmp_path: Path) -> None:
    """Without feedback the attempt runs tasks/<id>.md itself."""
    q = _queue(tmp_path)
    task = _drop(q, "n", GOOD.format(id="n"))
    assert tq.attempt_spec(task, q) == q.root / "tasks" / "n.md"


@pytest.mark.parametrize(
    ("result", "note", "advice"),
    [
        ({"outside_allowed_paths": ["t/p.py"], "files_touched": ["t/p.py"]}, "outside", "t/p.py"),
        ({"outside_allowed_paths": [], "files_touched": []}, "no change", "without changing"),
    ],
)
def test_attempt_failures_carry_advice(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, result: dict[str, Any], note: str, advice: str
) -> None:
    """Outside-path and no-change failures say what went wrong and advise the retry."""
    q = _queue(tmp_path)
    task = _drop(q, "g", GOOD.format(id="g"))
    monkeypatch.setattr(tq, "sh", lambda *_a, **_k: 0)
    monkeypatch.setattr(tq, "run_agent", lambda *_a: ({"exit_status": "Submitted", **result}, ""))
    outcome = tq.execute(task, "origin/main", q)
    assert outcome["ok"] is False and note in outcome["note"] and advice in outcome["feedback"]
