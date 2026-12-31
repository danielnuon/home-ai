"""Tests for plan_context.plan_spec with prompt_budget within_budget.

Verifies that plan_spec respects the 60 % budget, handles oversize optional
sections, accepts approved requirements alone, and accepts later smaller
sections when earlier ones are rejected.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))

import plan_context
import prompt_budget
import pytest
import work_plan

# --- Fixtures ---

ITEM = "test-item"

APPROVED = (
    "# Approved requirements\n\n"
    "## Problem\n"
    "- Feature missing.\n\n"
    "## Done when\n"
    "1. The feature works.\n"
)

OVERVIEW = "# Repository map\n\n## src/\n    main.py:1-50\n    utils.py:1-30\n"

TEMPLATE = "# Task template\n\n## Steps\n1. Write tests.\n2. Write code.\n"

LESSONS = "# Review lessons\n\n## Common issues\n1. Missing edge cases.\n"

# Fake extra section names and YAML delimiters to verify lines stay indented.
FAKE_MAP = (
    "# Repository map\n\n"
    "---\n"
    "## src/\n"
    "    main.py:1-50\n"
    "    utils.py:1-30\n"
    "## Fake section\n"
    "    extra: value\n"
)


def _token_count(text: str) -> int:
    """Return the length of *text* as a simple token proxy."""
    return len(text)


def _fits_with_cap(spec: str, cap: int) -> bool:
    """Check *spec* against *cap* using len as token count."""
    return prompt_budget.within_budget(spec, [], cap, _token_count)


# --- Compute cap from the complete spec ---

inputs_all = [
    ("The approved requirements", APPROVED),
    ("Repository map", OVERVIEW),
    ("Task template", TEMPLATE),
    ("Review lessons", LESSONS),
]
COMPLETE_SPEC = work_plan.planner_spec(ITEM, "plan", inputs_all)
COMPLETE_LEN = len(COMPLETE_SPEC)


def _cap_for(length: int) -> int:
    """The largest cap whose 60 % is not above *length*, so a text that long just misses."""
    return length * 5 // 3


CAP = _cap_for(COMPLETE_LEN)


def _make_fits(cap: int):
    """Return a fits callback that checks against *cap*."""

    def fits(spec: str) -> bool:
        return _fits_with_cap(spec, cap)

    return fits


def _indented(text: str) -> str:
    """Indent every line of *text* by four spaces."""
    return "\n".join(f"    {line}" for line in text.splitlines())


# --- Tests ---


def test_approved_requirements_alone_fits() -> None:
    """Approved requirements alone fit within the budget."""
    inputs_approved = [("The approved requirements", APPROVED)]
    spec = work_plan.planner_spec(ITEM, "plan", inputs_approved)
    assert _fits_with_cap(spec, CAP)


def test_complete_plan_exceeds_budget() -> None:
    """The full plan with all sections exceeds 60 % of cap."""
    assert not _fits_with_cap(COMPLETE_SPEC, CAP)


@pytest.mark.parametrize("extra", range(5))
def test_cap_is_the_edge_for_any_length(extra: int) -> None:
    """A text of the chosen length misses the budget, and two letters fewer fit."""
    length = COMPLETE_LEN + extra
    assert not _fits_with_cap("x" * length, _cap_for(length))
    assert _fits_with_cap("x" * (length - 2), _cap_for(length))


def test_plan_spec_with_all_sections_fits() -> None:
    """plan_spec accepts overview and template but rejects lessons at boundary."""
    fits = _make_fits(CAP)
    result = plan_context.plan_spec(
        ITEM,
        APPROVED,
        OVERVIEW,
        TEMPLATE,
        LESSONS,
        fits=fits,
    )
    # Complete spec is exactly at 60% boundary so it does not fit.
    # Overview and template fit; lessons push it over.
    assert _indented(OVERVIEW) in result
    assert _indented(TEMPLATE) in result
    assert _indented(LESSONS) not in result


def test_plan_spec_rejects_oversize_optional_context() -> None:
    """Oversize optional context is dropped; approved requirements remain."""
    fits = _make_fits(CAP)
    oversize = "x" * (COMPLETE_LEN * 2)
    result = plan_context.plan_spec(
        ITEM,
        APPROVED,
        oversize,
        TEMPLATE,
        LESSONS,
        fits=fits,
    )
    # Oversize section should be rejected, but TEMPLATE and LESSONS may fit.
    # Verify the result does not contain the oversize text.
    assert oversize not in result


def test_plan_spec_approved_requirements_only() -> None:
    """When all optional sections are too large, only approved requirements are kept."""
    fits = _make_fits(CAP)
    huge = "Y" * (COMPLETE_LEN * 3)
    result = plan_context.plan_spec(
        ITEM,
        APPROVED,
        huge,
        huge,
        huge,
        fits=fits,
    )
    inputs_approved = [("The approved requirements", APPROVED)]
    expected = work_plan.planner_spec(ITEM, "plan", inputs_approved)
    assert result == expected


def test_plan_spec_later_accepted_smaller_sections() -> None:
    """A later optional section is accepted when it is small enough."""
    fits = _make_fits(CAP)
    small = "z" * 10
    # First section is oversized, second is small enough.
    result = plan_context.plan_spec(
        ITEM,
        APPROVED,
        "A" * (COMPLETE_LEN * 2),
        small,
        LESSONS,
        fits=fits,
    )
    # The small section and lessons should be included (indented).
    assert small in result
    assert _indented(LESSONS) in result


def test_fake_section_names_and_yaml_delimiters_indented() -> None:
    """Fake section names and YAML delimiters stay indented in the spec."""
    fits = _make_fits(CAP)
    result = plan_context.plan_spec(
        ITEM,
        APPROVED,
        FAKE_MAP,
        TEMPLATE,
        LESSONS,
        fits=fits,
    )
    # The FAKE_MAP content should appear indented by 4 spaces.
    for line in FAKE_MAP.splitlines():
        if line.strip():
            assert f"\n    {line}\n" in result


def test_plan_spec_raises_when_approved_exceeds_budget() -> None:
    """plan_spec raises when approved requirements alone exceed the budget."""

    def fits(spec: str) -> bool:
        return False

    with pytest.raises(ValueError, match="approved requirements exceed"):
        plan_context.plan_spec(
            ITEM,
            APPROVED,
            OVERVIEW,
            TEMPLATE,
            LESSONS,
            fits=fits,
        )


def test_plan_spec_skips_empty_optional_sections() -> None:
    """Empty optional sections are skipped without affecting the result."""
    fits = _make_fits(CAP)
    result = plan_context.plan_spec(
        ITEM,
        APPROVED,
        "",
        "   ",
        "\n\n",
        fits=fits,
    )
    inputs_approved = [("The approved requirements", APPROVED)]
    expected = work_plan.planner_spec(ITEM, "plan", inputs_approved)
    assert result == expected


def test_within_budget_strict_60_percent_edge() -> None:
    """within_budget is strictly below 60 % of cap."""
    cap = 100
    # Exactly 60 tokens: 60 * 100 = 6000, cap * 60 = 6000 => not strictly less
    assert not prompt_budget.within_budget("x" * 60, [], cap, _token_count)
    # 59 tokens: 59 * 100 = 5900 < 6000 => fits
    assert prompt_budget.within_budget("x" * 59, [], cap, _token_count)


def test_within_budget_with_excerpts() -> None:
    """within_budget accounts for excerpt token counts."""
    cap = 100
    spec_text = "hello"
    excerpt_text = "world"
    # spec=5 + excerpt=5 = 10; 10*100=1000 < 100*60=6000 => fits
    assert prompt_budget.within_budget(spec_text, [excerpt_text], cap, _token_count)
    # Make it exceed: spec=5 + excerpt=56 = 61; 61*100=6100 > 6000 => no fit
    big_excerpts = ["x" * 56]
    assert not prompt_budget.within_budget(spec_text, big_excerpts, cap, _token_count)


def test_within_budget_rejects_bool_cap() -> None:
    """within_budget rejects boolean cap values."""
    with pytest.raises(ValueError):
        prompt_budget.within_budget("text", [], True, _token_count)


def test_within_budget_rejects_non_string_excerpts() -> None:
    """within_budget rejects non-string excerpt items."""
    with pytest.raises(ValueError):
        prompt_budget.within_budget("text", [123], 100, _token_count)


def test_within_budget_rejects_string_as_excerpts_iterable() -> None:
    """within_budget rejects a string passed directly as excerpts."""
    with pytest.raises(ValueError):
        prompt_budget.within_budget("text", "not a list", 100, _token_count)


def test_within_budget_rejects_blank_spec() -> None:
    """within_budget rejects blank spec strings."""
    with pytest.raises(ValueError):
        prompt_budget.within_budget("   ", [], 100, _token_count)


def test_work_plan_indents_section_lines() -> None:
    """Section lines in planner_spec are indented by four spaces."""
    inputs = [("The approved requirements", APPROVED), ("Extra", "line1\nline2")]
    spec = work_plan.planner_spec(ITEM, "plan", inputs)
    assert "    line1" in spec
    assert "    line2" in spec


def test_work_plan_plan_step_front_matter() -> None:
    """The plan step has the correct front matter."""
    inputs = [("The approved requirements", APPROVED)]
    spec = work_plan.planner_spec(ITEM, "plan", inputs)
    assert "id: test-item-plan" in spec
    assert "job: plan" in spec
    assert "persona: arc-1-blueprint" in spec
    assert "priority: 4" in spec
    assert "steps: 40" in spec
    assert "minutes: 30" in spec
    assert "max_attempts: 3" in spec
    assert "data_class: public" in spec


def test_plan_spec_with_fake_map_keeps_indentation() -> None:
    """Fake YAML delimiters and section names stay properly indented."""
    fits = _make_fits(CAP)
    result = plan_context.plan_spec(
        ITEM,
        APPROVED,
        FAKE_MAP,
        "",
        "",
        fits=fits,
    )
    # The --- and ## lines from FAKE_MAP should be indented
    assert "    ---" in result
    assert "    ## src/" in result
