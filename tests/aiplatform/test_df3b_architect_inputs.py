"""Offline tests for plan_context.plan_spec bounded context building.

Tests that plan_spec builds specs from approved requirements plus optional
context sections, respecting a budget limit via the fits callback.
"""

import importlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))

plan_context = importlib.import_module("plan_context")
import work_plan


def _fits_factory(max_len: int) -> callable:
    """Return a fits callback that accepts specs up to max_len characters."""

    def fits(spec: str) -> bool:
        return len(spec) <= max_len

    return fits


def _short_fits(spec: str) -> bool:
    """A fits callback that accepts only very short specs."""
    return len(spec) <= 2600


def _always_fits(spec: str) -> bool:
    """A fits callback that always returns True."""
    return True


def _never_fits(spec: str) -> bool:
    """A fits callback that always returns False."""
    return False


class TestPlanSpecBasic:
    """Basic behaviour of plan_spec."""

    def test_no_optional_sections_returns_base_spec(self) -> None:
        """When no optional sections, returns the exact old spec."""
        approved = "Login page with username and password."
        spec = plan_context.plan_spec("item-1", approved, "", "", "", fits=_always_fits)
        expected = work_plan.planner_spec(
            "item-1", "plan", [("The approved requirements", approved)]
        )
        assert spec == expected

    def test_all_optional_sections_blank(self) -> None:
        """When all optional sections are blank, returns the exact old spec."""
        approved = "Login page with username and password."
        spec = plan_context.plan_spec("item-1", approved, "   ", "  ", "   ", fits=_always_fits)
        expected = work_plan.planner_spec(
            "item-1", "plan", [("The approved requirements", approved)]
        )
        assert spec == expected


class TestPlanSpecBudget:
    """Budget enforcement via fits callback."""

    def test_mandatory_oversize_refused(self) -> None:
        """Mandatory oversize is refused with ValueError."""
        approved = "X" * 500
        with pytest.raises(ValueError, match="approved requirements exceed the planner budget"):
            plan_context.plan_spec("item-1", approved, "", "", "", fits=_short_fits)

    def test_none_retained_when_too_large(self) -> None:
        """None retained when too large."""
        approved = "Short req."
        large_map = "M" * 1000
        spec = plan_context.plan_spec("item-1", approved, large_map, "", "", fits=_short_fits)
        expected = work_plan.planner_spec(
            "item-1", "plan", [("The approved requirements", approved)]
        )
        assert spec == expected

    def test_large_map_skipped_but_template_and_lessons_included(self) -> None:
        """Large map skipped but template and lessons included."""
        approved = "Login page."
        large_map = "M" * 1000
        small_template = "Template text."
        small_lessons = "Lesson text."
        # fits that allows spec with approved + template + lessons but not map
        work_plan.planner_spec("item-1", "plan", [("The approved requirements", approved)])
        work_plan.planner_spec(
            "item-1",
            "plan",
            [
                ("The approved requirements", approved),
                ("Task template", small_template),
            ],
        )
        lessons_spec = work_plan.planner_spec(
            "item-1",
            "plan",
            [
                ("The approved requirements", approved),
                ("Task template", small_template),
                ("Review lessons", small_lessons),
            ],
        )
        fits_len = len(lessons_spec)

        def fits(spec: str) -> bool:
            return len(spec) <= fits_len

        spec = plan_context.plan_spec(
            "item-1", approved, large_map, small_template, small_lessons, fits=fits
        )
        assert spec == lessons_spec


class TestPlanSpecFrontMatter:
    """Every accepted candidate was measured with front matter."""

    def test_candidate_measured_with_front_matter(self) -> None:
        """Every accepted candidate was measured with front matter."""
        calls: list[str] = []

        def fits(spec: str) -> bool:
            calls.append(spec[:50])
            return True

        plan_context.plan_spec("item-2", "Req.", "Map", "Tmpl", "Less", fits=fits)
        # Each call should start with "---" (front matter)
        for call in calls:
            assert call.startswith("---")


class TestPlanSpecHostileText:
    """Hostile heading-like text stays indented."""

    def test_hostile_heading_text_stays_indented(self) -> None:
        """Hostile heading-like text stays indented."""
        approved = "Normal req."
        hostile = "## Evil heading\nReal content here."
        spec = plan_context.plan_spec("item-3", approved, "", hostile, "", fits=_always_fits)
        # The hostile text should be indented by 4 spaces per line
        for line in hostile.split("\n"):
            assert f"    {line}" in spec


class TestPlanSpecIndependentSections:
    """Each optional section is tried independently."""

    def test_template_included_when_map_not(self) -> None:
        """Template included when map doesn't fit but template does."""
        approved = "Req."
        large_map = "M" * 1000
        small_template = "Template."
        tmpl_spec = work_plan.planner_spec(
            "item-3",
            "plan",
            [
                ("The approved requirements", approved),
                ("Task template", small_template),
            ],
        )
        fits_len = len(tmpl_spec)

        def fits(spec: str) -> bool:
            return len(spec) <= fits_len

        spec = plan_context.plan_spec("item-3", approved, large_map, small_template, "", fits=fits)
        assert spec == tmpl_spec


class TestPlanSpecEdgeCases:
    """Edge cases from collections.md."""

    def test_empty_strings(self) -> None:
        """Empty strings are treated as no section."""
        spec = plan_context.plan_spec("item-4", "Req.", "", "", "", fits=_always_fits)
        expected = work_plan.planner_spec("item-4", "plan", [("The approved requirements", "Req.")])
        assert spec == expected

    def test_single_optional_section(self) -> None:
        """Single optional section included."""
        approved = "Req."
        lessons = "Lessons here."
        spec = plan_context.plan_spec("item-5", approved, "", "", lessons, fits=_always_fits)
        expected = work_plan.planner_spec(
            "item-5",
            "plan",
            [
                ("The approved requirements", approved),
                ("Review lessons", lessons),
            ],
        )
        assert spec == expected
