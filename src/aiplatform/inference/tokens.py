"""Prompt prefix order and task token budgets (spec 8.8.3, 8.8.6).

The router refuses a prompt template that puts anything volatile (a time, a counter, a random id)
ahead of a stable section, because it would invalidate every prompt cache after it. The pipeline
engine (Phase 5 and 11) pauses a task that passes its budget and reports to the lead; the budget
it learns from history is computed here.
"""

import math
from dataclasses import dataclass

ORDER = (
    "role_prompt",
    "tools",
    "work_item_prefix",
    "slice",
    "summary",
    "recent_turns",
    "tool_results",
)
"""Most stable to least stable (8.8.3)."""

STABLE = frozenset(ORDER[:4])
LEARN_AFTER = 20
BUDGET_FLOOR = 20_000


@dataclass(frozen=True)
class Section:
    """One part of a prompt template: its kind, and whether it holds a volatile field."""

    kind: str
    volatile: bool = False


def check_prompt_order(sections: list[Section]) -> list[str]:
    """Problems with a template's order; an empty list means it is accepted."""
    problems = [f"unknown section {s.kind!r}" for s in sections if s.kind not in ORDER]
    if problems:
        return problems
    ranks = [ORDER.index(s.kind) for s in sections]
    if ranks != sorted(ranks):
        problems.append("sections are not in most-stable-first order")
    last_stable = max((i for i, s in enumerate(sections) if s.kind in STABLE), default=-1)
    problems += [
        f"volatile field in {s.kind} comes before a stable section"
        for i, s in enumerate(sections)
        if s.volatile and (s.kind in STABLE or i < last_stable)
    ]
    return problems


def learned_budget(history: list[int], file_value: int) -> int:
    """A role's task budget: 1.5x its 90th percentile after 20 tasks, floor 20,000, capped."""
    if len(history) < LEARN_AFTER:
        return file_value
    ordered = sorted(history)
    p90 = ordered[min(len(ordered) - 1, math.ceil(0.9 * len(ordered)) - 1)]
    return min(file_value, max(BUDGET_FLOOR, math.ceil(1.5 * p90)))
