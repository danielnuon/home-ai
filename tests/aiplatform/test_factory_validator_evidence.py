"""Tests for validator.signature and validator.evidence."""

import hashlib
import importlib.util
import sys
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "validator.py"
_SPEC = importlib.util.spec_from_file_location("validator_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
vl = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = vl
_SPEC.loader.exec_module(vl)


def test_signature_is_16_hex():
    """The signature is 16 lowercase hex characters."""
    sig = vl.signature("page /x shows as not built")
    assert len(sig) == 16
    assert all(c in "0123456789abcdef" for c in sig)


def test_signature_matches_hash():
    """The signature equals sha256 of 'validator:' + line, first 16 hex chars."""
    line = "page /x shows as not built"
    expected = hashlib.sha256(b"validator:" + line.encode()).hexdigest()[:16]
    assert vl.signature(line) == expected


def test_same_signature_for_hex_sha_difference():
    """Two lines differing only in a 12-char hex sha have the same signature."""
    line1 = "error 1234567890abcdef in module"
    line2 = "error abcdef1234567890 in module"
    assert vl.signature(line1) == vl.signature(line2)


def test_different_signature_for_page_path_difference():
    """Lines differing in a page path have different signatures."""
    line1 = "page /x shows as not built"
    line2 = "page /y shows as not built"
    assert vl.signature(line1) != vl.signature(line2)


def test_6_char_hex_not_normalized():
    """A 6-character hex run is not normalized (signatures differ)."""
    line1 = "error 123456 in module"
    line2 = "error abcdef in module"
    assert vl.signature(line1) != vl.signature(line2)


def test_evidence_keys_and_values():
    """Evidence has exactly the eight keys with the values in the docstring."""
    line = "some failure line"
    commit = "c" * 40
    now = "2026-12-19T03:00:00Z"
    ev = vl.evidence(line, commit, now)
    assert set(ev.keys()) == {
        "check",
        "command",
        "exit_code",
        "output",
        "first_error",
        "commit",
        "time",
        "signature",
    }
    assert ev["check"] == vl.CHECK_NAME
    assert ev["command"] == "validator"
    assert ev["exit_code"] == 1
    assert ev["output"] == line
    assert ev["first_error"] == line
    assert ev["commit"] == commit
    assert ev["time"] == now
    assert ev["signature"] == vl.signature(line)


def test_evidence_cuts_long_line():
    """A 5,000-character line is cut to 4,000 in output and kept whole in first_error."""
    long_line = "x" * 5000
    ev = vl.evidence(long_line, "c" * 40, "2026-12-19T03:00:00Z")
    assert len(ev["output"]) == vl.MAX_OUTPUT
    assert ev["first_error"] == long_line


def test_normalization_boundaries() -> None:
    """Substitute exactly the fixed token, including for upper-case ids of seven digits."""
    expected = hashlib.sha256(b"validator:bad <hex> / <hex> / 123456").hexdigest()[:16]
    assert vl.signature("bad 123ABCD / 0123456789abcdef / 123456") == expected
