"""Refuse a spec that says to create a file that already exists."""

import importlib.util
from pathlib import Path

import pytest

_DIR = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
_SPEC = importlib.util.spec_from_file_location("task_queue", _DIR / "task_queue.py")
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)
sc = tq.spec_check


def _make_spec(body: str) -> str:
    """Return a valid spec with the given body text."""
    return f"""---
id: sx1-test
data_class: public
allowed_paths:
  - scripts/local-coder/x.py
checks:
  - echo ok
---
{body}
"""


def test_create_existing_produces_problem():
    """Body says create, file exists -> one problem."""
    spec = _make_spec("Create scripts/local-coder/x.py.")
    problems = sc.problems(spec, exists=lambda p: True)
    assert len(problems) == 1
    assert problems[0].startswith("scripts/local-coder/x.py already exists")


def test_create_nonexistent_no_problem():
    """Body says create, file does not exist -> no problem about that path."""
    spec = _make_spec("Create scripts/local-coder/x.py.")
    problems = sc.problems(spec, exists=lambda p: False)
    assert not any("scripts/local-coder/x.py already exists" in p for p in problems)


def test_do_not_create_no_problem():
    """Body says edit and explicitly not create -> no problem."""
    spec = _make_spec("Edit x.py. Do not create a new one.")
    problems = sc.problems(spec, exists=lambda p: True)
    assert not any("scripts/local-coder/x.py already exists" in p for p in problems)


def test_add_no_create_keyword_no_problem():
    """Body says add a function, no create keyword -> no problem."""
    spec = _make_spec("Add a function to x.py.")
    problems = sc.problems(spec, exists=lambda p: True)
    assert not any("scripts/local-coder/x.py already exists" in p for p in problems)


@pytest.mark.parametrize(
    "body",
    [
        "Create tests/aiplatform/test_x.py for x.py.",
        "Create tests/a/test_y.py. Import scripts/local-coder/x.py in it.",
        "Don't create scripts/local-coder/x.py.",
    ],
)
def test_no_false_positives(body: str) -> None:
    """These bodies should not trigger the 'already exists' problem for x.py."""
    spec = _make_spec(body)
    problems = sc.problems(spec, exists=lambda p: p == "scripts/local-coder/x.py")
    assert not any("scripts/local-coder/x.py already exists" in p for p in problems)
