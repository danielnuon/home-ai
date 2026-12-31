"""Tests that probe_gate._checkout validates SHAs and clones correctly."""

import os
import subprocess
import sys
import unittest.mock
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))


def test_invalid_sha_raises_valueerror(tmp_path: Path) -> None:
    """Wrong-length, uppercase, dash-prefixed and whitespace SHA raise ValueError."""
    from probe_gate import _checkout

    for sha in [
        "1" * 39,
        "A" * 40,
        "-1234567890123456789012345678901234567890",
        " 123456789012345678901234567890123456789",
    ]:
        with unittest.mock.patch("subprocess.run") as git:
            with pytest.raises(ValueError):
                _checkout(tmp_path / "trusted", tmp_path / "fresh", sha)
            git.assert_not_called()


def test_checkout_works(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Valid SHA triggers clone then checkout; .git removed, repo remains."""
    from probe_gate import _checkout

    monkeypatch.setenv("SECRET_FOR_TEST", "made-up")

    calls: list[tuple[list[str], dict]] = []

    def record(cmd: list[str], **kw: object) -> subprocess.CompletedProcess:
        calls.append((cmd, kw))
        if "clone" in cmd:
            (tmp_path / "fresh" / "repo" / ".git").mkdir(parents=True)
        return subprocess.CompletedProcess(cmd, 0)

    with unittest.mock.patch("subprocess.run", side_effect=record):
        _checkout(tmp_path / "trusted", tmp_path / "fresh", "1" * 40)

    assert len(calls) == 2
    for cmd, kw in calls:
        assert cmd[0] == "git"
        assert "core.hooksPath=/dev/null" in cmd
        e: dict[str, str] = kw.get("env", {})
        assert e.get("GIT_CONFIG_NOSYSTEM") == "1"
        assert e.get("GIT_ALLOW_PROTOCOL") == "file"
        assert e.get("GIT_CONFIG_GLOBAL") == os.devnull
        assert "SECRET_FOR_TEST" not in e
        assert kw.get("check") is True
        assert kw.get("timeout") == 60

    cl = calls[0][0]
    assert "--local" in cl and "--no-hardlinks" in cl and "--no-checkout" in cl
    assert str(tmp_path / "trusted") in cl
    assert str(tmp_path / "fresh" / "repo") in cl

    co = calls[1][0]
    assert "--detach" in co and "1" * 40 in co

    assert not (tmp_path / "fresh" / "repo" / ".git").exists()
    assert (tmp_path / "fresh" / "repo").exists()
