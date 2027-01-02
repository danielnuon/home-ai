"""Tests that the generated test task has a dedicated author persona and no implementation leak."""

from typing import Any

from tests.aiplatform.test_work_plan import (  # type: ignore[attr-defined]
    CODE,
    DOCS,
    REQUIREMENTS,
    approved,
    plan,
    task_queue,
    wp,
)

ITEM = "idea-1"


def _specs() -> list[tuple[str, str]]:
    """The slice specs for the standard CODE+DOCS plan."""
    specs: list[tuple[str, str]] = wp.slice_specs(ITEM, approved(), plan(CODE, DOCS))
    return specs


def _fronts() -> list[dict[str, Any]]:
    """Parsed front matters for all specs."""
    return [task_queue.parse_front(text) for _, text in _specs()]


def _by_id() -> dict[str, str]:
    """Map task id to spec text."""
    return {tid: text for tid, text in _specs()}


def test_test_task_has_test_author_persona() -> None:
    """The tests task carries persona test-author in its front matter."""
    fronts = _fronts()
    test_front = fronts[1]
    assert test_front["persona"] == "test-author"
    assert test_front["red"] == "true"


def test_test_task_body_contains_author_in_text() -> None:
    """The body after the front matter includes the literal test-author."""
    text = _by_id()[f"{ITEM}-1t"]
    assert "test-author" in text


def test_test_task_body_contains_do_not_read_source_files() -> None:
    """The body includes the instruction not to read source files."""
    text = _by_id()[f"{ITEM}-1t"]
    body = text.split("---\n", 2)[2]
    assert "Do not read source files" in body
    assert REQUIREMENTS["title"] in body


def test_test_task_contains_interface_stub() -> None:
    """The test task body includes the actual interface stub."""
    text = _by_id()[f"{ITEM}-1t"]
    assert CODE["interface"] in text


def test_test_task_contains_requirements_title() -> None:
    """The test task body includes the requirements title."""
    text = _by_id()[f"{ITEM}-1t"]
    body = text.split("---\n", 2)[2]
    assert REQUIREMENTS["title"] in body


def test_test_task_contains_all_three_cases() -> None:
    """The test task body lists all three test cases."""
    text = _by_id()[f"{ITEM}-1t"]
    for case in CODE["cases"]:
        assert case in text


def test_test_task_does_not_contain_implementation_steps() -> None:
    """The test task body must not contain the implementation steps."""
    text = _by_id()[f"{ITEM}-1t"]
    for step in CODE["steps"]:
        assert step not in text


def test_test_task_does_not_contain_read_path() -> None:
    """The test task body must not contain CODE's read paths."""
    text = _by_id()[f"{ITEM}-1t"]
    for read_path in CODE["read"]:
        assert read_path not in text


def test_test_task_has_no_read_only_these_section() -> None:
    """The test task body must not have a Read only these section."""
    text = _by_id()[f"{ITEM}-1t"]
    assert "Read only these" not in text


def test_implementation_task_has_own_steps_and_source_only() -> None:
    """The code task has its own steps and allowed_paths is only the source file."""
    code_text = _by_id()[f"{ITEM}-1c"]
    code_front = task_queue.parse_front(code_text)
    assert code_front["allowed_paths"] == [CODE["file"]]
    assert CODE["test_file"] not in code_front["allowed_paths"]
    for step in CODE["steps"]:
        assert step in code_text


def test_implementation_task_has_no_test_in_allowed_paths() -> None:
    """The implementation must never list the test file in allowed_paths."""
    code_text = _by_id()[f"{ITEM}-1c"]
    code_front = task_queue.parse_front(code_text)
    assert CODE["test_file"] not in code_front["allowed_paths"]


def test_only_test_task_has_test_author_persona() -> None:
    """Only the generated tests task has persona test-author."""
    fronts = _fronts()
    for i, front in enumerate(fronts):
        if i == 1:
            assert front["persona"] == "test-author"
        else:
            assert front.get("persona") != "test-author"


def test_plain_tests_only_is_r0_no_role_no_red() -> None:
    """A plain tests-only slice uses R0 with no role and no red marker."""
    tests_slice = CODE | {
        "kind": "tests",
        "file": CODE["test_file"],
        "test_file": "",
        "interface": "",
    }
    specs: list[tuple[str, str]] = wp.slice_specs("a", approved(), plan(DOCS, tests_slice))
    fronts = [task_queue.parse_front(text) for _, text in specs]
    test_front = fronts[1]
    assert test_front["risk"] == "R0"
    assert test_front.get("persona") is None
    assert test_front.get("red") is None
