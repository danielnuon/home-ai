"""Tests for --batch-decode and --batch-streams flags (R-64)."""

from pathlib import Path
from types import SimpleNamespace
from typing import Any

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

    service.main(["--batch-decode", "--batch-streams", "3", "--token-file", str(token_file)])

    assert engine_kwargs[-1]["batch"] is True
    assert build_calls[-1][2] == 3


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
