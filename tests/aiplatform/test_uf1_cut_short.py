"""An attempt that hit a limit before it submitted is still checked (uf1)."""

import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq

TASK = {"id": "a", "attempts": 1, "baseline_ok": True}
SPEC = "---\nid: a\ndata_class: public\n---\n# A\n"


@pytest.fixture
def attempt(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Any:
    """Run one attempt with a made-up run result and check result; ``ran`` counts the checks."""
    (tmp_path / "tasks").mkdir()
    (tmp_path / "tasks" / "a.md").write_text(SPEC)
    ran: list[str] = []

    def run(result: dict[str, Any], checked: tuple[bool, str] = (True, "2 checks passed")) -> Any:
        def verify(*_: Any) -> tuple[bool, str]:
            ran.append("verify")
            return checked

        whole = {"files_touched": ["a.py"], "outside_allowed_paths": []} | result
        monkeypatch.setattr(tq, "sh", lambda *_, **__: 0)
        monkeypatch.setattr(tq, "run_agent", lambda *_: (whole, ""))
        monkeypatch.setattr(tq, "verify", verify)
        monkeypatch.setattr(tq, "_publish_or_fail", lambda *_: "local/a")
        monkeypatch.setattr(tq, "published_commit", lambda _where: "c" * 40)
        queue = SimpleNamespace(root=tmp_path)
        return tq.attempt(dict(TASK), "abc", queue, tmp_path / "log", {})

    return SimpleNamespace(run=run, ran=ran)


@pytest.mark.parametrize("end", ["LimitsExceeded", "TimeExceeded", "RepeatedFormatError"])
def test_finished_work_is_kept(attempt: Any, end: str) -> None:
    """It goes to review when its checks pass, and the note warns the reviewer."""
    outcome = attempt.run({"exit_status": end})
    assert (outcome["ok"], outcome["branch"], outcome["sha"]) == (True, "local/a", "c" * 40)
    assert outcome["note"] == f"agent ended {end}, maybe unfinished; 2 checks passed"


def test_a_submitted_run_has_the_plain_note(attempt: Any) -> None:
    """As before."""
    assert attempt.run({"exit_status": "Submitted"})["note"] == "2 checks passed"


def test_unfinished_work_fails_with_its_checks_note(attempt: Any) -> None:
    """The gates' advice for the next attempt is found although the note starts otherwise."""
    checked = (False, "mutation: score 0.5 under 0.8")
    with pytest.raises(tq.AttemptFailed) as caught:
        attempt.run({"exit_status": "LimitsExceeded"}, checked)
    assert caught.value.note == f"agent ended LimitsExceeded, maybe unfinished; {checked[1]}"
    assert caught.value.feedback.startswith("Your tests do not catch enough changes")
    assert (caught.value.infra, caught.value.final) == (False, False)


@pytest.mark.parametrize(
    "result",
    [
        {"exit_status": "LimitsExceeded", "files_touched": []},
        {"exit_status": "TimeExceeded", "outside_allowed_paths": ["b.py"]},
        {"exit_status": "SomethingElse"},
        {"exit_status": None},
    ],
)
def test_nothing_worth_checking(attempt: Any, result: dict[str, Any]) -> None:
    """No change, forbidden files or a crash: the attempt fails without a check."""
    with pytest.raises(tq.AttemptFailed) as caught:
        attempt.run(result)
    assert caught.value.note == f"agent ended {result['exit_status']}"
    assert attempt.ran == []


@pytest.mark.parametrize(
    ("result", "note"),
    [
        ({"files_touched": []}, "no change"),
        ({"outside_allowed_paths": ["b.py"]}, "edited files outside allowed_paths: b.py"),
    ],
)
def test_a_submitted_run_fails_as_before(attempt: Any, result: dict[str, Any], note: str) -> None:
    """With advice for the next attempt."""
    with pytest.raises(tq.AttemptFailed) as caught:
        attempt.run({"exit_status": "Submitted"} | result)
    assert caught.value.note == note
    assert caught.value.feedback
    assert attempt.ran == []


def test_a_time_limit_still_blocks_when_the_checks_fail(tmp_path: Path) -> None:
    """The limit rules read the exit status, not the note."""
    q = tq.Queue(tmp_path / "q")
    q.path_exists = lambda _path: True
    (q.root / "inbox" / "a.md").write_text(SPEC)
    q.ingest()
    note = "agent ended TimeExceeded, maybe unfinished; check failed: pytest (exit 1)"
    q.finish(q.claim(q.load("a")), {"ok": False, "exit_status": "TimeExceeded", "note": note})
    assert q.load("a")["state"] == "blocked"
