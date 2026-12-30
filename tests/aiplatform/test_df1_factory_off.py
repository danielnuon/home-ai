"""Tests for factory_pass._main with the factory switch off.

Verifies that an unarmed factory does not touch credentials, services, or
external APIs when the switch file is absent or is a symlink.
"""

import io
import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

# Insert the local-coder directory at the front so the real modules load.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))

import subprocess

import ci_report
import factory_pass
import github_client
import integrator
import main_heal
import validator

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_env(base: Path):
    """Create a minimal queue + checkout directory tree and return (queue, checkout)."""
    queue = base / "queue"
    checkout = base / "checkout"
    queue.mkdir()
    checkout.mkdir()
    return queue, checkout


def _run_main(queue: Path, checkout: Path, call_list, monkeypatch):
    """Run factory_pass._main and capture stdout, returning (result, output)."""
    # Replace validator._commit with a synthetic 40-hex value.
    monkeypatch.setattr(validator, "_commit", lambda: "a" * 40)

    old_argv = sys.argv
    old_stdout = sys.stdout
    try:
        sys.argv = ["factory_pass", str(queue), str(checkout)]
        captured = io.StringIO()
        monkeypatch.setattr(sys, "stdout", captured)
        result = factory_pass._main()
        output = captured.getvalue()
    finally:
        sys.argv = old_argv
        sys.stdout = old_stdout
    return result, output


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def work_dir():
    """A fresh temporary directory for each test."""
    path = Path(tempfile.mkdtemp(prefix="df1-", dir="/tmp"))
    yield path
    shutil.rmtree(path, ignore_errors=True)


@pytest.fixture()
def call_list():
    """An initially empty list that records which monkey-patched functions are called."""
    return []


@pytest.fixture(autouse=True)
def _patch_everything(call_list, monkeypatch):
    """Monkey-patch every external-facing callable used by _main.

    Each patched function appends its name to *call_list* and then raises
    ``AssertionError`` so that an accidental invocation fails the test.
    """

    def _record(name):
        def decorator(fn):
            def wrapper(*args, **kwargs):
                call_list.append(name)
                raise AssertionError(f"unexpected call to {name}")

            return wrapper

        return decorator

    monkeypatch.setattr(
        github_client,
        "token_from_keychain",
        _record("token_from_keychain")(github_client.token_from_keychain),
    )
    monkeypatch.setattr(
        github_client,
        "urllib_transport",
        _record("urllib_transport")(github_client.urllib_transport),
    )
    monkeypatch.setattr(
        integrator,
        "main",
        _record("integrator.main")(integrator.main),
    )
    monkeypatch.setattr(
        validator,
        "main",
        _record("validator.main")(validator.main),
    )
    monkeypatch.setattr(
        subprocess,
        "run",
        _record("subprocess.run")(subprocess.run),
    )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def test_no_switch_file(work_dir: Path, call_list, monkeypatch):
    """Absent switch file: factory reports off and calls nothing."""
    queue, checkout = _make_env(work_dir)
    # Do not create factory.enabled at all.

    result, output = _run_main(queue, checkout, call_list, monkeypatch)

    assert result == 0
    assert "factory: off" in output
    assert call_list == [], f"unexpected calls recorded: {call_list}"


def test_switch_is_symlink(work_dir: Path, call_list, monkeypatch):
    """Symlink at factory.enabled: factory reports off and calls nothing."""
    queue, checkout = _make_env(work_dir)
    switch_path = queue / "factory.enabled"
    # Create a regular dummy file as the symlink target.
    target = work_dir / "dummy"
    target.write_text("harmless")
    assert target.is_file()
    os.symlink(str(target), str(switch_path))
    assert switch_path.is_file()
    assert switch_path.is_symlink()

    result, output = _run_main(queue, checkout, call_list, monkeypatch)

    assert result == 0
    assert "factory: off" in output
    assert call_list == [], f"unexpected calls recorded: {call_list}"


def test_switch_absent_no_git_calls(work_dir: Path, call_list, monkeypatch):
    """Even if git is called inside run(), an absent switch prevents it."""
    queue, checkout = _make_env(work_dir)
    # No factory.enabled file.

    result, output = _run_main(queue, checkout, call_list, monkeypatch)

    assert result == 0
    # The git call inside run() should never happen because the switch
    # causes an early return before run() is entered.
    assert "subprocess.run" not in call_list
    assert "factory: off" in output
    assert call_list == []


def test_switch_symlink_no_credential_read(work_dir: Path, call_list, monkeypatch):
    """A symlink switch must not trigger any credential reading."""
    queue, checkout = _make_env(work_dir)
    switch_path = queue / "factory.enabled"
    # Create a regular dummy file as the symlink target.
    target = work_dir / "dummy"
    target.write_text("harmless")
    assert target.is_file()
    os.symlink(str(target), str(switch_path))
    assert switch_path.is_file()
    assert switch_path.is_symlink()

    result, output = _run_main(queue, checkout, call_list, monkeypatch)

    assert result == 0
    assert "token_from_keychain" not in call_list
    assert "factory: off" in output
    assert call_list == []


def test_no_ci_report_with_off_switch(work_dir: Path, call_list, monkeypatch):
    """ci_report.report is called by _main but should not invoke GitHub."""
    queue, checkout = _make_env(work_dir)
    # No switch file.

    result, output = _run_main(queue, checkout, call_list, monkeypatch)

    assert result == 0
    # ci_report.report is called by _main; ci_report.SWITCH is checked
    # internally so it must not reach token_from_keychain.
    assert ci_report.SWITCH == "factory.enabled"
    assert "token_from_keychain" not in call_list
    assert "factory: off" in output


def test_main_heal_not_stuck(work_dir: Path, call_list, monkeypatch):
    """main_heal.watch is called but should not reach GitHub when switch is off."""
    queue, checkout = _make_env(work_dir)
    # No switch file.

    result, output = _run_main(queue, checkout, call_list, monkeypatch)

    assert result == 0
    # main_heal.watch is called in _main but its Tools.history() etc. use
    # github_client which is monkeypatched. However, main_heal.watch checks
    # the switch file internally too, so it should not call GitHub.
    assert main_heal.SWITCH == "factory.enabled"
    assert "token_from_keychain" not in call_list
    assert "factory: off" in output
