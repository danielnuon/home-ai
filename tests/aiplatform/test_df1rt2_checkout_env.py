"""Tests that checkout uses safe git settings and integrates with review probes."""

import sys
import types
import unittest.mock
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))

import task_queue as tq
import verdict
from probe_gate import _checkout


def test_newline_after_commit_id_is_refused(tmp_path: Path) -> None:
    """SHA with a trailing newline is rejected without calling git."""
    with unittest.mock.patch("subprocess.run") as git, pytest.raises(ValueError):
        _checkout(tmp_path / "trusted", tmp_path / "fresh", "1" * 40 + "\n")

    git.assert_not_called()


def test_git_gets_only_safe_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """_checkout passes only safe env vars to git."""
    import probe_gate

    monkeypatch.setenv("HOME", "/made-up-home")

    envs: list[dict] = []

    def fake_run(cmd: list[str], **kw: object) -> None:
        envs.append(dict(kw["env"]))

    monkeypatch.setattr(probe_gate.subprocess, "run", fake_run)
    monkeypatch.setattr(probe_gate.shutil, "rmtree", lambda *_args, **_kwargs: None)

    _checkout(tmp_path / "trusted", tmp_path / "fresh", "1" * 40)

    assert len(envs) == 2
    for env in envs:
        assert env["GIT_NO_REPLACE_OBJECTS"] == "1"
        assert env["GIT_TERMINAL_PROMPT"] == "0"
        assert env["HOME"] == str(tmp_path / "fresh")


def test_review_folder_is_made_under_tasks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """_run_review_probes creates the temp folder under run.TASKS."""
    monkeypatch.setitem(sys.modules, "run", types.SimpleNamespace(TASKS=tmp_path))

    appended: list[Path] = []

    def fake_checkout(source: Path, folder: Path, sha: str) -> None:
        appended.append(folder.parent)
        (folder / "repo").mkdir(parents=True)

    monkeypatch.setattr(tq.probe_gate, "_checkout", fake_checkout)
    monkeypatch.setattr(tq.probe_gate, "_invocation", lambda probes: ("fixed", "token"))
    monkeypatch.setattr(tq, "_gate_run", lambda *args: (0, "$ docker start -a id\ntoken\n"))

    probes = (verdict.Probe("test_one", "def test_one(): assert True"),)
    assert tq._run_review_probes("a" * 40, probes) is True
    assert appended == [tmp_path]
