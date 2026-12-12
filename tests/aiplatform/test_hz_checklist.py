"""Property and fuzz tests for checklist_problems in conformance.py."""

from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.development.conformance import checklist_problems


def _make_d1_markdown(checked: list[int]) -> str:
    """Build a markdown string with a D1 checklist section containing the given checked lines."""
    lines = ["## D1 checklist"]
    for i in range(1, 8):
        if i in checked:
            lines.append(f"- [x] {i}. some text here")
        else:
            lines.append(f"- [ ] {i}. some text here")
    return "\n".join(lines)


def _make_d2_markdown(checked: list[int]) -> str:
    """Build a markdown string with a D2 checklist section containing the given checked lines."""
    lines = ["## D2 checklist"]
    for i in range(1, 12):
        if i in checked:
            lines.append(f"- [x] {i}. some text here")
        else:
            lines.append(f"- [ ] {i}. some text here")
    return "\n".join(lines)


def _make_d2_markdown_upper(checked: list[int]) -> str:
    """Build a markdown string with a D2 checklist section using [X] for checked lines."""
    lines = ["## D2 checklist"]
    for i in range(1, 12):
        if i in checked:
            lines.append(f"- [X] {i}. some text here")
        else:
            lines.append(f"- [ ] {i}. some text here")
    return "\n".join(lines)


def test_g2_all_checked_returns_empty() -> None:
    """G2 with every D1 box checked returns an empty list."""
    result = checklist_problems(
        _make_d1_markdown([1, 2, 3, 4, 5, 6, 7]), gate="G2", risk_class="R0"
    )
    assert result == []


def test_g2_one_unchecked_reports_it() -> None:
    """G2 with one unchecked D1 line reports that line number."""
    result = checklist_problems(_make_d1_markdown([1, 2, 3, 4, 5, 6]), gate="G2", risk_class="R0")
    assert result == ["unchecked: 7"]


def test_g2_missing_section_reports_no_checklist() -> None:
    """G2 with no D1 checklist section returns 'no D1 checklist'."""
    result = checklist_problems(
        "## Some other section\n\nno checklist here", gate="G2", risk_class="R0"
    )
    assert result == ["no D1 checklist"]


def test_g3_all_checked_r2_returns_empty() -> None:
    """G3 with risk_class R2 and every D2 box checked returns an empty list."""
    result = checklist_problems(
        _make_d2_markdown([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]), gate="G3", risk_class="R2"
    )
    assert result == []


def test_g3_all_checked_r0_r1_line9_not_required() -> None:
    """G3 with risk_class R0 and all boxes checked still returns empty (line 9 not required)."""
    result = checklist_problems(
        _make_d2_markdown([1, 2, 3, 4, 5, 6, 7, 8, 10, 11]), gate="G3", risk_class="R0"
    )
    assert result == []


def test_g3_r0_line9_not_required_when_unchecked() -> None:
    """G3 with risk_class R0 does not require line 9 even if unchecked."""
    result = checklist_problems(
        _make_d2_markdown([1, 2, 3, 4, 5, 6, 7, 8, 10, 11]), gate="G3", risk_class="R0"
    )
    assert result == []


def test_g3_uppercase_x_counts_as_checked() -> None:
    """G3 with [X] (uppercase) counts as checked per the docstring."""
    result = checklist_problems(
        _make_d2_markdown_upper([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]), gate="G3", risk_class="R2"
    )
    assert result == []


def test_g3_boxes_outside_section_do_not_count() -> None:
    """Boxes in a different section are not counted for the D2 checklist."""
    markdown = (
        "## D2 checklist\n"
        "- [ ] 1. not checked\n"
        "- [ ] 2. not checked\n"
        "- [ ] 3. not checked\n"
        "- [ ] 4. not checked\n"
        "- [ ] 5. not checked\n"
        "- [ ] 6. not checked\n"
        "- [ ] 7. not checked\n"
        "- [ ] 8. not checked\n"
        "- [ ] 9. not checked\n"
        "- [ ] 10. not checked\n"
        "- [ ] 11. not checked\n"
        "## Other section\n"
        "- [x] 1. checked here but wrong section\n"
        "- [x] 2. checked here but wrong section\n"
    )
    result = checklist_problems(markdown, gate="G3", risk_class="R2")
    assert len(result) == 11
    assert "unchecked: 1" in result


def test_unknown_gate_raises_value_error() -> None:
    """An unknown gate value raises ValueError."""
    try:
        checklist_problems("## D1 checklist", gate="G9", risk_class="R0")
        raise AssertionError("Should have raised ValueError")
    except ValueError as e:
        assert "G9" in str(e)


def test_g2_case_insensitive_section_heading() -> None:
    """G2 finds the D1 checklist section regardless of case."""
    markdown = (
        "## d1 checklist\n"
        "- [x] 1. text\n"
        "- [x] 2. text\n"
        "- [x] 3. text\n"
        "- [x] 4. text\n"
        "- [x] 5. text\n"
        "- [x] 6. text\n"
        "- [x] 7. text"
    )
    result = checklist_problems(markdown, gate="G2", risk_class="R0")
    assert result == []


@given(checked_lines=st.sets(st.integers(min_value=1, max_value=7), min_size=0, max_size=7))
@settings(max_examples=200, deadline=None)
def test_g2_property(checked_lines: set[int]) -> None:
    """G2: unchecked lines are exactly those not in checked_lines."""
    markdown = _make_d1_markdown(sorted(checked_lines))
    result = checklist_problems(markdown, gate="G2", risk_class="R0")
    expected = sorted(set(range(1, 8)) - checked_lines)
    assert result == [f"unchecked: {n}" for n in expected]


@given(checked_lines=st.sets(st.integers(min_value=1, max_value=11), min_size=0, max_size=11))
@settings(max_examples=200, deadline=None)
def test_g3_r2_property(checked_lines: set[int]) -> None:
    """G3 with R2: unchecked lines are exactly those not in checked_lines."""
    markdown = _make_d2_markdown(sorted(checked_lines))
    result = checklist_problems(markdown, gate="G3", risk_class="R2")
    expected = sorted(set(range(1, 12)) - checked_lines)
    assert result == [f"unchecked: {n}" for n in expected]


@given(
    checked_lines=st.sets(
        st.integers(min_value=1, max_value=11).filter(lambda x: x != 9), min_size=0, max_size=10
    )
)
@settings(max_examples=200, deadline=None)
def test_g3_r0_r1_property(checked_lines: set[int]) -> None:
    """G3 with R0/R1: line 9 is never required, others behave normally."""
    markdown = _make_d2_markdown(sorted(checked_lines))
    result = checklist_problems(markdown, gate="G3", risk_class="R0")
    required = set(range(1, 12)) - {9}
    expected = sorted(required - checked_lines)
    assert result == [f"unchecked: {n}" for n in expected]


@given(
    markdown=st.text(min_size=0, max_size=500).map(lambda s: f"## D1 checklist\n{s}"),
    gate=st.just("G2"),
    risk_class=st.just("R0"),
)
@settings(max_examples=200, deadline=None)
def test_g2_fuzz_no_crash(markdown: str, gate: str, risk_class: str) -> None:
    """G2: any markdown with a D1 checklist section never raises."""
    result = checklist_problems(markdown, gate=gate, risk_class=risk_class)
    assert isinstance(result, list)
    for item in result:
        assert isinstance(item, str)


@given(
    markdown=st.text(min_size=0, max_size=500).map(lambda s: f"## D2 checklist\n{s}"),
    gate=st.just("G3"),
    risk_class=st.just("R2"),
)
@settings(max_examples=200, deadline=None)
def test_g3_fuzz_no_crash(markdown: str, gate: str, risk_class: str) -> None:
    """G3: any markdown with a D2 checklist section never raises."""
    result = checklist_problems(markdown, gate=gate, risk_class=risk_class)
    assert isinstance(result, list)
    for item in result:
        assert isinstance(item, str)
