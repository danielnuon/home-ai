"""Tests for the checklist function in aiplatform.vault.notes."""

from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.vault.notes import Task, checklist


def test_basic_tasks():
    """Test basic - [ ] and - [x] tasks with first_line 5."""
    body = "- [ ] Buy filter\n- [x] Call\n"
    result = checklist(body, first_line=5)
    assert result == (Task("Buy filter", False, 5), Task("Call", True, 6))


def test_star_and_plus_bullets():
    """Test * and + bullets and [X] work."""
    body = "* [ ] item1\n+ [X] item2\n"
    result = checklist(body, first_line=1)
    assert result == (Task("item1", False, 1), Task("item2", True, 2))


def test_indented_tasks():
    """Test indented tasks count."""
    body = "    - [ ] sub\n"
    result = checklist(body, first_line=1)
    assert result == (Task("sub", False, 1),)


def test_not_tasks_parametrized():
    """Test that invalid task patterns produce empty results."""
    invalid = ["- [] a", "-[ ] a", "- [ ]", "- [ ]   ", "- [y] a", "1. [ ] a"]
    for pattern in invalid:
        result = checklist(pattern, first_line=1)
        assert result == ()


def test_tasks_in_fenced_block_skipped():
    """Test tasks inside ``` fenced blocks are skipped."""
    body = "- [ ] before\n```\n- [ ] inside\n```\n- [ ] after\n"
    result = checklist(body, first_line=1)
    assert result == (Task("before", False, 1), Task("after", False, 5))


def test_tasks_in_tilde_block_skipped():
    """Test tasks inside ~~~ fenced blocks are skipped."""
    body = "- [ ] before\n~~~\n- [ ] inside\n~~~\n- [ ] after\n"
    result = checklist(body, first_line=1)
    assert result == (Task("before", False, 1), Task("after", False, 5))


def test_text_strips_inner_spaces():
    """Test text keeps inner spaces and is stripped at the ends."""
    body = "- [ ]  a  b \n"
    result = checklist(body, first_line=1)
    assert result == (Task("a  b", False, 1),)


def test_line_numbers_count_blank_lines():
    """Test line numbers count blank lines."""
    body = "- [ ] first\n\n- [ ] second\n"
    result = checklist(body, first_line=1)
    assert result == (Task("first", False, 1), Task("second", False, 3))


def test_empty_body():
    """Test empty body gives empty tuple."""
    result = checklist("", first_line=1)
    assert result == ()


@given(st.text(max_size=300))
@settings(max_examples=100)
def test_hypothesis_never_raises_and_validates(body):
    """Hypothesis: never raises; tasks have non-empty text, no newlines, increasing lines."""
    result = checklist(body, first_line=1)
    prev_line = 0
    for task in result:
        assert task.text, "task text must be non-empty"
        assert "\n" not in task.text, "task text must not contain newline"
        assert task.line > prev_line, "lines must be increasing"
        prev_line = task.line


def test_tab_indented_task_counts() -> None:
    """Optional indentation includes tabs (review fix)."""
    assert checklist("\t- [x] sub\n", 3) == (Task("sub", True, 3),)
