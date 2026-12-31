"""The vault service saves the notes' history in the background without logging private text (vh2)."""

import logging
import threading
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from aiplatform.aivault import __main__ as service
from aiplatform.aivault.history import HistoryError

ROOT = Path("/made-up/vault")


def _run(*results: Exception | None) -> list[tuple[Path, datetime]]:
    """Run the loop until every result was used; return what the snapshots were called with."""
    stop = threading.Event()
    calls: list[tuple[Path, datetime]] = []

    def snap(root: Path, now: datetime) -> bool:
        calls.append((root, now))
        result = results[len(calls) - 1]
        if len(calls) == len(results):
            stop.set()
        if result is not None:
            raise result
        return True

    service.history_forever(ROOT, stop, 0, snap)
    return calls


def test_runs_again_after_a_failure_until_stopped() -> None:
    """Each pass gets the root and a UTC time; a failure doesn't end the loop."""
    calls = _run(None, OSError("x"), None)
    assert [root for root, _ in calls] == [ROOT] * 3
    assert all(now.utcoffset() == timedelta(0) for _, now in calls)


def test_does_nothing_once_stopped() -> None:
    """A loop started after the stop makes no snapshot."""
    stop = threading.Event()
    stop.set()
    service.history_forever(ROOT, stop, 0, lambda *_: pytest.fail("called"))


def test_same_failure_is_logged_once_until_a_pass_works(caplog: pytest.LogCaptureFixture) -> None:
    """Three equal failures give one line, and one more after a pass that worked."""
    bad = HistoryError("add failed with status 128")
    _run(bad, bad, bad, None, bad, HistoryError("init failed with status 1"))
    line = "note history failed: add failed with status 128"
    assert caplog.messages == [line, line, "note history failed: init failed with status 1"]


def test_other_errors_log_only_their_type(caplog: pytest.LogCaptureFixture) -> None:
    """Another error's text can hold a note's path, so neither it nor a traceback is logged."""
    _run(OSError("/made-up/secret-note.md"))
    assert caplog.messages == ["note history failed: OSError"]
    assert "secret-note" not in caplog.text
    assert "Traceback" not in caplog.text


def test_main_starts_the_loop_with_the_root(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The loop runs beside the indexer, on the root given, every 15 minutes, until the end."""
    started = threading.Event()
    seen: list[tuple[Path, threading.Event, float]] = []

    def loop(root: Path, stop: threading.Event, every: float) -> None:
        seen.append((root, stop, every))
        started.set()

    monkeypatch.setattr(service, "history_forever", loop)
    monkeypatch.setattr(service, "index_forever", lambda *_: None)
    monkeypatch.setattr(service.pwd, "getpwnam", lambda _: SimpleNamespace(pw_uid=1))
    for name in ("VaultService", "GateClient", "AuditClient"):
        monkeypatch.setattr(service, name, lambda *_, **__: SimpleNamespace(handle=None, emit=None))
    server = SimpleNamespace(serve_forever=lambda: started.wait(5))
    monkeypatch.setattr(service, "JsonLineServer", lambda *_, **__: server)
    monkeypatch.setattr(logging, "basicConfig", lambda **_: None)

    assert service.main(["--root", str(tmp_path)]) == 0
    [(root, stop, every)] = seen
    assert (root, every) == (tmp_path, 900.0)
    assert stop.is_set()
