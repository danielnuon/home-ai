"""Tests for parse_verdict in scripts/local-coder/verdict.py."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "verdict.py"
_SPEC = importlib.util.spec_from_file_location("verdict_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
vd = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = vd
_SPEC.loader.exec_module(vd)

VerdictError = vd.VerdictError
Verdict = vd.Verdict
Finding = vd.Finding
Probe = vd.Probe
parse_verdict = vd.parse_verdict
MAX_FINDINGS = vd.MAX_FINDINGS
MAX_PROBES = vd.MAX_PROBES
MAX_WHY = vd.MAX_WHY
MAX_PROBE_CODE = vd.MAX_PROBE_CODE
MAX_TEXT = vd.MAX_TEXT


def _make_json(verdict, findings, probes):
    return json.dumps({"verdict": verdict, "findings": findings, "probes": probes})


# --- Test 1: Clean approve ---


def test_clean_approve_bare_json():
    """A clean approve with no findings or probes, as bare JSON."""
    text = _make_json("approve", [], [])
    result = parse_verdict(text)
    assert result.verdict == "approve"
    assert result.findings == ()
    assert result.probes == ()


def test_clean_approve_inside_prose():
    """A clean approve inside prose with a fenced block."""
    json_str = _make_json("approve", [], [])
    text = "Some prose before.\n```json\n" + json_str + "\n```\nSome prose after."
    result = parse_verdict(text)
    assert result.verdict == "approve"
    assert result.findings == ()
    assert result.probes == ()


# --- Test 2: Two fenced blocks, last one wins ---


def test_two_fenced_blocks_last_wins():
    """Two fenced blocks: the last one wins."""
    first = _make_json(
        "changes",
        [{"file": "a.py", "line": 1, "severity": "minor", "why": "old"}],
        [],
    )
    second = _make_json("approve", [], [])
    text = "```json\n" + first + "\n```\nmore text\n```json\n" + second + "\n```"
    result = parse_verdict(text)
    assert result.verdict == "approve"


# --- Test 3: Extra key, missing key, or verdict "maybe" raise VerdictError ---


def test_extra_key_raises():
    """Extra key raises VerdictError."""
    text = _make_json("approve", [], [])
    text = text[:-1] + ', "extra": 1}'
    with pytest.raises(VerdictError):
        parse_verdict(text)


def test_missing_key_raises():
    """Missing key raises VerdictError."""
    text = _make_json("approve", [], [])
    text = text.replace('"probes"', '"x"')
    with pytest.raises(VerdictError):
        parse_verdict(text)


def test_verdict_maybe_raises():
    """Verdict "maybe" raises VerdictError."""
    text = _make_json("maybe", [], [])
    with pytest.raises(VerdictError):
        parse_verdict(text)


# --- Test 4: Finding refusals ---


def test_finding_file_absolute():
    """File "/etc/x" raises."""
    data = [{"file": "/etc/x", "line": 1, "severity": "minor", "why": "x"}]
    text = _make_json("changes", data, [])
    with pytest.raises(VerdictError):
        parse_verdict(text)


def test_finding_file_dotdot():
    """File "a/../b" raises."""
    data = [{"file": "a/../b", "line": 1, "severity": "minor", "why": "x"}]
    text = _make_json("changes", data, [])
    with pytest.raises(VerdictError):
        parse_verdict(text)


def test_finding_file_backslash():
    r"""File "a\b" raises."""
    data = [{"file": "a\\b", "line": 1, "severity": "minor", "why": "x"}]
    text = _make_json("changes", data, [])
    with pytest.raises(VerdictError):
        parse_verdict(text)


def test_finding_file_empty():
    """File "" raises."""
    data = [{"file": "", "line": 1, "severity": "minor", "why": "x"}]
    text = _make_json("changes", data, [])
    with pytest.raises(VerdictError):
        parse_verdict(text)


def test_finding_line_zero():
    """Line 0 raises."""
    data = [{"file": "a.py", "line": 0, "severity": "minor", "why": "x"}]
    text = _make_json("changes", data, [])
    with pytest.raises(VerdictError):
        parse_verdict(text)


def test_finding_line_bool():
    """Line True raises."""
    data = [{"file": "a.py", "line": True, "severity": "minor", "why": "x"}]
    text = _make_json("changes", data, [])
    with pytest.raises(VerdictError):
        parse_verdict(text)


def test_finding_line_string():
    """Line "3" raises."""
    data = [{"file": "a.py", "line": "3", "severity": "minor", "why": "x"}]
    text = _make_json("changes", data, [])
    with pytest.raises(VerdictError):
        parse_verdict(text)


def test_finding_severity_major():
    """Severity "major" raises."""
    data = [{"file": "a.py", "line": 1, "severity": "major", "why": "x"}]
    text = _make_json("changes", data, [])
    with pytest.raises(VerdictError):
        parse_verdict(text)


def test_finding_why_empty():
    """Why empty raises."""
    data = [{"file": "a.py", "line": 1, "severity": "minor", "why": ""}]
    text = _make_json("changes", data, [])
    with pytest.raises(VerdictError):
        parse_verdict(text)


def test_finding_why_501_chars():
    """Why 501 chars raises."""
    data = [{"file": "a.py", "line": 1, "severity": "minor", "why": "x" * 501}]
    text = _make_json("changes", data, [])
    with pytest.raises(VerdictError):
        parse_verdict(text)


# --- Test 5: Probe refusals ---


def test_probe_name_check_x():
    """Name "check_x" raises (doesn't match PROBE_NAME)."""
    data = [{"name": "check_x", "code": "def check_x(): pass"}]
    text = _make_json("changes", [], data)
    with pytest.raises(VerdictError):
        parse_verdict(text)


def test_probe_name_test_X():
    """Name "test_X" raises (uppercase not allowed)."""
    data = [{"name": "test_X", "code": "def test_X(): pass"}]
    text = _make_json("changes", [], data)
    with pytest.raises(VerdictError):
        parse_verdict(text)


def test_probe_duplicate_names():
    """Duplicate names raise."""
    data = [
        {"name": "test_a", "code": "def test_a(): pass"},
        {"name": "test_a", "code": "def test_a(): pass"},
    ]
    text = _make_json("changes", [], data)
    with pytest.raises(VerdictError):
        parse_verdict(text)


def test_probe_code_without_def():
    """Code without def <name>( raises."""
    data = [{"name": "test_a", "code": "no def here"}]
    text = _make_json("changes", [], data)
    with pytest.raises(VerdictError):
        parse_verdict(text)


def test_probe_code_4001_chars():
    """Code of 4001 chars raises."""
    code = "def test_a():\n    " + "x" * 4000
    data = [{"name": "test_a", "code": code}]
    text = _make_json("changes", [], data)
    with pytest.raises(VerdictError):
        parse_verdict(text)


# --- Test 6: 31 findings or 11 probes raise ---


def test_31_findings_raises():
    """31 findings raises."""
    findings = [{"file": "a.py", "line": 1, "severity": "minor", "why": "x"}] * 31
    text = _make_json("changes", findings, [])
    with pytest.raises(VerdictError):
        parse_verdict(text)


def test_11_probes_raises():
    """11 probes raises."""
    probes = [{"name": f"test_p{i}", "code": f"def test_p{i}(): pass"} for i in range(11)]
    text = _make_json("changes", [], probes)
    with pytest.raises(VerdictError):
        parse_verdict(text)


# --- Test 7: approve with blocking raises; approve with minor passes ---


def test_approve_with_blocking_raises():
    """Approve with a blocking finding raises."""
    data = [{"file": "a.py", "line": 1, "severity": "blocking", "why": "x"}]
    text = _make_json("approve", data, [])
    with pytest.raises(VerdictError):
        parse_verdict(text)


def test_approve_with_minor_passes():
    """Approve with a minor finding passes."""
    data = [{"file": "a.py", "line": 1, "severity": "minor", "why": "x"}]
    text = _make_json("approve", data, [])
    result = parse_verdict(text)
    assert result.verdict == "approve"
    assert len(result.findings) == 1
    assert result.findings[0].severity == "minor"


# --- Test 8: Long reply and invalid JSON ---


def test_reply_too_long_raises():
    """A reply of 60_001 chars raises without parsing."""
    text = "x" * 60001
    with pytest.raises(VerdictError):
        parse_verdict(text)


def test_invalid_json_raises_verdict_error():
    """Invalid JSON raises VerdictError (not json.JSONDecodeError)."""
    text = "not json at all"
    with pytest.raises(VerdictError):
        parse_verdict(text)


# --- Test 9: Valid changes verdict ---


def test_changes_verdict_returns_tuples():
    """A valid changes verdict returns tuples of Finding and Probe."""
    findings = [
        {"file": "src/main.py", "line": 42, "severity": "blocking", "why": "bug here"},
        {"file": "src/util.py", "line": 10, "severity": "minor", "why": "style"},
    ]
    probes = [
        {"name": "test_main", "code": "def test_main():\n    pass"},
        {"name": "test_util", "code": "def test_util():\n    pass"},
    ]
    text = _make_json("changes", findings, probes)
    result = parse_verdict(text)
    assert result.verdict == "changes"
    assert isinstance(result.findings, tuple)
    assert isinstance(result.probes, tuple)
    assert len(result.findings) == 2
    assert len(result.probes) == 2
    f0 = result.findings[0]
    assert f0.file == "src/main.py"
    assert f0.line == 42
    assert f0.severity == "blocking"
    assert f0.why == "bug here"
    f1 = result.findings[1]
    assert f1.file == "src/util.py"
    assert f1.line == 10
    assert f1.severity == "minor"
    assert f1.why == "style"
    p0 = result.probes[0]
    assert p0.name == "test_main"
    assert p0.code == "def test_main():\n    pass"
    p1 = result.probes[1]
    assert p1.name == "test_util"
    assert p1.code == "def test_util():\n    pass"


def test_limits_are_inclusive():
    """Every limit accepts a value exactly at the limit."""
    finding = {"file": "a.py", "line": 1, "severity": "minor", "why": "w" * MAX_WHY}
    code = "def test_x():\n    pass\n"
    probes = [
        {"name": f"test_p{i}", "code": code.replace("test_x", f"test_p{i}")}
        for i in range(MAX_PROBES)
    ]
    probes[0]["code"] = probes[0]["code"].ljust(MAX_PROBE_CODE, "#")
    text = _make_json("changes", [finding] * MAX_FINDINGS, probes)
    result = parse_verdict(text.ljust(MAX_TEXT))
    assert len(result.findings) == MAX_FINDINGS
    assert len(result.probes) == MAX_PROBES
