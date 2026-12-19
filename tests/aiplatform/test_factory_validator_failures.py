"""Tests for the failures function in scripts/local-coder/validator.py."""

import importlib.util
import sys
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "validator.py"
_SPEC = importlib.util.spec_from_file_location("validator_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
vl = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = vl
_SPEC.loader.exec_module(vl)


def test_good_install():
    """Good install: all pages built, sha matches."""
    result = vl.failures(
        "a" * 40,
        "a" * 40,
        [{"path": "/agents", "status": "built"}],
        ["/agents"],
    )
    assert result == []


def test_installed_empty():
    """installed="" gives 'installed commit unknown' first."""
    result = vl.failures(
        "",
        "a" * 40,
        [{"path": "/agents", "status": "built"}],
        ["/agents"],
    )
    assert result[0] == "installed commit unknown"


def test_different_shas():
    """Different shas give the mismatch message."""
    result = vl.failures(
        "a" * 40,
        "b" * 40,
        [{"path": "/agents", "status": "built"}],
        ["/agents"],
    )
    assert "installed aaaaaaaaaaaa is not main bbbbbbbbbbbb" in result


def test_not_built_status():
    """A page with status not_built gives a failure; partial is fine."""
    result = vl.failures(
        "a" * 40,
        "a" * 40,
        [{"path": "/x", "status": "not_built"}],
        ["/x"],
    )
    assert "page /x shows as not built" in result

    # partial status is fine
    result2 = vl.failures(
        "a" * 40,
        "a" * 40,
        [{"path": "/x", "status": "partial"}],
        ["/x"],
    )
    assert result2 == []


def test_page_absent_from_areas():
    """A page absent from areas gives 'page /y is not in Brain'."""
    result = vl.failures(
        "a" * 40,
        "a" * 40,
        [{"path": "/agents", "status": "built"}],
        ["/y"],
    )
    assert "page /y is not in Brain" in result


def test_duplicate_page_reported_once():
    """A page listed twice is reported once; order follows pages."""
    result = vl.failures(
        "a" * 40,
        "a" * 40,
        [{"path": "/x", "status": "not_built"}],
        ["/x", "/x"],
    )
    assert result == ["page /x shows as not built"]
