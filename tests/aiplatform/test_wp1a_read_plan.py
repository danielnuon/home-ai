"""Tests for reading a planner's answer out of its patch."""

import importlib.util
import json
from pathlib import Path
from typing import Any

import pytest

from tests.aiplatform.test_work_plan import CODE, REQUIREMENTS, patch

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_SPEC = importlib.util.spec_from_file_location("task_queue", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)

BASE = "a" * 40
RULES = "config/factory/protected_paths.txt"


def requirements(**changes: Any) -> str:
    """The patch of a requirements task; ``changes`` replaces fields of a good answer."""
    return patch(tq.work_plan.REQUIREMENTS_FILE, json.dumps(REQUIREMENTS | changes))


def plan() -> str:
    """The patch of a plan task with one good slice."""
    return patch(tq.work_plan.PLAN_FILE, json.dumps({"version": 1, "slices": [CODE]}))


def on_base(monkeypatch: pytest.MonkeyPatch, files: dict[str, str]) -> None:
    """Make the base commit hold exactly these files."""

    def base_file(base: str, path: str) -> str | None:
        assert base == BASE
        return files.get(path)

    monkeypatch.setattr(tq, "_base_file", base_file)


def test_good_requirements_come_back_unchanged() -> None:
    """The parsed answer is what the planner wrote."""
    assert tq.read_plan("requirements", requirements(), BASE) == REQUIREMENTS


def test_requirements_with_another_key() -> None:
    """The parser's advice comes out, so the retry can use it."""
    with pytest.raises(ValueError, match="needs exactly the keys"):
        tq.read_plan("requirements", requirements(extra=1), BASE)


def test_requirements_with_an_address_are_refused() -> None:
    """The real scrubber reads the text: a mail address must not reach a public spec."""
    with pytest.raises(ValueError) as caught:
        tq.read_plan("requirements", requirements(title="Mail person@corp.test"), BASE)
    assert "corp" not in str(caught.value)


def test_the_scrubber_works_without_the_repository_on_the_path(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The queue runs outside the repository's own environment and finds the scrubber itself."""
    src = str(_PATH.parents[2] / "src")
    monkeypatch.setattr(tq.sys, "path", [entry for entry in tq.sys.path if entry != src])
    assert tq._clear("Count open notes")
    assert not tq._clear("Mail person@corp.test")
    assert tq.sys.path.count(src) == 1


def test_a_good_plan(monkeypatch: pytest.MonkeyPatch) -> None:
    """A plan is checked against the base's files and protected list."""
    on_base(monkeypatch, {RULES: "config/", "src/aiplatform/vault/notes.py": "text"})
    answer = tq.read_plan("plan", plan(), BASE)
    assert sorted(answer) == ["slices", "version"]
    assert answer["version"] == 1
    assert [found["file"] for found in answer["slices"]] == [CODE["file"]]


def test_a_plan_for_a_protected_file(monkeypatch: pytest.MonkeyPatch) -> None:
    """The base's protected list counts, not one the planner chose."""
    files = {RULES: "src/aiplatform/vault/", "src/aiplatform/vault/notes.py": "text"}
    on_base(monkeypatch, files)
    with pytest.raises(ValueError, match=r"^slice 1: "):
        tq.read_plan("plan", plan(), BASE)


def test_a_plan_that_reads_a_file_the_base_lacks(monkeypatch: pytest.MonkeyPatch) -> None:
    """A file to read must be on the base."""
    on_base(monkeypatch, {RULES: "config/"})
    with pytest.raises(ValueError, match=r"^slice 1: "):
        tq.read_plan("plan", plan(), BASE)


def test_no_protected_list(monkeypatch: pytest.MonkeyPatch) -> None:
    """Without the list nothing is accepted, and that isn't the planner's fault."""
    on_base(monkeypatch, {"src/aiplatform/vault/notes.py": "text"})
    with pytest.raises(tq.AttemptFailed) as caught:
        tq.read_plan("plan", plan(), BASE)
    assert caught.value.infra
    assert caught.value.note == "protected list missing on the base"


def test_another_step() -> None:
    """Only the two planner steps have an answer to read."""
    with pytest.raises(ValueError, match=r"^not a planner step$"):
        tq.read_plan("code", requirements(), BASE)
