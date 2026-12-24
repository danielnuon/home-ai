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
