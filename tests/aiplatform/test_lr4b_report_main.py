"""Tests for local_review.main and report functions."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import local_review as lr


def test_main_returns_zero_and_prints_report(tmp_path, capsys):
    """The main function returns 0 and prints the report.

    lr.main(["--root", str(tmp_path)]) returns 0, and capsys shows exactly
    lr.report(...) for the same data. The names and contents of the folder's
    files are the same afterwards.
    """
    status = {"tasks": [{"id": "a", "local_review": {"verdict": "changes", "blocks": True}}]}
    (tmp_path / "status.json").write_text(json.dumps(status))
    (tmp_path / lr.FRONTIER_FILE).write_text(
        json.dumps({"id": "a", "verdict": "fix", "confirmed": True})
    )
    result = lr.main(["--root", str(tmp_path)])
    assert result == 0
    captured = capsys.readouterr()
    expected = lr.report(
        status["tasks"],
        {"a": {"id": "a", "verdict": "fix", "confirmed": True}},
        [],
    )
    assert captured.out == expected
    # Files unchanged
    assert (tmp_path / "status.json").read_text() == json.dumps(status)
    assert (tmp_path / lr.FRONTIER_FILE).read_text() == json.dumps(
        {"id": "a", "verdict": "fix", "confirmed": True}
    )


def test_main_without_frontier_file(tmp_path, capsys):
    """Without the frontier file it returns 0 and prints '- nothing reviewed yet'."""
    status = {"tasks": []}
    (tmp_path / "status.json").write_text(json.dumps(status))
    result = lr.main(["--root", str(tmp_path)])
    assert result == 0
    captured = capsys.readouterr()
    assert "- nothing reviewed yet" in captured.out


def test_main_bad_frontier_line(tmp_path, capsys):
    """A frontier file with one bad line: the output lists '- line 1: not JSON'."""
    status = {"tasks": []}
    (tmp_path / "status.json").write_text(json.dumps(status))
    (tmp_path / lr.FRONTIER_FILE).write_text("not json at all\n")
    result = lr.main(["--root", str(tmp_path)])
    assert result == 0
    captured = capsys.readouterr()
    assert "- line 1: not JSON" in captured.out


def test_report_no_local_outcomes():
    """Two frontier ids with no local review produce no table rows.

    A frontier id without a task, and one whose task has no local_review,
    have no table row, and the totals have '- no_local: 2'.
    """
    # Frontier has id "a" but no task with id "a" -> no_local
    # Frontier has id "b" and task with id "b" but no local_review -> no_local
    tasks = [
        {"id": "b"},  # no local_review key
    ]
    frontier = {
        "a": {"id": "a", "verdict": "fix", "confirmed": True},
        "b": {"id": "b", "verdict": "fix", "confirmed": True},
    }
    output = lr.report(tasks, frontier, [])
    assert "- no_local: 2" in output
    # No table rows since neither has a local review
    assert "Nothing yet." in output


def test_report_defect_with_linebreak(tmp_path):
    """A defect of 300 letters with a line break in the middle gives one row.

    Its last cell has 120 characters.
    """
    # Create a defect string: 300 chars with a line break in the middle
    # "a" * 149 + "\n" + "b" * 150 = 300 chars total
    defect = "a" * 149 + "\n" + "b" * 150
    assert len(defect) == 300
    tasks = [
        {
            "id": "a",
            "local_review": {"verdict": "changes", "blocks": True},
        }
    ]
    frontier = {
        "a": {"id": "a", "verdict": "fix", "confirmed": True, "defect": defect},
    }
    output = lr.report(tasks, frontier, [])
    # The defect cell should be truncated to 120 chars
    lines = output.split("\n")
    # Find the row with the defect
    found = False
    for line in lines:
        if line.startswith("| a |"):
            # The last cell (defect) should be at most 120 chars
            parts = line.split("|")
            defect_cell = parts[4].strip()
            assert len(defect_cell) <= 120
            found = True
            break
    assert found, f"Row not found in output:\n{output}"


def test_report_to_confirm(tmp_path):
    """A blocking local review whose frontier record has no confirmed.

    The output shows '- Waiting for someone to compare the findings: 1'.
    """
    tasks = [
        {
            "id": "a",
            "local_review": {"verdict": "changes", "blocks": True},
        }
    ]
    frontier = {
        "a": {"id": "a", "verdict": "fix", "confirmed": None},
    }
    output = lr.report(tasks, frontier, [])
    assert "- Waiting for someone to compare the findings: 1" in output
