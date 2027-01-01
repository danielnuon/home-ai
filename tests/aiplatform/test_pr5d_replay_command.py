"""The replay command: reads a queue folder and prints the result."""

import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))

import replay_report
from replay_report import Outcome

CASES = [{"id": f"replay-{n}", "past": f"old-{n}", "reference_first_pass": True} for n in range(10)]


@pytest.fixture
def queue(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A queue folder with 10 tasks and a work subdirectory."""
    queue = tmp_path / "queue"
    queue.mkdir()
    work = queue / "work"
    work.mkdir()
    for n in range(10):
        (work / f"replay-{n}").mkdir()
    monkeypatch.setattr(replay_report, "planner_cases", _FakeCases())
    return queue


class _FakeCases:
    """Return the ten replay case ids without loading the real file."""

    @staticmethod
    def load(_top: Path) -> list[dict[str, Any]]:
        """Return ten case dicts matching the real ones."""
        return [
            {"id": f"replay-{n}", "past": f"old-{n}", "reference_first_pass": True}
            for n in range(10)
        ]


def _write_status(queue: Path, data: Any) -> None:
    """Write data as status.json in the queue folder."""
    (queue / "status.json").write_text(json.dumps(data), encoding="utf-8")


def _write_status_bytes(queue: Path, data: bytes) -> None:
    """Write raw bytes as status.json in the queue folder."""
    (queue / "status.json").write_bytes(data)


@pytest.mark.parametrize(
    ("write_fn", "data"),
    [
        (lambda q: None, None),  # empty folder - no status.json
        (lambda q: _write_status(q, "{"), "{"),  # invalid JSON
        (lambda q: _write_status_bytes(q, b"\xff"), b"\xff"),  # bytes
        (lambda q: _write_status(q, "[]"), "[]"),  # list not object
        (lambda q: _write_status(q, {"tasks": {}}), {"tasks": {}}),  # tasks not list
        (lambda q: _write_status(q, {}), {}),  # no tasks key
        (
            lambda q: _write_status(q, {"tasks": [{"name": "x"}]}),
            {"tasks": [{"name": "x"}]},
        ),  # no id
    ],
)
def test_returns_1_for_invalid_queue(
    queue: Path,
    write_fn: Any,
    data: Any,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Returns 1 with the message for an invalid queue folder or status.json."""
    if write_fn is not None:
        write_fn(queue)
    monkeypatch.setattr(replay_report, "planner_cases", _FakeCases())
    code = replay_report.main(["--queue", str(queue)])
    assert code == 1
    assert capsys.readouterr().out == "That is not the queue's folder.\n"


def test_returns_2_for_empty_tasks(
    queue: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Returns 2 and prints the not finished message when tasks is empty."""
    _write_status(queue, {"tasks": []})
    monkeypatch.setattr(replay_report, "planner_cases", _FakeCases())
    code = replay_report.main(["--queue", str(queue)])
    assert code == 2
    assert capsys.readouterr().out == "Not finished: 0 of 10 items have ended.\n"


def test_returns_1_for_blocked_plans(
    queue: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Returns 1 with 'Valid plans: 0 of 10' when all plans are blocked."""
    _write_status(queue, {"tasks": [{"id": f"replay-{n}"} for n in range(10)]})
    monkeypatch.setattr(replay_report, "planner_cases", _FakeCases())

    def mock_outcome(*_args: Any, **_kwargs: Any) -> Outcome:
        return Outcome(False, False, 0, 0)

    monkeypatch.setattr(replay_report, "outcome", mock_outcome)
    code = replay_report.main(["--queue", str(queue)])
    assert code == 1
    output = capsys.readouterr().out
    assert "Valid plans: 0 of 10." in output


def test_returns_0_for_all_passed(
    queue: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Returns 0 with 'Tasks that passed at the first try: 40 of 40' when all pass."""
    _write_status(queue, {"tasks": [{"id": f"replay-{n}"} for n in range(10)]})
    monkeypatch.setattr(replay_report, "planner_cases", _FakeCases())

    def mock_outcome(*_args: Any, **_kwargs: Any) -> Outcome:
        return Outcome(True, True, 4, 4)

    monkeypatch.setattr(replay_report, "outcome", mock_outcome)
    code = replay_report.main(["--queue", str(queue)])
    assert code == 0
    output = capsys.readouterr().out
    assert "Tasks that passed at the first try: 40 of 40." in output


def test_queue_files_unchanged(
    queue: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The queue folder holds the same files afterwards."""
    _write_status(queue, {"tasks": [{"id": f"replay-{n}"} for n in range(10)]})
    monkeypatch.setattr(replay_report, "planner_cases", _FakeCases())

    def mock_outcome(*_args: Any, **_kwargs: Any) -> Outcome:
        return Outcome(True, True, 4, 4)

    monkeypatch.setattr(replay_report, "outcome", mock_outcome)
    before = sorted(str(p.relative_to(queue)) for p in queue.rglob("*"))
    replay_report.main(["--queue", str(queue)])
    after = sorted(str(p.relative_to(queue)) for p in queue.rglob("*"))
    assert before == after
