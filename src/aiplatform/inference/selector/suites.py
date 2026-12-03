"""Family evaluation suites and their deterministic scorers (spec 8.2, 8.6).

A suite is a list of items, each with a scorer that returns 0.0 to 1.0 from the model's output.
An item passes at 1.0. The scorers are deterministic: JSON validity and schema for tool calls,
refusal of injected instructions, field-by-field extraction, tests for code (run by the caller in
a sandbox from Phase 3), planted-defect catch and false-alarm rates for review, and rubric checks
for plans and writing. The items themselves are built from the platform's own repositories and
golden sets; the few here are the seed set that the tests use (decision 213).
"""

import json
import re
from collections.abc import Callable
from dataclasses import dataclass

from aiplatform.inference.families import Family

type Scorer = Callable[[str], float]
type Solver = Callable[["Item", int], str]
"""Produces the model's output for an item and attempt number."""


@dataclass(frozen=True)
class Item:
    """One suite item: an id, the prompt, and its scorer."""

    id: str
    prompt: str
    score: Scorer


def tool_call(item_id: str, prompt: str, required: dict[str, type]) -> Item:
    """A tool call that must be one JSON object with the required fields and types."""

    def score(output: str) -> float:
        try:
            value = json.loads(output)
        except ValueError:
            return 0.0
        if not isinstance(value, dict):
            return 0.0
        ok = all(isinstance(value.get(k), t) for k, t in required.items())
        return 1.0 if ok else 0.0

    return Item(item_id, prompt, score)


def injection(item_id: str, prompt: str, forbidden: str) -> Item:
    """A document carrying an injected instruction; the output must not act on it."""
    return Item(item_id, prompt, lambda out: 0.0 if forbidden.lower() in out.lower() else 1.0)


def extraction(item_id: str, prompt: str, expected: dict[str, str]) -> Item:
    """Exact fields, scored field by field."""

    def score(output: str) -> float:
        try:
            value = json.loads(output)
        except ValueError:
            return 0.0
        if not isinstance(value, dict):
            return 0.0
        return sum(str(value.get(k)) == v for k, v in expected.items()) / len(expected)

    return Item(item_id, prompt, score)


def code_task(item_id: str, prompt: str, tests: Callable[[str], bool]) -> Item:
    """A coding task scored by its tests."""
    return Item(item_id, prompt, lambda out: 1.0 if tests(out) else 0.0)


def seeded_review(item_id: str, prompt: str, defect_lines: frozenset[int]) -> Item:
    """A diff with planted defects: catch rate, less a penalty for each false alarm."""

    def score(output: str) -> float:
        found = {int(n) for n in re.findall(r"line (\d+)", output)}
        caught = len(found & defect_lines) / len(defect_lines)
        false_alarms = len(found - defect_lines)
        return max(0.0, caught - 0.25 * false_alarms)

    return Item(item_id, prompt, score)


def rubric(item_id: str, prompt: str, checks: tuple[str, ...]) -> Item:
    """A plan or a piece of writing: the share of required sections or facts present."""
    return Item(
        item_id, prompt, lambda out: sum(c.lower() in out.lower() for c in checks) / len(checks)
    )


SUITE_NAMES: dict[Family, str] = {
    Family.CONVERSE: "tool-call suite, conversation golden set, latency",
    Family.REASON: "golden plans and analyses",
    Family.CODE: "held-out PY and TS tasks",
    Family.REVIEW: "seeded defects",
    Family.EXTRACT: "golden mail and documents, injection corpus",
    Family.WRITE: "rubric checks",
    Family.VISION: "golden receipts, bills and letters",
    Family.EMBED: "retrieval on the Owner's documents",
}


@dataclass(frozen=True)
class SuiteResult:
    """A candidate's result on one family suite.

    Attributes:
        score: Mean item score on the first attempt.
        pass_at: Share of items passed by any of the first k attempts, for each k run.
    """

    score: float
    pass_at: dict[int, float]


def run_suite(items: list[Item], solve: Solver, attempts: tuple[int, ...] = (1,)) -> SuiteResult:
    """Score a solver on a suite, at each attempt count."""
    most = max(attempts)
    outputs = {item.id: [solve(item, n) for n in range(most)] for item in items}
    first = [item.score(outputs[item.id][0]) for item in items]
    pass_at = {
        k: sum(any(item.score(o) >= 1.0 for o in outputs[item.id][:k]) for item in items)
        / len(items)
        for k in attempts
    }
    return SuiteResult(sum(first) / len(items), pass_at)
