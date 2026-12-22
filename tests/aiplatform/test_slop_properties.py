"""Property tests for check_source and check_files in the slop check."""

import keyword
import textwrap
from collections.abc import Mapping

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.development.slop_check import (
    RULES,
    Finding,
    check_files,
    check_source,
)

# ---------------------------------------------------------------------------
# Strategies
# ---------------------------------------------------------------------------

# Bounded arbitrary text (max 400 chars) that may be invalid Python.
_arbitrary_text = st.text(min_size=0, max_size=400)

# Safe identifier names for building valid Python templates.
_SAFE_ID = st.text(alphabet="abcdefghijklmnopqrstuvwxyz_", min_size=1, max_size=12).filter(
    lambda n: n not in keyword.kwlist
)

# A strategy that produces valid small Python templates.
_valid_template = st.builds(
    lambda name, body: f"def {name}():\n    {body}\n",
    name=_SAFE_ID,
    body=st.one_of(
        st.just("pass"),
        st.just("return None"),
        st.just("# TODO fix this\n    pass"),
        st.just("#\n    pass"),
        st.just("pass"),
        st.just("# this function does something\n    pass"),
        st.just("# TODO: address this\n    pass"),
        st.just("pass\n\n    pass"),
    ),
)

# Strategy for small path-to-text dicts with .py and .txt paths.
_small_file_dict = st.dictionaries(
    st.text(min_size=1, max_size=20, alphabet="abcdefghijklmnopqrstuvwxyz_.py"),
    _arbitrary_text,
    min_size=0,
    max_size=4,
)


# ---------------------------------------------------------------------------
# Properties for check_source
# ---------------------------------------------------------------------------


@given(_arbitrary_text)
@settings(max_examples=100, deadline=None)
def test_check_source_returns_list_of_finding(text: str) -> None:
    """check_source returns a list of Finding or raises ValueError."""
    try:
        result = check_source(text)
    except ValueError:
        return
    assert isinstance(result, list)
    for f in result:
        assert isinstance(f, Finding)


@given(_arbitrary_text)
@settings(max_examples=100, deadline=None)
def test_check_source_rule_membership(text: str) -> None:
    """Every Finding's rule is in RULES."""
    try:
        result = check_source(text)
    except ValueError:
        return
    for f in result:
        assert f.rule in RULES


@given(_arbitrary_text)
@settings(max_examples=100, deadline=None)
def test_check_source_line_numbers_valid(text: str) -> None:
    """1-based line numbers are within source line count."""
    try:
        result = check_source(text)
    except ValueError:
        return
    lines = text.splitlines()
    for f in result:
        assert 1 <= f.line <= len(lines)


@given(_arbitrary_text)
@settings(max_examples=100, deadline=None)
def test_check_source_sorted_by_line_then_rule(text: str) -> None:
    """Findings are sorted by line, then by RULES index."""
    try:
        result = check_source(text)
    except ValueError:
        return
    order = {rule: i for i, rule in enumerate(RULES)}
    for i in range(len(result) - 1):
        a, b = result[i], result[i + 1]
        assert (a.line, order[a.rule]) <= (b.line, order[b.rule])


@given(_arbitrary_text)
@settings(max_examples=100, deadline=None)
def test_check_source_deterministic(text: str) -> None:
    """check_source is deterministic: same input gives same output."""
    try:
        r1 = check_source(text)
    except ValueError:
        r1 = None
    try:
        r2 = check_source(text)
    except ValueError:
        r2 = None
    assert r1 == r2


# ---------------------------------------------------------------------------
# Properties for valid templates (must not raise)
# ---------------------------------------------------------------------------


@given(_valid_template)
@settings(max_examples=100, deadline=None)
def test_valid_template_no_raise(template: str) -> None:
    """Valid small Python templates do not raise."""
    result = check_source(template)
    assert isinstance(result, list)
    for f in result:
        assert isinstance(f, Finding)


# ---------------------------------------------------------------------------
# Properties for check_files
# ---------------------------------------------------------------------------


@given(_small_file_dict)
@settings(max_examples=100, deadline=None)
def test_check_files_returns_list_of_str(files: Mapping[str, str]) -> None:
    """check_files returns a list of str."""
    result = check_files(files)
    assert isinstance(result, list)
    for line in result:
        assert isinstance(line, str)


@given(_small_file_dict)
@settings(max_examples=100, deadline=None)
def test_check_files_parse_error_format(files: Mapping[str, str]) -> None:
    """Unparseable .py files produce the documented parse error line."""
    result = check_files(files)
    for path, text in files.items():
        if not path.endswith(".py"):
            continue
        try:
            check_source(text)
        except ValueError:
            expected = f"{path}:0: parse: does not parse"
            assert expected in result


@given(_small_file_dict)
@settings(max_examples=100, deadline=None)
def test_check_files_non_py_skipped(files: Mapping[str, str]) -> None:
    """Non-.py paths are skipped in check_files output."""
    result = check_files(files)
    for line in result:
        for path in files:
            if not path.endswith(".py"):
                assert not line.startswith(path + ":")


@given(_small_file_dict)
@settings(max_examples=100, deadline=None)
def test_check_files_paths_sorted(files: Mapping[str, str]) -> None:
    """Paths in check_files output are in sorted order."""
    result = check_files(files)
    py_paths = [p for p in files if p.endswith(".py")]
    if not py_paths:
        return
    # Extract path from each line
    extracted = [line.split(":")[0] for line in result]
    assert extracted == sorted(extracted)


@given(_small_file_dict)
@settings(max_examples=100, deadline=None)
def test_check_files_deterministic(files: Mapping[str, str]) -> None:
    """check_files is deterministic."""
    r1 = check_files(files)
    r2 = check_files(files)
    assert r1 == r2


# ---------------------------------------------------------------------------
# Explicit deterministic examples
# ---------------------------------------------------------------------------


def test_deterministic_invalid_source() -> None:
    """check_source('def (') raises ValueError."""
    with pytest.raises(ValueError):
        check_source("def (")


def test_deterministic_valid_source_findings() -> None:
    """A source with known findings produces expected results."""
    source = textwrap.dedent("""\
        def foo():
            # this function does something
            pass
    """)
    findings = check_source(source)
    assert len(findings) >= 1
    assert any(f.rule == "narration" for f in findings)


def test_deterministic_check_files_mixed() -> None:
    """check_files with parse error and valid file."""
    b_source = "try:\n    pass\nexcept Exception:\n    pass\n"
    result = check_files({"b.py": b_source, "a.py": "def (", "c.txt": "x"})
    assert result == [
        "a.py:0: parse: does not parse",
        "b.py:3: broad-except: except Exception:",
    ]


def test_deterministic_check_files_empty() -> None:
    """check_files with empty mapping returns []."""
    assert check_files({}) == []


def test_deterministic_check_files_sorted_paths() -> None:
    """check_files sorts paths in output."""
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


def test_deterministic_check_files_clean() -> None:
    """A clean file gives no lines."""
    source = "def foo():\n    pass\n"
    result = check_files({"clean.py": source})
    assert result == []


def test_deterministic_todo_and_broad_same_line() -> None:
    """todo-without-id comes before broad-except on the same line."""
    source = "try:\n    pass\nexcept Exception:  # TODO fix\n    pass\n"
    findings = check_source(source)
    assert len(findings) == 2
    assert findings[0].rule == "todo-without-id"
    assert findings[1].rule == "broad-except"
