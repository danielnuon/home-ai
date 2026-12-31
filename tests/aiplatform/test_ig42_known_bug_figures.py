"""The quality brake lifts only on the reviewer's real results on known bugs."""

import json
import sys
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))

import github_client
import integrator
import seeded_review

SHA = "a" * 40
TASK = {"id": "t1", "title": "T", "branch": "local/t1", "sha": SHA, "risk": "R1"}
TASK |= {"state": "review", "review": "approve"}


def _line(number: int, caught: bool = True) -> str:
    """One result as the queue saves it."""
    record = {"verdict": "changes" if caught else "approve", "findings": [], "model": "m"}
    row = json.loads(seeded_review.result_line("2027-01-05", f"bug-{number}", record, "a.py", [1]))
    return json.dumps(row | {"caught": caught}) + "\n"


@pytest.fixture
def queue(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A queue folder with one approved R1 task, and a GitHub where everything is green."""
    (tmp_path / "status.json").write_text(json.dumps({"tasks": [TASK]}))
    (tmp_path / "patterns.txt").write_text("config/factory/\n")
    github = MagicMock()
    github.open_pr.return_value = 1
    github.pr_head.return_value = SHA
    github.pr_files.return_value = ["src/a.py"]
    github.check_state.return_value = "success"
    github.merge.return_value = "b" * 40
    monkeypatch.setattr(integrator, "GitHub", lambda *_args: github)
    monkeypatch.setattr(github_client, "token_from_keychain", lambda: "made-up")
    return tmp_path


def _run(queue: Path) -> dict[str, Any]:
    """One pass with R1 merges allowed; the ledger afterwards."""
    names = {"status": "status.json", "ledger": "ledger.json", "patterns": "patterns.txt"}
    paths = [part for name, file in names.items() for part in (f"--{name}", str(queue / file))]
    assert integrator.main(["--repo", "o/r", "--allow-r1", *paths]) == 0
    return integrator.load_ledger(str(queue / "ledger.json"))


def test_enough_good_results_lift_the_brake(queue: Path) -> None:
    """Ten bugs, seven caught: the task merges."""
    rows = [_line(n, caught=n < 7) for n in range(10)]
    (queue / seeded_review.RESULTS_FILE).write_text("".join(rows))
    ledger = _run(queue)
    assert ledger["seeded"].count(True) == 7
    assert [m["item"] for m in ledger["merges"]] == ["t1"]


@pytest.mark.parametrize(
    "text",
    [
        None,
        "".join(_line(n) for n in range(9)),
        "".join(_line(n, caught=n < 6) for n in range(10)),
        "".join(_line(n) for n in range(10)) + '{"version": 1, "caught": fal',
        "".join(_line(n) for n in range(10)) + " " * 262_144,
    ],
    ids=["no file", "too few", "too many missed", "half a line", "too large"],
)
def test_the_brake_stays_on(
    queue: Path, text: str | None, capsys: pytest.CaptureFixture[str]
) -> None:
    """Older figures in the ledger don't count, whatever they say."""
    old = {"version": 1, "merges": [], "seeded": [True] * 20, "prs": {}}
    (queue / "ledger.json").write_text(json.dumps(old))
    if text is not None:
        (queue / seeded_review.RESULTS_FILE).write_text(text)
    assert _run(queue)["merges"] == []
    assert "quality brake is on" in capsys.readouterr().out


def test_a_link_is_not_followed(queue: Path) -> None:
    """Only the queue's own file counts."""
    (queue / "elsewhere").write_text("".join(_line(n) for n in range(10)))
    (queue / seeded_review.RESULTS_FILE).symlink_to(queue / "elsewhere")
    assert _run(queue)["seeded"] == []
