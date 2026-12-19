"""Tests for the weakened_tests guard in diffcheck."""

import importlib.util
import sys
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "diffcheck.py"
_SPEC = importlib.util.spec_from_file_location("diffcheck_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
dc = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = dc
_SPEC.loader.exec_module(dc)

weakened_tests = dc.weakened_tests
FileDiff = dc.FileDiff


def test_delete_test_file() -> None:
    """Deleting tests/test_a.py gives ["deletes test file tests/test_a.py"]."""
    fd = FileDiff(
        path="tests/test_a.py",
        created=False,
        deleted=True,
        added=(),
        removed=(),
    )
    result = weakened_tests([fd])
    assert result == ["deletes test file tests/test_a.py"]


def test_remove_def_test_one() -> None:
    """Removing def test_one( from an existing test file gives the removal message."""
    fd = FileDiff(
        path="tests/test_a.py",
        created=False,
        deleted=False,
        added=(),
        removed=("def test_one():",),
    )
    result = weakened_tests([fd])
    assert result == ["removes test test_one in tests/test_a.py"]


def test_remove_async_def_test_two() -> None:
    """Removing async def test_two( also reports the removal."""
    fd = FileDiff(
        path="tests/test_a.py",
        created=False,
        deleted=False,
        added=(),
        removed=("async def test_two():",),
    )
    result = weakened_tests([fd])
    assert result == ["removes test test_two in tests/test_a.py"]


def test_rename_test_body_only() -> None:
    """Removing and re-adding def test_one( (rename of body only) gives nothing."""
    fd = FileDiff(
        path="tests/test_a.py",
        created=False,
        deleted=False,
        added=((1, "def test_one():"),),
        removed=("def test_one():",),
    )
    result = weakened_tests([fd])
    assert result == []


def test_asserts_removed_more_than_gained() -> None:
    """Losing 3 assert lines and gaining 1 gives removes 2 assertions."""
    fd = FileDiff(
        path="tests/test_a.py",
        created=False,
        deleted=False,
        added=((10, "assert x == 1"),),
        removed=(
            "assert a == 1",
            "assert b == 2",
            "assert c == 3",
        ),
    )
    result = weakened_tests([fd])
    assert result == ["removes 2 assertions in tests/test_a.py"]


def test_asserts_gained_more_than_removed() -> None:
    """Losing 1 and gaining 2 gives nothing."""
    fd = FileDiff(
        path="tests/test_a.py",
        created=False,
        deleted=False,
        added=(
            (10, "assert x == 1"),
            (11, "assert y == 2"),
        ),
        removed=("assert a == 1",),
    )
    result = weakened_tests([fd])
    assert result == []


def test_self_assert_equal_counts() -> None:
    """self.assertEqual lines count as assertions."""
    fd = FileDiff(
        path="tests/test_a.py",
        created=False,
        deleted=False,
        added=(),
        removed=(
            "self.assertEqual(a, 1)",
            "self.assertEqual(b, 2)",
        ),
    )
    result = weakened_tests([fd])
    assert result == ["removes 2 assertions in tests/test_a.py"]


def test_added_pytest_mark_skip() -> None:
    """A created test file adding @pytest.mark.skip on line 4 is reported."""
    fd = FileDiff(
        path="tests/test_new.py",
        created=True,
        deleted=False,
        added=(
            (1, "import pytest"),
            (2, ""),
            (3, "def test_something():"),
            (4, "@pytest.mark.skip"),
        ),
        removed=(),
    )
    result = weakened_tests([fd])
    assert result == ["adds pytest.mark.skip in tests/test_new.py:4"]


def test_pragma_no_cover_in_source() -> None:
    """A source file gaining # pragma: no cover is reported."""
    fd = FileDiff(
        path="src/a.py",
        created=False,
        deleted=False,
        added=((10, "# pragma: no cover"),),
        removed=(),
    )
    result = weakened_tests([fd])
    assert result == ["adds pragma: no cover in src/a.py:10"]


def test_removed_asserts_in_non_test_file_not_reported() -> None:
    """Removed asserts in a non-test file (src/a.py) are not reported."""
    fd = FileDiff(
        path="src/a.py",
        created=False,
        deleted=False,
        added=(),
        removed=(
            "assert x == 1",
            "assert y == 2",
        ),
    )
    result = weakened_tests([fd])
    assert result == []


def test_clean_diff_gives_empty() -> None:
    """A clean diff gives []."""
    result = weakened_tests([])
    assert result == []


def test_uses_shared_test_file_definition() -> None:
    """Only test_*.py outside tests/ counts as a test file."""
    files = (
        FileDiff("src/test_data.txt", False, True, (), ("assert old",)),
        FileDiff("src/test_data.py", False, True, (), ()),
    )
    assert weakened_tests(iter(files)) == ["deletes test file src/test_data.py"]


def test_findings_follow_file_and_line_order() -> None:
    """Removed tests stay in diff order even with duplicate method names across classes."""
    removed = (
        "    def test_z():",
        "    async def test_a():",
        "    def test_z():",
        "def test_kept():",
        "    assert ok",
    )
    files = [
        FileDiff("tests/z.py", False, False, ((7, "def test_kept():"),), removed),
        FileDiff("src/a.py", True, False, ((3, "pytest.skip('skip')"),), ()),
    ]
    assert weakened_tests(files) == [
        "removes test test_z in tests/z.py",
        "removes test test_a in tests/z.py",
        "removes test test_z in tests/z.py",
        "removes 1 assertions in tests/z.py",
        "adds pytest.skip( in src/a.py:3",
    ]


def test_only_first_marker_per_added_line() -> None:
    """The leftmost marker wins even when the constant lists another marker first."""
    fd = FileDiff("src/a.py", True, False, ((9, "pytest.xfail(1) # pytest.mark.skip"),), ())
    assert weakened_tests([fd]) == ["adds pytest.xfail( in src/a.py:9"]
