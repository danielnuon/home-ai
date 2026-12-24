"""Quote every list item that YAML would misread."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import task_queue
import work_plan as wp


def _spec(checks: list[str]) -> str:
    return wp.task_spec({"id": "a1", "checks": checks}, "T", [("Goal", "g")])


# Expected lines for each item
ITEM_SPECS: list[tuple[str, str]] = [
    ("! grep -q old x.py", "  - '! grep -q old x.py'"),
    ("python -c \"d['a: b']\"", "  - 'python -c \"d[''a: b'']\"'"),
    ("echo x #1", "  - 'echo x #1'"),
    ("echo x:", "  - 'echo x:'"),
    ('"a" x', "  - '\"a\" x'"),
    ("", "  - ''"),
    ("ruff check x.py", "  - ruff check x.py"),
    ("grep -q a!b x.py", "  - grep -q a!b x.py"),
]


@pytest.mark.parametrize("item,expected", ITEM_SPECS)
def test_item_line(item: str, expected: str) -> None:
    """Check the exact line written for each item."""
    spec = _spec([item])
    assert expected in spec


@pytest.mark.parametrize("item,expected", ITEM_SPECS)
def test_parse_back(item: str, expected: str) -> None:
    """Check that parse_front reads back the original item."""
    spec = _spec([item])
    result = task_queue.parse_front(spec)
    assert result["checks"] == [item]


def test_parse_back_all_quoted() -> None:
    """For items that need quotes, the written line starts with ``  - '``."""
    quoted_items = {item for item, expected in ITEM_SPECS if expected.startswith("  - '")}
    for item in quoted_items:
        spec = _spec([item])
        for line in spec.splitlines():
            if line.startswith("  - "):
                assert line.startswith("  - '"), f"{item!r} should start with  - '"


@pytest.mark.parametrize("ch", wp.YAML_FIRST)
def test_yaml_first_chars(ch: str) -> None:
    """Check that YAML_FIRST chars cause quoting and parse back correctly."""
    item = ch + " x y"
    spec = _spec([item])
    result = task_queue.parse_front(spec)
    assert result["checks"] == [item]
    # Should be quoted
    for line in spec.splitlines():
        if line.startswith("  - "):
            assert line.startswith("  - '"), f"{item!r} should start with  - '"


@pytest.mark.parametrize("ch", wp.YAML_FIRST)
def test_yaml_first_chars_line(ch: str) -> None:
    """The written line for YAML_FIRST chars starts with ``  - '``."""
    item = ch + " x y"
    spec = _spec([item])
    for line in spec.splitlines():
        if line.startswith("  - "):
            assert line.startswith("  - '"), f"{item!r} should start with  - '"
