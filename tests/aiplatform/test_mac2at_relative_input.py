"""Tests for the coder's safe relative original names."""

import importlib
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(_HERE))
lead = importlib.import_module("lead")  # noqa: E402


def test_bad_relative_names() -> None:
    """Bad relative names must produce no command."""
    bads = ["", ".", "..", "../other", "src/../q", "/absolute", "a//b", "a/./b", "foo/", "\x00"]
    for name in bads:
        assert lead.keep_originals(iter([name])) == ""


def test_generator_only_bad() -> None:
    """A generator of only bad names produces no command."""
    assert lead.keep_originals(iter([".", "..", "/absolute"])) == ""


def test_normal_and_bad_filtered() -> None:
    """Normal.py produces a command; bad names among good are filtered out."""
    good = lead.keep_originals(iter(["normal.py"]))
    assert good
    mixed = lead.keep_originals(iter(["normal.py", "../other", "a//b"]))
    assert mixed == good


def test_special_names_produce_command() -> None:
    """Names with spaces, quotes, or leading dash produce a command."""
    for name in ["my file.py", "can't.py", "-dash.py"]:
        assert lead.keep_originals(iter([name]))
