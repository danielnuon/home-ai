"""Property tests: the tasks made from a plan."""

import json
import sys
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import contextlib

import task_queue
import work_items as wi
import work_plan as wp

from tests.aiplatform.test_work_plan import plan


def _returns_or_refuses(call):
    """Run call and pass when it returns or raises ValueError; any other error comes out."""
    with contextlib.suppress(ValueError):
        call()


@settings(max_examples=100, deadline=None)
@given(st.text())
def test_planner_spec_body_indented(t: str) -> None:
    """For any text t, the body after the request heading is indented."""
    spec = wp.planner_spec("a", "requirements", [("The request", t)])
    body = spec.split("\n## The request\n", 1)[1]
    lines = body.split("\n")
    for line in lines:
        if line.startswith("## "):
            break
        assert line == "" or line.startswith("    ")


@settings(max_examples=100, deadline=None)
@given(st.text())
def test_planner_spec_front_matter(t: str) -> None:
    """For any text t, the front matter matches the request front."""
    spec = wp.planner_spec("a", "requirements", [("The request", t)])
    front = task_queue.parse_front(spec)
    expected = task_queue.parse_front(wp.planner_spec("x", "requirements", [("The request", "")]))
    # Compare all fields except id which differs
    front_cmp = {k: v for k, v in front.items() if k != "id"}
    expected_cmp = {k: v for k, v in expected.items() if k != "id"}
    assert front_cmp == expected_cmp


@settings(max_examples=100, deadline=None)
@given(st.integers(1, 4))
def test_slice_specs_ids_unique_and_short(n: int) -> None:
    """For 1 to 4 code slices, the task ids are unique and at most 64 chars."""
    slices = [
        {
            "kind": "code",
            "title": f"Slice {i}",
            "file": f"src/aiplatform/vault/c{i}.py",
            "test_file": f"tests/aiplatform/test_c{i}.py",
            "interface": f'def f{i}() -> int:\n    """Doc."""\n    raise NotImplementedError\n',
            "steps": [f"Step {i}"],
            "cases": ["case 1", "case 2", "case 3"],
            "read": [],
        }
        for i in range(1, n + 1)
    ]
    specs = wp.slice_specs("i" * 40, "text", plan(*slices))
    ids = [s[0] for s in specs]
    assert len(ids) == len(set(ids))
    for ident in ids:
        assert len(ident) <= 64


@settings(max_examples=100, deadline=None)
@given(st.integers(1, 4))
def test_slice_specs_depends_on(n: int) -> None:
    """For 1 to 4 code slices, depends_on chains each task to the previous."""
    slices = [
        {
            "kind": "code",
            "title": f"Slice {i}",
            "file": f"src/aiplatform/vault/c{i}.py",
            "test_file": f"tests/aiplatform/test_c{i}.py",
            "interface": f'def f{i}() -> int:\n    """Doc."""\n    raise NotImplementedError\n',
            "steps": [f"Step {i}"],
            "cases": ["case 1", "case 2", "case 3"],
            "read": [],
        }
        for i in range(1, n + 1)
    ]
    specs = wp.slice_specs("i" * 40, "text", plan(*slices))
    for idx, (_, spec) in enumerate(specs):
        front = task_queue.parse_front(spec)
        if idx == 0:
            assert front.get("depends_on", []) == []
        else:
            assert front["depends_on"] == [specs[idx - 1][0]]


@settings(max_examples=100, deadline=None)
@given(
    st.lists(
        st.sampled_from(["pending", "running", "review", "done", "blocked", "cancelled"]),
        max_size=5,
    ),
    st.sampled_from(["", "approve", "changes", "none"]),
    st.sampled_from(["", "fixable", "other"]),
    st.integers(0, 3),
)
def test_decide_neither_approve_nor_queue_fix(
    tasks: list[str], verdict: str, ci: str, fixes: int
) -> None:
    """For any tasks, verdict, ci and fixes, decide gives neither approve nor queue_fix."""
    facts = wp.Facts(
        requirements=True,
        approved=True,
        plan=True,
        tasks=tuple(tasks),
        verdict=verdict,
        ci=ci,
        fixes=fixes,
        act=False,
    )
    action, _ = wp.decide(facts)
    assert action in wp.ACTIONS
    assert action != "approve"
    assert action != "queue_fix"


def test_store_answer_plan(tmp_path) -> None:
    """store_answer writes plan.json with the expected JSON content."""
    answer = {"version": 1, "slices": ["é"]}
    wi.store_answer(tmp_path, "plan", answer)
    path = tmp_path / wi.PLAN
    assert path.exists()
    expected = json.dumps(answer, indent=2, ensure_ascii=False) + "\n"
    assert path.read_text(encoding="utf-8") == expected


def test_items_empty_when_work_missing(tmp_path) -> None:
    """Items returns [] when the work folder is missing."""
    assert wi.items(tmp_path) == []


def test_items_empty_when_work_is_file(tmp_path) -> None:
    """Items returns [] when the work path is a file."""
    (tmp_path / "work").write_text("")
    assert wi.items(tmp_path) == []


def test_items_empty_when_work_is_link_to_folder(tmp_path) -> None:
    """Items returns [] when the work path is a link to a real folder."""
    real = tmp_path / "real_work"
    real.mkdir()
    (real / "a").mkdir()
    tmp_path.joinpath("work").symlink_to(real)
    assert wi.items(tmp_path) == []
