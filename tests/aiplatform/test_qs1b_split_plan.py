"""What a split does to a plan, and what the planner is asked (spec v2 §9.3.7)."""

import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import spec_check
import split_work as sw
import work_plan as wp

from tests.aiplatform.test_qs1_split_rules import blocked
from tests.aiplatform.test_work_plan import CODE, DOCS, approved

HALF = "tests/aiplatform/test_count_half.py"


def halves(one: dict[str, Any] = CODE) -> list[dict[str, Any]]:
    """Two slices that may take the place of ``CODE``."""
    return [one, {**one, "test_file": HALF}]


def test_the_third_failure_parks() -> None:
    """Two splits of one planned slice are the most; another slice has its own two."""
    plan = sw.joined("idea-1", [CODE, {**CODE, "test_file": "tests/aiplatform/test_z.py"}],
                     "idea-1-1", halves())  # fmt: skip
    found = sw.stuck("idea-1", plan, {"idea-1-1x2c": blocked()})
    assert found == ("idea-1-1x2", "check_failed")
    again = [{**CODE, "test_file": f"tests/aiplatform/test_{n}.py"} for n in "ab"]
    plan = sw.joined("idea-1", plan, "idea-1-1x2", again)
    assert sw.stems("idea-1", plan) == ["idea-1-1x1", "idea-1-1x2x1", "idea-1-1x2x2", "idea-1-2"]
    for stem in sw.stems("idea-1", plan)[:3]:
        assert sw.stuck("idea-1", plan, {f"{stem}c": blocked()}) is None
    assert sw.stuck("idea-1", plan, {"idea-1-2c": blocked()}) == ("idea-1-2", "check_failed")


def test_joined_keeps_every_other_id() -> None:
    """The later slice keeps its number, and the plan that came in is not changed."""
    before = json.dumps([CODE, DOCS])
    plan = [CODE, DOCS]
    made = sw.joined("idea-1", plan, "idea-1-1", halves())
    assert [(s["stem"], s.get("was")) for s in made] == [
        ("idea-1-1x1", "idea-1-1"),
        ("idea-1-1x2", "idea-1-1"),
        ("idea-1-2", None),
    ]
    assert json.dumps(plan) == before


@pytest.mark.parametrize(
    ("answer", "says"),
    [
        ([CODE], "exactly 2"),
        ([*halves(), CODE], "exactly 2"),
        ([CODE, DOCS], "kind"),
        ([{**h, "interface": "def other() -> int: ..."} for h in halves()], "interface"),
        ([{**h, "cases": h["cases"][:1]} for h in halves()], "cases"),
        ([CODE, CODE], "same test file"),
        ([CODE, {**CODE, "test_file": "tests/aiplatform/test_later.py"}], "same test file"),
    ],
)
def test_a_bad_split_is_refused(answer: list[dict[str, Any]], says: str) -> None:
    """Nothing may get lost, and no two slices may share a test file."""
    later = {**CODE, "test_file": "tests/aiplatform/test_later.py"}
    with pytest.raises(ValueError, match=says):
        sw.joined("idea-1", [CODE, later], "idea-1-1", answer)


def test_a_slice_that_is_gone_and_two_halves_on_one_document() -> None:
    """A late answer changes nothing; one document is no split."""
    with pytest.raises(ValueError, match="not in the plan"):
        sw.joined("idea-1", [CODE], "idea-1-2", halves())
    with pytest.raises(ValueError, match="document"):
        sw.joined("idea-1", [DOCS], "idea-1-1", [DOCS, DOCS])


def test_the_planner_sees_one_slice_and_why() -> None:
    """Its task is a plan task with its own id, brief and inputs."""
    plan = sw.joined("idea-1", [CODE, DOCS], "idea-1-1", halves())
    task_id, spec = sw.split_spec("idea-1", plan, "idea-1-1x2", "steps", approved())
    assert task_id == "idea-1-1x2-split"
    assert spec.startswith("---\nid: idea-1-1x2-split\njob: plan\n")
    assert sw.SPLIT_BRIEF in spec
    assert wp.PLAN_BRIEF not in spec
    assert sw.REASONS["steps"] in spec
    assert HALF in spec
    assert "Say so: docs/engineering/onboarding.md" in spec
    assert '"stem"' not in spec
    assert '"was"' not in spec
    assert not spec_check.problems(spec, lambda _path: True)
    alone = sw.split_spec("idea-1", [CODE], "idea-1-1", "overflow", approved())[1]
    assert "## The other slices\n\n    None.\n" in alone


def test_replaced_names_the_last_task_of_the_second_half() -> None:
    """What was built on the old slice is then built on the new one."""
    plan = sw.joined("idea-1", [CODE, DOCS], "idea-1-1", halves())
    old = {"idea-1-1i": {"state": "review"}, "idea-1-1t": {"state": "superseded"},
           "idea-1-1c": blocked()}  # fmt: skip
    assert sw.replaced("idea-1", plan, old) == []
    now = old | {"idea-1-1x2c": {"state": "pending"}}
    assert sw.replaced("idea-1", plan, now) == [
        ("idea-1-1i", "idea-1-1x2c"),
        ("idea-1-1c", "idea-1-1x2c"),
    ]
    other = {**DOCS, "file": "docs/engineering/other.md"}
    docs = sw.joined("idea-1", [DOCS], "idea-1-1", [DOCS, other])
    state = {"idea-1-1": blocked(), "idea-1-1x2": {"state": "pending"}}
    assert sw.replaced("idea-1", docs, state) == [("idea-1-1", "idea-1-1x2")]
