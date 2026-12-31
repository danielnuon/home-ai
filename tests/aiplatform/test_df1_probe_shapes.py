"""Reject probes with a mismatched or decorated test function."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import verdict


def test_probe_module_text():
    """probe_gate.module_text matches verdict.probe_module for a valid probe."""
    from probe_gate import module_text

    probe = verdict.Probe("test_one", "def test_one():\n    assert True")
    assert module_text((probe,)) == verdict.probe_module((probe,))


@pytest.mark.parametrize(
    "name,code",
    [
        ("test_one", "def test_two():\n    assert True"),
        ("test_one", "print('hi')\ndef test_one():\n    pass"),
        ("test_one", "@dec\ndef test_one():\n    pass"),
        ("test_one", "def test_one():\n    pass\ndef test_one():\n    pass"),
    ],
)
def test_reject_mismatched_probes(name, code):
    """probe_gate raises ValueError for mismatched probe definitions."""
    from probe_gate import module_text

    probe = verdict.Probe("test_one", code)
    with pytest.raises(ValueError):
        module_text((probe,))
