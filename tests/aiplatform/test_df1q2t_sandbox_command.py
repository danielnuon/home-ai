"""The sandbox command carries test names and a stamp, never a reviewer's code."""

import shlex
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import probe_gate
from verdict import Probe


def test_command_never_holds_the_code() -> None:
    """Only the fixed runner, a fresh stamp and the names, in order, reach the shell."""
    code = "def test_no_leak():\n    assert 'made-up-marker'"
    probes = (Probe("test_no_leak", code), Probe("test_again", "def test_again():\n    pass"))
    command, stamp = probe_gate._invocation(probes)
    _, second = probe_gate._invocation(probes)

    tokens = shlex.split(command)
    start = ["PYTEST_DISABLE_PLUGIN_AUTOLOAD=1", "python", "-I", "-B", "-c"]
    assert tokens[:5] == start
    assert tokens[6:] == [stamp, "test_no_leak", "test_again"]
    assert "made-up-marker" not in command
    for word in ("--noconftest", "--assert=plain", "teardown", "wasxfail"):
        assert word in tokens[5]
    assert stamp and stamp != second
