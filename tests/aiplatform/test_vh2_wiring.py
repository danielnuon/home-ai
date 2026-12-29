"""Verify service startup and shutdown with no real git or sockets.

Patches cli dependencies in aiplatform.aivault.__main__ and invokes actual main
with synthetic argv. Two daemon threads must start before serving; the shared
stop Event is set on shutdown even when the server raises.
"""

import threading
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from aiplatform.aivault import __main__ as mod


class _ThreadRecorder:
    """Recorder that stores Thread calls and controls their start."""

    def __init__(self) -> None:
        self.calls: list[dict] = []

    def __call__(self, *args: object, **kwargs: object) -> MagicMock:
        target = kwargs.get("target") or (args[0] if args else None)
        args_kw = kwargs.get("args", ()) or (args[1:] if len(args) > 1 else ())
        daemon = kwargs.get("daemon", False)
        record = {"target": target, "args": args_kw, "daemon": daemon}
        mock_thread = MagicMock()
        mock_thread.start = MagicMock()
        mock_thread.is_alive = MagicMock(return_value=True)
        self.calls.append(record)
        return mock_thread


class _FakeServer:
    """JsonLineServer replacement whose serve_forever returns immediately."""

    def __init__(self, *args: object, **kwargs: object) -> None:
        self.args = args
        self.kwargs = kwargs
        self.serve_forever_raised: bool = False

    def serve_forever(self) -> None:
        if self.serve_forever_raised:
            raise OSError("fake server failure")


@pytest.fixture()
def fake_server() -> _FakeServer:
    """Return a fresh fake server for each test."""
    return _FakeServer()


@pytest.fixture()
def recorder() -> _ThreadRecorder:
    """Return a fresh thread recorder for each test."""
    return _ThreadRecorder()


def _patched_main(
    recorder: _ThreadRecorder,
    fake_server: _FakeServer,
    tmp_path: Path,
    argv: list[str] | None = None,
) -> int:
    """Run main with all cli dependencies patched."""
    svc = MagicMock()
    svc.handle = MagicMock(return_value={"ok": True})
    svc.refresh = MagicMock(return_value={})

    with (
        patch.object(mod, "GateClient") as mock_gate,
        patch.object(mod, "AuditClient") as mock_audit,
        patch.object(mod, "VaultService", return_value=svc) as mock_svc,
        patch.object(mod, "pwd") as mock_pwd,
        patch.object(mod, "threading") as mock_threading,
    ):
        mock_threading.Thread = recorder
        mock_threading.Event = threading.Event

        mock_svc.return_value = svc

        mock_gate.return_value = MagicMock()
        mock_gate.return_value.__enter__ = MagicMock(return_value=MagicMock())
        mock_gate.return_value.__exit__ = MagicMock(return_value=False)

        audit_client = MagicMock()
        audit_client.emit = MagicMock()
        mock_audit.return_value = audit_client

        mock_pwd.getpwnam.side_effect = lambda name: MagicMock(pw_uid=1000)

        with patch.object(mod, "JsonLineServer", return_value=fake_server):
            return mod.main(argv if argv is not None else [])


def test_index_thread_starts_before_serving(
    recorder: _ThreadRecorder,
    fake_server: _FakeServer,
    tmp_path: Path,
) -> None:
    """index_forever is the first daemon thread started."""
    _patched_main(recorder, fake_server, tmp_path)

    assert len(recorder.calls) >= 1
    first = recorder.calls[0]
    assert first["daemon"] is True
    assert first["target"] is mod.index_forever
    assert first["args"][0] is not None  # service instance
    assert isinstance(first["args"][1], threading.Event)
    assert first["args"][2] == mod.INDEX_EVERY_S


def test_history_forever_thread_starts_after_index(
    recorder: _ThreadRecorder,
    fake_server: _FakeServer,
    tmp_path: Path,
) -> None:
    """history_forever is the second daemon thread started with root, stop and 900.0."""
    _patched_main(recorder, fake_server, tmp_path)

    assert len(recorder.calls) >= 2
    second = recorder.calls[1]
    assert second["daemon"] is True
    # history_forever is referenced from history module at runtime
    assert second["target"].__name__ == "history_forever"
    assert second["args"][0] == tmp_path
    assert isinstance(second["args"][1], threading.Event)
    assert second["args"][2] == 900.0


def test_threads_share_stop_event(
    recorder: _ThreadRecorder,
    fake_server: _FakeServer,
    tmp_path: Path,
) -> None:
    """Both threads receive the same stop Event instance."""
    _patched_main(recorder, fake_server, tmp_path)

    stop1 = recorder.calls[0]["args"][1]
    stop2 = recorder.calls[1]["args"][1]
    assert stop1 is stop2


def test_stop_set_on_normal_shutdown(
    recorder: _ThreadRecorder,
    fake_server: _FakeServer,
    tmp_path: Path,
) -> None:
    """The stop Event is set when serve_forever returns normally."""
    stop_event = threading.Event()
    with patch.object(mod, "threading") as mock_threading:
        mock_threading.Thread = recorder
        mock_threading.Event = lambda: stop_event

        svc = MagicMock()
        svc.handle = MagicMock(return_value={"ok": True})
        svc.refresh = MagicMock(return_value={})

        with (
            patch.object(mod, "VaultService", return_value=svc),
            patch.object(mod, "GateClient") as mock_gate,
            patch.object(mod, "AuditClient") as mock_audit,
            patch.object(mod, "pwd") as mock_pwd,
            patch.object(mod, "JsonLineServer", return_value=fake_server),
        ):
            mock_gate.return_value = MagicMock()
            mock_audit.return_value = MagicMock(emit=MagicMock())
            mock_pwd.getpwnam.side_effect = lambda name: MagicMock(pw_uid=1000)

            mod.main(["--root", str(tmp_path)])

    assert stop_event.is_set()


def test_stop_set_on_server_exception(
    recorder: _ThreadRecorder,
    fake_server: _FakeServer,
    tmp_path: Path,
) -> None:
    """The stop Event is set even when serve_forever raises."""
    stop_event = threading.Event()
    with patch.object(mod, "threading") as mock_threading:
        mock_threading.Thread = recorder
        mock_threading.Event = lambda: stop_event

        svc = MagicMock()
        svc.handle = MagicMock(return_value={"ok": True})
        svc.refresh = MagicMock(return_value={})

        fake_server.serve_forever_raised = True

        with (
            patch.object(mod, "VaultService", return_value=svc),
            patch.object(mod, "GateClient") as mock_gate,
            patch.object(mod, "AuditClient") as mock_audit,
            patch.object(mod, "pwd") as mock_pwd,
            patch.object(mod, "JsonLineServer", return_value=fake_server),
        ):
            mock_gate.return_value = MagicMock()
            mock_audit.return_value = MagicMock(emit=MagicMock())
            mock_pwd.getpwnam.side_effect = lambda name: MagicMock(pw_uid=1000)

            mod.main(["--root", str(tmp_path)])

    assert stop_event.is_set()
