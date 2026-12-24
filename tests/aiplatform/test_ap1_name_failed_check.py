"""A rolled-back install names the check that failed (ap1)."""

import json
from pathlib import Path

import pytest

from aiplatform.release.applier import (
    Applier,
    ApplierPaths,
    CommandError,
    SubprocessShell,
    _failed_check,
)
from aiplatform.release.descriptor import new_descriptor
from aiplatform.release.impact import Impact
from tests.aiplatform.conftest import RecordingAudit

OLD_MESSAGE = "A check failed, so the previous release is back in place. Nothing else changed."


@pytest.mark.parametrize(
    ("text", "named"),
    [
        (b"  ok      one\n  FAIL    two\n  FAIL    three\n", "two"),
        (b"  ok      one\n", ""),
        (b"  ok      the word  FAIL  inside\nFAIL    not indented\n", ""),
        (b"  FAIL    \n", ""),
        (b"  FAIL    the \x1b[31mgate\x07 is down\r\n", "the [31mgate is down"),
        (b"  FAIL    Brain is down (see /Users/someone/x.log)\n", "Brain is down (see a file)"),
        (b"  FAIL    /var/log/a, ~/b and /tmp/c\n", "a file, a file and a file"),
        (b"  FAIL    " + b"x" * 300 + b"\n", "x" * 160),
        (b"  FAIL    early\n" + b"-" * 65_536, ""),
        (b"  FAIL    early\n" + b"-" * 70_000 + b"\n  FAIL    late\n", "late"),
        (b"\xff\xfe\n  FAIL    after odd bytes\n", "after odd bytes"),
        (b"", ""),
    ],
)
def test_failed_check(tmp_path: Path, text: bytes, named: str) -> None:
    """The first failed check near the end of the log, without paths or control characters."""
    log = tmp_path / "install.log"
    log.write_bytes(text)
    assert _failed_check(log) == named


def test_a_log_that_cannot_be_read(tmp_path: Path) -> None:
    """A missing log, or a folder in its place, names nothing."""
    assert _failed_check(tmp_path / "missing.log") == ""
    assert _failed_check(tmp_path) == ""


@pytest.mark.parametrize(
    ("output", "message"),
    [
        (
            "  ok      files\n  FAIL    the gate does not answer\n",
            "This check failed: the gate does not answer. "
            "The previous release is back in place. Nothing else changed.",
        ),
        ("something else went wrong\n", OLD_MESSAGE),
    ],
)
def test_the_message_names_the_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, output: str, message: str
) -> None:
    """The install's own failed check is named, never one the rollback logged."""
    log = tmp_path / "install.log"
    log.write_text(output)

    def rollback(mode: str, _impact: Impact, log: Path) -> None:
        assert mode == "--rollback"
        with log.open("a") as file:
            file.write("  FAIL    in the rollback\n")

    audit = RecordingAudit()
    applier = Applier(ApplierPaths(state=tmp_path), SubprocessShell(), audit)
    monkeypatch.setattr(applier, "_installer", rollback)
    release = new_descriptor("a" * 40, "b" * 40, 100.0)
    assert applier._roll_back(release, Impact(), log, "bash exited with 1") == "rolled_back"
    status = json.loads((tmp_path / "status.json").read_text())
    assert (status["state"], status["message"]) == ("rolled_back", message)
    assert audit.events[-1]["result"] == "rolled_back"


def test_a_failed_rollback_keeps_its_own_message(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """When the rollback fails too, the Owner is sent to the desk as before."""
    log = tmp_path / "install.log"
    log.write_text("  FAIL    the gate does not answer\n")

    def rollback(_mode: str, _impact: Impact, _log: Path) -> None:
        raise CommandError("bash exited with 2")

    applier = Applier(ApplierPaths(state=tmp_path), SubprocessShell(), RecordingAudit())
    monkeypatch.setattr(applier, "_installer", rollback)
    release = new_descriptor("a" * 40, "b" * 40, 100.0)
    assert applier._roll_back(release, Impact(), log, "why") == "failed"
    status = json.loads((tmp_path / "status.json").read_text())
    assert status["message"] == (
        "The install failed and so did the rollback (bash exited with 2). Check at the desk."
    )
