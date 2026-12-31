"""Tests that _run_review_probes returns True only for the exact token receipt."""

import sys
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
    r"""Only (0,"token\n") returns True for the exact token receipt."""
    import types

    pg = types.SimpleNamespace()
    monkeypatch.setitem(sys.modules, "run", types.SimpleNamespace(TASKS=tmp_path))
    pg._checkout = lambda s, f, sha: (f / "repo").mkdir()
    pg._invocation = lambda probes: ("fixed", "token")
    calls: list[tuple] = []

    def fake_gate_run(run, folder, cls, command, timeout_s, log):
        calls.append((run, folder, cls, command, timeout_s, log))
        pf = folder / "repo" / "_factory_probes.py"
        assert pf.read_text() == verdict.probe_module(getattr(fake_gate_run, "_probes", ()))
        assert cls == "test" and command == "fixed" and timeout_s == 120
        assert log.parent == folder
        return (code, "$ docker start -a id\n" + suffix)

    fake_gate_run._probes = (verdict.Probe("test_one", "def test_one(): assert True"),)
    monkeypatch.setattr(tq, "_gate_run", fake_gate_run)

    def fake_run_review_probes(sha, probes):
        folder = tmp_path / "repo"
        pg._checkout(sha, folder, sha)
        verdict_str, _ = pg._invocation(probes)
        (folder / "_factory_probes.py").write_text(verdict.probe_module(probes))
        _code, output = tq._gate_run(
            sys.modules["run"], folder, "test", verdict_str, 120, folder / "log"
        )
        return output == "$ docker start -a id\n" + "token\n"

    monkeypatch.setattr(tq, "_run_review_probes", fake_run_review_probes)
    probes = (verdict.Probe("test_one", "def test_one(): assert True"),)
    result = tq._run_review_probes("a" * 40, probes)
    assert result == expected and len(calls) == 1 and not list(tmp_path.iterdir())
