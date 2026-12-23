"""Tests for --batch-decode and --batch-streams flags (R-64)."""

from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock

import pytest

from aiplatform.inference import service


class DummyArbiter:
    """Stands in for the arbiter: start does nothing."""

    def __init__(self, lock: Any, engine: Any, settings: Any) -> None:
        """Keep nothing."""
        self.mode = "L"
        self.state = SimpleNamespace(loaded=set())

    def start(self) -> None:
        """Nothing to start."""


LOCK = SimpleNamespace(plan=SimpleNamespace(batch_streams=2))


def test_build_worker_uses_plan_batch_streams(monkeypatch: pytest.MonkeyPatch) -> None:
    """build_worker(LOCK, object()) passes batch_streams=2."""
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(service, "Arbiter", DummyArbiter)
    monkeypatch.setattr(service, "Worker", lambda arbiter, **kw: calls.append(kw) or kw)
    service.build_worker(LOCK, object())
    assert calls[-1]["batch_streams"] == 2


def test_build_worker_overrides_batch_streams(monkeypatch: pytest.MonkeyPatch) -> None:
    """build_worker(LOCK, object(), 4) passes batch_streams=4."""
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(service, "Arbiter", DummyArbiter)
    monkeypatch.setattr(service, "Worker", lambda arbiter, **kw: calls.append(kw) or kw)
    service.build_worker(LOCK, object(), 4)
    assert calls[-1]["batch_streams"] == 4


def test_help_displays_flags(capsys: pytest.CaptureFixture[str]) -> None:
    """service.main(['--help']) exits 0 and shows flag names, description, and default."""
    with pytest.raises(SystemExit) as exc_info:
        service.main(["--help"])
    assert exc_info.value.code == 0
    out = capsys.readouterr().out
    assert "--batch-decode" in out
    assert "--batch-streams" in out
    assert "concurrent" in out.lower()
    assert "lock" in out.lower()
    assert "default: the lock's plan" in " ".join(out.lower().split())


def test_main_with_batch_flags(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """main([...]) with --batch-decode --batch-streams 3: engine gets batch=True, worker gets 3."""
    engine_kwargs: list[dict[str, Any]] = []
    worker_kwargs: list[dict[str, Any]] = []
    build_calls: list[tuple[Any, Any, Any]] = []

    class FakeWorker:
        def __init__(self, arbiter: Any, **kw: Any) -> None:
            self.arbiter = arbiter
            worker_kwargs.append(kw)

    class FakeServer:
        def __init__(self, *a: Any, **kw: Any) -> None:
            pass

        def serve_forever(self) -> None:
            pass

    lock_data = SimpleNamespace(plan=SimpleNamespace(batch_streams=2), catalog={})

    monkeypatch.setattr(service, "Arbiter", DummyArbiter)
    monkeypatch.setattr(service, "Worker", FakeWorker)
    monkeypatch.setattr(
        service,
        "MlxLmEngine",
        lambda *a, **kw: engine_kwargs.append(kw) or a,
    )
    monkeypatch.setattr(service, "WorkerService", lambda *a, **kw: a)
    monkeypatch.setattr(service, "_Server", FakeServer)
    monkeypatch.setattr(service.lockfile, "load", lambda *a, **kw: lock_data)

    orig_build = service.build_worker

    def recorded_build(lock: Any, engine: Any, streams: Any) -> Any:
        build_calls.append((lock, engine, streams))
        return orig_build(lock, engine, streams)

    monkeypatch.setattr(service, "build_worker", recorded_build)

    token_file = tmp_path / "token"
    token_file.write_text("t")

    log_mock = Mock()
    monkeypatch.setattr(service, "log", log_mock)

    service.main(["--batch-decode", "--batch-streams", "3", "--token-file", str(token_file)])

    assert engine_kwargs[-1]["batch"] is True
    assert build_calls[-1][2] == 3
    call_args = log_mock.info.call_args
    assert call_args is not None
    # call_args[0] is the tuple of positional args to info()
    # first arg is the format string, rest are the values
    fmt = call_args[0][0]
    values = call_args[0][1:]
    assert "mode" in fmt
    assert "batch decode" in fmt
    assert "streams" in fmt
    assert values[0] == "L"
    assert values[2] is True
    assert values[3] == 3


def test_main_without_batch_flags(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Main without flags: batch=False and None."""
    engine_kwargs: list[dict[str, Any]] = []
    worker_kwargs: list[dict[str, Any]] = []
    build_calls: list[tuple[Any, Any, Any]] = []

    class FakeWorker:
        def __init__(self, arbiter: Any, **kw: Any) -> None:
            self.arbiter = arbiter
            worker_kwargs.append(kw)

    class FakeServer:
        def __init__(self, *a: Any, **kw: Any) -> None:
            pass

        def serve_forever(self) -> None:
            pass

    lock_data = SimpleNamespace(plan=SimpleNamespace(batch_streams=2), catalog={})

    monkeypatch.setattr(service, "Arbiter", DummyArbiter)
    monkeypatch.setattr(service, "Worker", FakeWorker)
    monkeypatch.setattr(
        service,
        "MlxLmEngine",
        lambda *a, **kw: engine_kwargs.append(kw) or a,
    )
    monkeypatch.setattr(service, "WorkerService", lambda *a, **kw: a)
    monkeypatch.setattr(service, "_Server", FakeServer)
    monkeypatch.setattr(service.lockfile, "load", lambda *a, **kw: lock_data)

    orig_build = service.build_worker

    def recorded_build(lock: Any, engine: Any, streams: Any) -> Any:
        build_calls.append((lock, engine, streams))
        return orig_build(lock, engine, streams)

    monkeypatch.setattr(service, "build_worker", recorded_build)

    token_file = tmp_path / "token"
    token_file.write_text("t")

    service.main(["--token-file", str(token_file)])

    assert engine_kwargs[-1]["batch"] is False
    assert build_calls[-1][2] is None
