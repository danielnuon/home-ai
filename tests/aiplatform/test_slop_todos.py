"""Tests for todos_without_id in slop_check."""

from aiplatform.development.slop_check import todos_without_id


def test_todo_fix_is_found():
    """# TODO fix triggers a finding."""
    source = "# TODO fix\nx = 1\n"
    findings = todos_without_id(source)
    assert len(findings) == 1
    assert findings[0].rule == "todo-without-id"
    assert findings[0].line == 1


def test_fixme_later_is_found():
    """# FIXME: later triggers a finding."""
    source = "# FIXME: later\nx = 1\n"
    findings = todos_without_id(source)
    assert len(findings) == 1
    assert findings[0].rule == "todo-without-id"


def test_todo_with_id_not_found():
    """# TODO(WI-12) fix does not trigger a finding."""
    source = "# TODO(WI-12) fix\nx = 1\n"
    findings = todos_without_id(source)
    assert len(findings) == 0


def test_fixme_with_hash_id_not_found():
    """# FIXME(#40) does not trigger a finding."""
    source = "# FIXME(#40)\nx = 1\n"
    findings = todos_without_id(source)
    assert len(findings) == 0


def test_todo_lowercase_id_is_found():
    """# TODO(wi-12) triggers a finding because id is lowercase."""
    source = "# TODO(wi-12)\nx = 1\n"
    findings = todos_without_id(source)
    assert len(findings) == 1


def test_todo_with_id_and_xxx_found_once():
    """# TODO(WI-12) and XXX triggers one finding for XXX without id."""
    source = "# TODO(WI-12) and XXX\nx = 1\n"
    findings = todos_without_id(source)
    assert len(findings) == 1


def test_todo_in_string_not_checked():
    """TODO inside a string literal is not a comment and is not checked."""
    source = 'x = "# TODO fix"\n'
    findings = todos_without_id(source)
    assert len(findings) == 0


def test_todos_not_a_marker():
    """# TODOS is not a marker and does not trigger a finding."""
    source = "# TODOS\nx = 1\n"
    findings = todos_without_id(source)
    assert len(findings) == 0


def test_unparseable_source_raises_value_error():
    """Unparseable source raises ValueError."""
    source = "def foo(\n"
    try:
        todos_without_id(source)
        raise AssertionError("Expected ValueError")
    except ValueError as exc:
        assert "does not parse" in str(exc)


def test_space_before_the_id_is_not_an_id() -> None:
    """``TODO (WI-1)`` is not ``TODO(WI-1)``: TODO_WITH_ID allows no space (review fix)."""
    from aiplatform.development.slop_check import todos_without_id

    assert [f.line for f in todos_without_id("x = 1  # TODO (WI-1) later\n")] == [1]
    assert todos_without_id("x = 1  # TODO(WI-1) later\n") == []
