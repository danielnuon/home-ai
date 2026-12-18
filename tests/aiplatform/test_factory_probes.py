"""Tests for probe_module and blocks in the verdict module."""

import importlib.util
import sys
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "verdict.py"
_SPEC = importlib.util.spec_from_file_location("verdict_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
vd = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = vd
_SPEC.loader.exec_module(vd)

Probe = vd.Probe
Verdict = vd.Verdict
Finding = vd.Finding
PROBE_HEADER = vd.PROBE_HEADER
probe_module = vd.probe_module
blocks = vd.blocks


def test_no_probes():
    """No probes gives PROBE_HEADER + newline."""
    result = probe_module(())
    assert result == PROBE_HEADER + "\n"


def test_two_probes():
    """Two probes produce header, blank line, probe 1, two blanks, probe 2, trailing newline."""
    p1 = Probe(name="test_foo", code="def test_foo():\n    pass\n")
    p2 = Probe(name="test_bar", code="def test_bar():\n    assert True\n")
    result = probe_module((p1, p2))
    expected = (
        PROBE_HEADER
        + "\n\n"
        + "def test_foo():\n    pass"
        + "\n\n\n"
        + "def test_bar():\n    assert True"
        + "\n"
    )
    assert result == expected


def test_strip_blank_lines():
    """Leading/trailing blank lines in probe code are stripped; inner blanks are kept."""
    code = "\n\ndef test_foo():\n    pass\n\n\n    assert True\n\n"
    p = Probe(name="test_foo", code=code)
    result = probe_module((p,))
    # After strip, leading/trailing blanks removed, inner blanks kept
    stripped_code = "def test_foo():\n    pass\n\n\n    assert True"
    expected = PROBE_HEADER + "\n\n" + stripped_code + "\n"
    assert result == expected


def test_module_compiles():
    """The module text compiles for two valid probes."""
    p1 = Probe(name="test_foo", code="def test_foo():\n    pass\n")
    p2 = Probe(name="test_bar", code="def test_bar():\n    assert True\n")
    text = probe_module((p1, p2))
    compile(text, "probes.py", "exec")


def test_blocks_no_findings():
    """Changes with no findings -> True."""
    v = Verdict(verdict="changes", findings=(), probes=())
    assert blocks(v, 0) is True


def test_blocks_approve_no_findings_zero_failures():
    """Approve, no findings, 0 probe failures -> False."""
    v = Verdict(verdict="approve", findings=(), probes=())
    assert blocks(v, 0) is False


def test_blocks_approve_minor_finding_one_failure():
    """Approve with a minor finding and 1 probe failure -> True."""
    f = Finding(file="a.py", line=1, severity="minor", why="x")
    v = Verdict(verdict="approve", findings=(f,), probes=())
    assert blocks(v, 1) is True


def test_blocks_approve_minor_finding_zero_failures():
    """Approve, minor finding, 0 failures -> False."""
    f = Finding(file="a.py", line=1, severity="minor", why="x")
    v = Verdict(verdict="approve", findings=(f,), probes=())
    assert blocks(v, 0) is False


def test_blocks_blocking_finding_without_probe_failures():
    """A blocking finding blocks even on an approve built outside parse_verdict."""
    f = vd.Finding(file="a.py", line=1, severity="blocking", why="bug")
    assert blocks(vd.Verdict(verdict="approve", findings=(f,), probes=()), 0) is True
