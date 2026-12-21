"""Tests for the integrator's step identity validation (spec v2 9.3, decision 259).

Ensure that inconsistent task metadata raises ValueError before any GitHub call,
even on a direct API invocation.
"""

import copy
import dataclasses
from datetime import date

import pytest

from tests.aiplatform.test_factory_step import FakeGitHub, ig

VALID_TASK = ig.Task("r017", "Synthetic only", "local/r017", "a" * 40, "R0")

CASES = [
    ("wrong branch", dataclasses.replace(VALID_TASK, branch="local/other")),
    ("invalid id (space)", dataclasses.replace(VALID_TASK, id="r 017")),
    ("short SHA", dataclasses.replace(VALID_TASK, sha="a" * 39)),
    ("upper-case SHA", dataclasses.replace(VALID_TASK, sha="A" * 40)),
    ("risk R9", dataclasses.replace(VALID_TASK, risk="R9")),
    ("title with newline", dataclasses.replace(VALID_TASK, title="Synth\nonly")),
]


@pytest.mark.parametrize("label,task", CASES)
def test_step_rejects_bad_identity(label: str, task: ig.Task) -> None:
    """Each invalid task field must raise ValueError before any GitHub call."""
    fake = FakeGitHub()
    ledger = {"version": 1, "merges": [], "seeded": [], "prs": {}}
    original_ledger = copy.deepcopy(ledger)

    with pytest.raises(ValueError):
        ig.step(task, fake, ledger, ["config/**"], date(2026, 1, 1), False)

    assert fake.open_pr_calls == []
    assert fake.merge_calls == []
    assert ledger == original_ledger
