"""Tests that _run_review_probes returns True only for the exact token receipt."""

import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue as tq
import verdict


@pytest.mark.parametrize(
    "code,suffix,expected",
    [
        (0, "token\n", True),
        (1, "token\n", False),
        (124, "", False),
        (0, "", False),
        (0, "other\n", False),
        (0, "token\ntoken\n", False),
    ],
)
def test_receipt_only(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, code: int, suffix: str, expected: bool
) -> None:
    """The real function returns True only for exit 0 and exactly one receipt line."""
    probes = (verdict.Probe("test_one", "def test_one(): assert True"),)
    monkeypatch.setitem(sys.modules, "run", types.SimpleNamespace(TASKS=tmp_path))
    monkeypatch.setattr(
        tq.probe_gate, "_checkout", lambda source, folder, sha: (folder / "repo").mkdir()
    )
    monkeypatch.setattr(tq.probe_gate, "_invocation", lambda probes: ("fixed", "token"))
    calls: list[str] = []

    def fake_gate_run(run, folder, cls, command, timeout_s, log):
        calls.append(command)
        written = (folder / "repo" / "_factory_probes.py").read_text()
        assert written == verdict.probe_module(probes)
        assert (cls, command, timeout_s) == ("test", "fixed", 120)
        assert log.parent == folder
        return code, "$ docker start -a id\n" + suffix

    monkeypatch.setattr(tq, "_gate_run", fake_gate_run)
    assert tq._run_review_probes("a" * 40, probes) is expected
    assert calls == ["fixed"]
    assert not list(tmp_path.iterdir())
