"""Tests for check_source and check_files in the slop check."""

import pytest

from aiplatform.development.slop_check import check_files, check_source


def test_todo_without_id_before_broad_except_same_line() -> None:
    """todo-without-id finding comes before broad-except on the same line."""
    source = "try:\n    pass\nexcept Exception:  # TODO fix\n    pass\n"
    findings = check_source(source)
    assert len(findings) == 2
    assert findings[0].rule == "todo-without-id"
    assert findings[1].rule == "broad-except"


def test_findings_returned_in_line_order() -> None:
    """Findings from different lines come back in line order."""
    source = "try:\n    pass\nexcept Exception:  # TODO fix\n    pass\n"
    findings = check_source(source)
    lines = [f.line for f in findings]
    assert lines == sorted(lines)


def test_check_files_parse_error_and_broad_except() -> None:
    """check_files returns parse error for a.py and broad-except for b.py line 3."""
    b_source = "try:\n    pass\nexcept Exception:\n    pass\n"
    result = check_files({"b.py": b_source, "a.py": "def (", "c.txt": "x"})
    assert result == ["a.py:0: parse: does not parse", "b.py:3: broad-except: except Exception:"]


def test_check_files_paths_sorted_non_py_skipped_empty() -> None:
    """Paths are sorted, non-.py files are skipped, empty mapping gives []."""
    assert check_files({}) == []
    result = check_files(
        {
            "z.py": "def foo():\n    # this function does something\n    pass\n",
            "a.py": "def bar():\n    # this method does something\n    pass\n",
        }
    )
    assert result == [
        "a.py:2: narration: this method does something",
        "z.py:2: narration: this function does something",
    ]


def test_check_files_clean_file_no_lines() -> None:
    """A clean file gives no lines."""
    source = "def foo():\n    pass\n"
    result = check_files({"clean.py": source})
    assert result == []


def test_check_source_unparseable_raises_value_error() -> None:
    """check_source('def (') raises ValueError."""
    with pytest.raises(ValueError):
        check_source("def (")
