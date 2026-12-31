"""Tests for the four private helpers added after run_contained."""

import importlib.util
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_SPEC = importlib.util.spec_from_file_location("task_queue", _PATH)
assert _SPEC is not None and _SPEC.loader is not None

tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)


def _make_run() -> Any:
    """Return a SimpleNamespace mimicking the run object."""
    return SimpleNamespace(
        run_args=lambda check_dir, cls: ["--some-arg"],
        proxy_problems=lambda cid: None,
        IMAGE="test-image:latest",
    )


def _make_run_with_proxy(problems: list[str] | None = None) -> Any:
    """Return a SimpleNamespace with optional proxy_problems."""
    return SimpleNamespace(
        run_args=lambda check_dir, cls: ["--some-arg"],
        proxy_problems=lambda cid: problems,
        IMAGE="test-image:latest",
    )


# ── _base_file ──────────────────────────────────────────────────────────────


def test_base_file_exit_0(tmp_path: Path, monkeypatch: Any) -> None:
    """Exit 0 returns the stdout."""
    captured: list[Any] = []

    def fake_run(cmd, **kwargs):
        captured.append((cmd, kwargs))
        result = subprocess.CompletedProcess(cmd, 0, stdout="file content\n", stderr="")
        return result

    monkeypatch.setattr(subprocess, "run", fake_run)
    result = tq._base_file("abc123", "README.md")
    assert result == "file content\n"
    assert captured[0][0] == ["git", "-C", tq.REPO, "show", "abc123:README.md"]
    assert captured[0][1]["timeout"] == 60


def test_base_file_exit_128(tmp_path: Path, monkeypatch: Any) -> None:
    """Exit 128 returns None."""
    captured: list[Any] = []

    def fake_run(cmd, **kwargs):
        captured.append((cmd, kwargs))
        result = subprocess.CompletedProcess(cmd, 128, stdout="", stderr="")
        return result

    monkeypatch.setattr(subprocess, "run", fake_run)
    result = tq._base_file("abc123", "README.md")
    assert result is None


# ── _write_new ──────────────────────────────────────────────────────────────


def test_write_new(tmp_path: Path) -> None:
    """Writes the text to a new file."""
    p = tmp_path / "new.txt"
    tq._write_new(p, "hello")
    assert p.read_text() == "hello"


def test_write_new_existing(tmp_path: Path) -> None:
    """An existing file keeps its text and raises OSError."""
    p = tmp_path / "existing.txt"
    p.write_text("original")
    try:
        tq._write_new(p, "hello")
    except OSError:
        pass
    else:
        raise AssertionError("Expected OSError")
    assert p.read_text() == "original"


def test_write_new_symlink(tmp_path: Path) -> None:
    """A symbolic link to another file raises and that file keeps its text."""
    target = tmp_path / "target.txt"
    target.write_text("target content")
    link = tmp_path / "link.txt"
    link.symlink_to(target)
    try:
        tq._write_new(link, "hello")
    except OSError:
        pass
    else:
        raise AssertionError("Expected OSError")
    assert target.read_text() == "target content"


# ── _read_report ────────────────────────────────────────────────────────────


def test_read_report(tmp_path: Path) -> None:
    """Reads the text from a regular file."""
    p = tmp_path / "report.txt"
    p.write_text("report data")
    assert tq._read_report(p) == "report data"


def test_read_report_symlink(tmp_path: Path) -> None:
    """A symbolic link raises OSError."""
    target = tmp_path / "target.txt"
    target.write_text("target")
    link = tmp_path / "link.txt"
    link.symlink_to(target)
    try:
        tq._read_report(link)
    except OSError:
        pass
    else:
        raise AssertionError("Expected OSError")


def test_read_report_folder(tmp_path: Path) -> None:
    """A folder raises OSError."""
    d = tmp_path / "dir"
    d.mkdir()
    try:
        tq._read_report(d)
    except OSError:
        pass
    else:
        raise AssertionError("Expected OSError")


def test_read_report_fifo(tmp_path: Path) -> None:
    """A FIFO raises OSError without hanging."""
    fifo = tmp_path / "myfifo"
    os.mkfifo(fifo)
    try:
        tq._read_report(fifo)
    except OSError:
        pass
    else:
        raise AssertionError("Expected OSError")


def test_read_report_missing(tmp_path: Path) -> None:
    """A missing file raises OSError."""
    p = tmp_path / "missing.txt"
    try:
        tq._read_report(p)
    except OSError:
        pass
    else:
        raise AssertionError("Expected OSError")


def test_read_report_too_large(tmp_path: Path) -> None:
    """1,000,001 bytes raises OSError."""
    p = tmp_path / "big.txt"
    p.write_bytes(b"x" * 1_000_001)
    try:
        tq._read_report(p)
    except OSError:
        pass
    else:
        raise AssertionError("Expected OSError")


def test_read_report_non_utf8(tmp_path: Path) -> None:
    """Bytes that are not UTF-8 don't raise."""
    p = tmp_path / "binary.txt"
    p.write_bytes(b"\xff\xfe\x00\x01")
    result = tq._read_report(p)
    assert isinstance(result, str)


# ── run_contained ───────────────────────────────────────────────────────────


def test_run_contained_exit_0(tmp_path: Path, monkeypatch: Any) -> None:
    """Exit 0 gives (True, 'exit 0')."""
    log = tmp_path / "log.txt"

    def fake_sh(cmd, log_path, timeout=600, cwd=None):
        return 0

    monkeypatch.setattr(tq, "sh", fake_sh)

    captured: list[Any] = []

    def fake_subprocess_run(cmd, **kw):
        if cmd[0] == "docker" and cmd[1] == "create":
            captured.append(cmd)
            return SimpleNamespace(returncode=0, stdout="cid\n")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(subprocess, "run", fake_subprocess_run)

    run = _make_run()
    result = tq.run_contained(run, tmp_path, "MyClass", "echo hi", log)
    assert result == (True, "exit 0")
    assert captured[0] == [
        "docker",
        "create",
        "--some-arg",
        "-e",
        "PYTHONPATH=/work/src:/work",
        "-e",
        "HOME=/tmp",
        "-w",
        "/work",
        "test-image:latest",
        "sh",
        "-c",
        "echo hi",
    ]


def test_run_contained_exit_3(tmp_path: Path, monkeypatch: Any) -> None:
    """Exit 3 gives (False, 'exit 3')."""
    log = tmp_path / "log.txt"

    def fake_sh(cmd, log_path, timeout=600, cwd=None):
        return 3

    monkeypatch.setattr(tq, "sh", fake_sh)

    def fake_subprocess_run(cmd, **kw):
        if cmd[0] == "docker" and cmd[1] == "create":
            return SimpleNamespace(returncode=0, stdout="cid\n")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(subprocess, "run", fake_subprocess_run)

    run = _make_run()
    result = tq.run_contained(run, tmp_path, "MyClass", "echo hi", log)
    assert result == (False, "exit 3")


def test_run_contained_timeout_900(tmp_path: Path, monkeypatch: Any) -> None:
    """run_contained uses timeout=900."""
    log = tmp_path / "log.txt"
    sh_calls: list[Any] = []

    def fake_sh(cmd, log_path, timeout=600, cwd=None):
        sh_calls.append((cmd, timeout))
        return 0

    monkeypatch.setattr(tq, "sh", fake_sh)

    def fake_subprocess_run(cmd, **kw):
        if cmd[0] == "docker" and cmd[1] == "create":
            return SimpleNamespace(returncode=0, stdout="cid\n")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(subprocess, "run", fake_subprocess_run)

    run = _make_run()
    tq.run_contained(run, tmp_path, "MyClass", "echo hi", log)
    assert sh_calls[0][1] == 900


def test_run_contained_proxy_refused(tmp_path: Path, monkeypatch: Any) -> None:
    """Problems ['a', 'b'] give (False, 'containment refused: a; b') and sh is not called."""
    log = tmp_path / "log.txt"
    sh_called = []

    def fake_sh(cmd, log_path, timeout=600, cwd=None):
        sh_called.append(True)
        return 0

    monkeypatch.setattr(tq, "sh", fake_sh)

    def fake_subprocess_run(cmd, **kw):
        if cmd[0] == "docker" and cmd[1] == "create":
            return SimpleNamespace(returncode=0, stdout="cid\n")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(subprocess, "run", fake_subprocess_run)

    run = _make_run_with_proxy(problems=["a", "b"])
    result = tq.run_contained(run, tmp_path, "MyClass", "echo hi", log)
    assert result == (False, "containment refused: a; b")
    assert len(sh_called) == 0


def test_run_contained_failed_create(tmp_path: Path, monkeypatch: Any) -> None:
    """A failed create gives the last 200 chars of stderr."""
    log = tmp_path / "log.txt"
    sh_called = []

    def fake_sh(cmd, log_path, timeout=600, cwd=None):
        sh_called.append(True)
        return 0

    monkeypatch.setattr(tq, "sh", fake_sh)

    long_error = "x" * 300

    def fake_subprocess_run(cmd, **kw):
        if cmd[0] == "docker" and cmd[1] == "create":
            return SimpleNamespace(returncode=1, stdout="", stderr=long_error)
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(subprocess, "run", fake_subprocess_run)

    run = _make_run()
    result = tq.run_contained(run, tmp_path, "MyClass", "echo hi", log)
    assert result == (False, long_error[-200:])
    assert len(sh_called) == 0


# ── _gate_run ───────────────────────────────────────────────────────────────


def test_gate_run_success(tmp_path: Path, monkeypatch: Any) -> None:
    """A fake sh appends text to the log and returns 1, giving (1, <text>)."""
    log = tmp_path / "log.txt"
    log.write_text("old content\n")

    captured_cmds: list[Any] = []

    def fake_sh(cmd, log_path, timeout=600, cwd=None):
        captured_cmds.append((cmd, log_path, timeout))
        with log_path.open("a") as f:
            f.write("new output\n")
        return 1

    monkeypatch.setattr(tq, "sh", fake_sh)

    def fake_subprocess_run(cmd, **kw):
        if cmd[0] == "docker" and cmd[1] == "create":
            return SimpleNamespace(returncode=0, stdout="cid\n")
        return SimpleNamespace(returncode=0, stdout="2030-01-02T03:04:05Z\n")

    monkeypatch.setattr(subprocess, "run", fake_subprocess_run)

    run = _make_run_with_proxy()
    code, output = tq._gate_run(run, tmp_path, "MyClass", "echo hi", 60, log)
    assert code == 1
    assert output == "new output\n"
    assert captured_cmds[0][0] == ["docker", "start", "-a", "cid"]
    assert captured_cmds[0][2] == 60


@pytest.mark.parametrize(("known", "started"), [(0, "0001-01-01T00:00:00Z\n"), (1, "")])
def test_gate_run_never_started(tmp_path: Path, monkeypatch: Any, known: int, started: str) -> None:
    """A container that Docker made but never ran is trouble with the machine, not a result."""
    asked: list[list[str]] = []

    def fake_subprocess_run(cmd, **kw):
        asked.append(cmd)
        if cmd[1] == "create":
            return SimpleNamespace(returncode=0, stdout="cid\n")
        return SimpleNamespace(returncode=known, stdout=started)

    monkeypatch.setattr(subprocess, "run", fake_subprocess_run)
    monkeypatch.setattr(tq, "sh", lambda *a, **k: 1)
    log = tmp_path / "log.txt"
    log.write_text("")
    with pytest.raises(tq.AttemptFailed) as failed:
        tq._gate_run(_make_run_with_proxy(), tmp_path, "MyClass", "echo hi", 60, log)
    assert failed.value.infra
    assert asked[-1] == ["docker", "rm", "-f", "cid"]


def test_gate_run_large_output(tmp_path: Path, monkeypatch: Any) -> None:
    """150,000 bytes: print 50,000 'a' then 100,000 'b', expect only 'b'."""
    log = tmp_path / "log.txt"
    log.write_text("a" * 50_000)

    def fake_sh(cmd, log_path, timeout=600, cwd=None):
        with log_path.open("a") as f:
            f.write("b" * 100_000)
        return 0

    monkeypatch.setattr(tq, "sh", fake_sh)

    def fake_subprocess_run(cmd, **kw):
        if cmd[0] == "docker" and cmd[1] == "create":
            return SimpleNamespace(returncode=0, stdout="cid\n")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(subprocess, "run", fake_subprocess_run)

    run = _make_run_with_proxy()
    code, output = tq._gate_run(run, tmp_path, "MyClass", "echo hi", 60, log)
    assert code == 0
    assert len(output) == 100_000
    assert output == "b" * 100_000


def test_gate_run_large_output_non_utf8(tmp_path: Path, monkeypatch: Any) -> None:
    """Non-UTF-8 output doesn't raise."""
    log = tmp_path / "log.txt"
    log.write_bytes(b"\xff\xfe")

    def fake_sh(cmd, log_path, timeout=600, cwd=None):
        with log_path.open("ab") as f:
            f.write(b"\xff\xfe\x00\x01")
        return 0

    monkeypatch.setattr(tq, "sh", fake_sh)

    def fake_subprocess_run(cmd, **kw):
        if cmd[0] == "docker" and cmd[1] == "create":
            return SimpleNamespace(returncode=0, stdout="cid\n")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(subprocess, "run", fake_subprocess_run)

    run = _make_run_with_proxy()
    code, output = tq._gate_run(run, tmp_path, "MyClass", "echo hi", 60, log)
    assert code == 0
    assert isinstance(output, str)


def test_gate_run_missing_log(tmp_path: Path, monkeypatch: Any) -> None:
    """A log that does not exist yet works."""
    log = tmp_path / "log.txt"
    assert not log.exists()

    def fake_sh(cmd, log_path, timeout=600, cwd=None):
        with log_path.open("a") as f:
            f.write("new output\n")
        return 0

    monkeypatch.setattr(tq, "sh", fake_sh)

    def fake_subprocess_run(cmd, **kw):
        if cmd[0] == "docker" and cmd[1] == "create":
            return SimpleNamespace(returncode=0, stdout="cid\n")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(subprocess, "run", fake_subprocess_run)

    run = _make_run_with_proxy()
    code, output = tq._gate_run(run, tmp_path, "MyClass", "echo hi", 60, log)
    assert code == 0
    assert output == "new output\n"


def test_gate_run_timeout(tmp_path: Path, monkeypatch: Any) -> None:
    """TimeoutExpired gives (124, '')."""
    log = tmp_path / "log.txt"

    def fake_sh(cmd, log_path, timeout=600, cwd=None):
        raise subprocess.TimeoutExpired(cmd, timeout)

    monkeypatch.setattr(tq, "sh", fake_sh)

    def fake_subprocess_run(cmd, **kw):
        if cmd[0] == "docker" and cmd[1] == "create":
            return SimpleNamespace(returncode=0, stdout="cid\n")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(subprocess, "run", fake_subprocess_run)

    run = _make_run_with_proxy()
    code, output = tq._gate_run(run, tmp_path, "MyClass", "echo hi", 60, log)
    assert code == 124
    assert output == ""


def test_gate_run_proxy_problem(tmp_path: Path, monkeypatch: Any) -> None:
    """A proxy problem is not the task's fault, and sh is never called."""
    log = tmp_path / "log.txt"
    sh_called = []

    def fake_sh(cmd, log_path, timeout=600, cwd=None):
        sh_called.append(True)
        return 0

    monkeypatch.setattr(tq, "sh", fake_sh)

    def fake_subprocess_run(cmd, **kw):
        if cmd[0] == "docker" and cmd[1] == "create":
            return SimpleNamespace(returncode=0, stdout="cid\n")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(subprocess, "run", fake_subprocess_run)

    run = _make_run_with_proxy(problems=["some problem"])
    with pytest.raises(tq.AttemptFailed) as stop:
        tq._gate_run(run, tmp_path, "MyClass", "echo hi", 60, log)
    assert (stop.value.note, stop.value.infra) == ("gate: containment refused", True)
    assert len(sh_called) == 0


def test_gate_run_failed_create(tmp_path: Path, monkeypatch: Any) -> None:
    """A failed create is not the task's fault."""
    log = tmp_path / "log.txt"
    sh_called = []

    def fake_sh(cmd, log_path, timeout=600, cwd=None):
        sh_called.append(True)
        return 0

    monkeypatch.setattr(tq, "sh", fake_sh)

    def fake_subprocess_run(cmd, **kw):
        if cmd[0] == "docker" and cmd[1] == "create":
            return SimpleNamespace(returncode=1, stdout="", stderr="create error")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(subprocess, "run", fake_subprocess_run)

    run = _make_run_with_proxy()
    with pytest.raises(tq.AttemptFailed) as stop:
        tq._gate_run(run, tmp_path, "MyClass", "echo hi", 60, log)
    assert (stop.value.note, stop.value.infra) == ("gate: the sandbox could not be made", True)
    assert len(sh_called) == 0


def test_gate_run_container_removed_on_success(tmp_path: Path, monkeypatch: Any) -> None:
    """The container is removed in every case where it was created."""
    log = tmp_path / "log.txt"
    rm_calls: list[Any] = []

    def fake_sh(cmd, log_path, timeout=600, cwd=None):
        with log_path.open("a") as f:
            f.write("output\n")
        return 0

    monkeypatch.setattr(tq, "sh", fake_sh)

    def fake_subprocess_run(cmd, **kw):
        if cmd[0] == "docker" and cmd[1] == "create":
            return SimpleNamespace(returncode=0, stdout="cid-to-remove\n")
        if cmd[0] == "docker" and cmd[1] == "rm":
            rm_calls.append(cmd)
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(subprocess, "run", fake_subprocess_run)

    run = _make_run_with_proxy()
    tq._gate_run(run, tmp_path, "MyClass", "echo hi", 60, log)
    assert len(rm_calls) == 1
    assert rm_calls[0] == ["docker", "rm", "-f", "cid-to-remove"]


def test_gate_run_container_removed_on_proxy(tmp_path: Path, monkeypatch: Any) -> None:
    """The container is removed even when proxy refuses."""
    log = tmp_path / "log.txt"
    rm_calls: list[Any] = []

    def fake_subprocess_run(cmd, **kw):
        if cmd[0] == "docker" and cmd[1] == "create":
            return SimpleNamespace(returncode=0, stdout="cid-to-remove\n")
        if cmd[0] == "docker" and cmd[1] == "rm":
            rm_calls.append(cmd)
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(subprocess, "run", fake_subprocess_run)

    run = _make_run_with_proxy(problems=["refused"])
    with pytest.raises(tq.AttemptFailed) as stop:
        tq._gate_run(run, tmp_path, "MyClass", "echo hi", 60, log)
    assert (stop.value.note, stop.value.infra) == ("gate: containment refused", True)
    assert len(rm_calls) == 1


def test_gate_run_container_removed_on_timeout(tmp_path: Path, monkeypatch: Any) -> None:
    """The container is removed even on TimeoutExpired."""
    log = tmp_path / "log.txt"
    rm_calls: list[Any] = []

    def fake_sh(cmd, log_path, timeout=600, cwd=None):
        raise subprocess.TimeoutExpired(cmd, timeout)

    monkeypatch.setattr(tq, "sh", fake_sh)

    def fake_subprocess_run(cmd, **kw):
        if cmd[0] == "docker" and cmd[1] == "create":
            return SimpleNamespace(returncode=0, stdout="cid-to-remove\n")
        if cmd[0] == "docker" and cmd[1] == "rm":
            rm_calls.append(cmd)
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(subprocess, "run", fake_subprocess_run)

    run = _make_run_with_proxy()
    tq._gate_run(run, tmp_path, "MyClass", "echo hi", 60, log)
    assert len(rm_calls) == 1


def test_gate_run_container_removed_on_failed_create(tmp_path: Path, monkeypatch: Any) -> None:
    """A failed create is not the task's fault, and there is no container to remove."""
    log = tmp_path / "log.txt"
    rm_calls: list[Any] = []

    def fake_subprocess_run(cmd, **kw):
        if cmd[0] == "docker" and cmd[1] == "create":
            return SimpleNamespace(returncode=1, stdout="", stderr="error")
        if cmd[0] == "docker" and cmd[1] == "rm":
            rm_calls.append(cmd)
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(subprocess, "run", fake_subprocess_run)

    run = _make_run_with_proxy()
    with pytest.raises(tq.AttemptFailed) as stop:
        tq._gate_run(run, tmp_path, "MyClass", "echo hi", 60, log)
    assert (stop.value.note, stop.value.infra) == ("gate: the sandbox could not be made", True)
    # No container was created, so no removal
    assert len(rm_calls) == 0
