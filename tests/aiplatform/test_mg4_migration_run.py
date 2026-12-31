"""The move's desk command: its options, what it prints and why it stops (mg4)."""

import json
import sqlite3
import subprocess
from pathlib import Path
from typing import Any

import pytest

from aiplatform.personal.store import DEFAULT_PATH
from aiplatform.vault import migration_run
from aiplatform.vault.cutover import MARKER
from aiplatform.vault.layout import VAULT_ROOT
from aiplatform.vault.migrate import MigrationError

SUMMARY = {"version": 1, "counts": {"cases": 2}, "total": 2, "bytes": 10, "applied": False}


class Run:
    """Stands in for the work: keeps what it was asked, then answers or raises."""

    def __init__(self) -> None:
        """Nothing asked, and nothing to raise."""
        self.calls: list[tuple[tuple[Path, ...], dict[str, Any]]] = []
        self.error: Exception | None = None

    def __call__(self, *paths: Path, **options: Any) -> dict[str, Any]:
        """Keep the call."""
        self.calls.append((paths, options))
        if self.error is not None:
            raise self.error
        return SUMMARY


@pytest.fixture
def work(monkeypatch: pytest.MonkeyPatch) -> Run:
    """The stand-in, with the command run as the Owner."""
    fake = Run()
    monkeypatch.setattr(migration_run, "run", fake)
    monkeypatch.setattr(migration_run.os, "geteuid", lambda: 501)
    return fake


def test_a_dry_run_is_the_default(work: Run, capsys: pytest.CaptureFixture[str]) -> None:
    """It needs no sudo and prints the counts."""
    assert migration_run.main([]) == 0
    assert work.calls == [
        ((DEFAULT_PATH, VAULT_ROOT, MARKER), {"apply": False, "set_aside": False})
    ]
    out = capsys.readouterr()
    assert (json.loads(out.out), out.err) == (SUMMARY, "")
    assert '\n  "total": 2' in out.out


def test_the_paths_can_be_given(work: Run) -> None:
    """For a rehearsal on a copy."""
    assert migration_run.main(["--db", "/a/p.db", "--root", "/b", "--marker", "/c.json"]) == 0
    assert work.calls[0][0] == (Path("/a/p.db"), Path("/b"), Path("/c.json"))


def test_apply_as_root(work: Run, monkeypatch: pytest.MonkeyPatch) -> None:
    """Only with the option, and only then."""
    monkeypatch.setattr(migration_run.os, "geteuid", lambda: 0)
    assert migration_run.main(["--apply"]) == 0
    assert work.calls[0][1] == {"apply": True, "set_aside": False}


def test_old_notes_move_only_when_asked(
    work: Run, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The choice reaches the run, and means nothing for a dry run."""
    monkeypatch.setattr(migration_run.os, "geteuid", lambda: 0)
    assert migration_run.main(["--set-aside"]) == 1
    assert work.calls == []
    assert capsys.readouterr() == ("", "Migration stopped: --set-aside needs --apply\n")
    assert migration_run.main(["--apply", "--set-aside"]) == 0
    assert work.calls[0][1] == {"apply": True, "set_aside": True}


def test_apply_without_sudo(work: Run, capsys: pytest.CaptureFixture[str]) -> None:
    """Said before anything is read."""
    assert migration_run.main(["--apply"]) == 1
    assert work.calls == []
    assert capsys.readouterr() == ("", "Migration stopped: --apply needs sudo\n")


@pytest.mark.parametrize(
    ("error", "said"),
    [
        (
            MigrationError("There is no personal.db at that path."),
            "There is no personal.db at that path.",
        ),
        (OSError("secret"), "OSError"),
        (PermissionError(13, "no", "/secret"), "PermissionError"),
        (sqlite3.OperationalError("secret"), "OperationalError"),
        (subprocess.TimeoutExpired(["secret"], 1), "TimeoutExpired"),
        (KeyError("secret"), "KeyError"),
    ],
)
def test_why_it_stopped(
    work: Run, capsys: pytest.CaptureFixture[str], error: Exception, said: str
) -> None:
    """A refusal in its own words; anything else by name, as its text can hold a path."""
    work.error = error
    assert migration_run.main([]) == 1
    assert capsys.readouterr() == ("", f"Migration stopped: {said}\n")
