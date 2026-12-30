"""Bounded public context for the architecture planner's plan_spec.

Provides :func:`plan_spec` which builds a planner specification from approved
requirements plus optional context sections, respecting a budget limit via the
``fits`` callback.
"""

from collections.abc import Callable

import work_plan


def plan_spec(  # noqa: PLR0913
    item: str,
    approved: str,
    overview: str,
    template: str,
    lessons: str,
    *,
    fits: Callable[[str], bool],
) -> str:
    """Build a bounded plan spec with optional context sections.

    Always starts with the approved requirements.  Then, in order, tries adding
    the repository map, task template, and review lessons sections.  Each
    optional section is kept only if the resulting spec fits the budget.

    Args:
        item: The work item id.
        approved: The approved public requirements.
        overview: Repository map text (optional).
        template: Task template text (optional).
        lessons: Review lessons text (optional).
        fits: Callback that returns True when a spec fits the budget.

    Returns:
        The last fitting planner spec.

    Raises:
        ValueError: When the approved requirements alone exceed the planner budget.
    """
    inputs: list[tuple[str, str]] = [("The approved requirements", approved)]
    spec = work_plan.planner_spec(item, "plan", inputs)

    if not fits(spec):
        raise ValueError("approved requirements exceed the planner budget")

    for heading, text in [
        ("Repository map", overview),
        ("Task template", template),
        ("Review lessons", lessons),
    ]:
        if not text.strip():
            continue
        candidate_inputs = [*inputs, (heading, text)]
        candidate = work_plan.planner_spec(item, "plan", candidate_inputs)
        if fits(candidate):
            inputs = candidate_inputs

    return work_plan.planner_spec(item, "plan", inputs)
