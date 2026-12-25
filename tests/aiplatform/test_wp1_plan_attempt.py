"""Tests for running a planner task and storing what it wrote."""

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

RULES = "config/factory/protected_paths.txt"
BASE = "a" * 40
GOOD = patch(tq.work_plan.REQUIREMENTS_FILE, json.dumps(REQUIREMENTS))
PLAN = patch(tq.work_plan.PLAN_FILE, json.dumps({"version": 1, "slices": [CODE]}))


class Bench:
    """A queue with one item, and a stand-in for the planner's run."""

    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Make the queue; nothing here starts git or a program."""
        self.q = tq.Queue(tmp_path / "q")
        self.item = self.q.root / "work" / "idea-1"
        self.item.mkdir(parents=True)
        self.run_folder = tmp_path / "run"
        self.run_folder.mkdir()
        self.patch: str | None = GOOD
        self.reply: Any = {"task_dir": str(self.run_folder), "base": BASE, "exit_status": "X"}
        self.files = {RULES: "config/", "src/aiplatform/vault/notes.py": "text"}
        self.fetch_result = 0
        self.runs: list[str] = []
        monkeypatch.setattr(tq, "run_agent", self.run)
        monkeypatch.setattr(tq, "sh", self.fetch)
        monkeypatch.setattr(tq, "_base_file", self.base_file)
        monkeypatch.setattr(tq, "publish", lambda *_: pytest.fail("a planner task was pushed"))

    def fetch(self, cmd: list[str], _log: Path, timeout: int) -> int:
        """Only ``main`` is fetched, and only with a time limit."""
        assert cmd[:2] == ["git", "-C"]
        assert cmd[3:] == ["fetch", "-q", "origin", "+refs/heads/main:refs/remotes/origin/main"]
        assert timeout == 180
        return self.fetch_result

    def base_file(self, base: str, path: str) -> str | None:
        """A file of the commit the planner started from."""
        assert base == BASE
        return self.files.get(path)

    def run(self, _task: Any, base: str, _log: Path, _q: Any) -> tuple[Any, str]:
        """Leave the patch where run.py leaves it."""
        self.runs.append(base)
        if self.patch is not None:
            (self.run_folder / "patch.diff").write_text(self.patch)
        return self.reply, "x" * 300 + "the end"

    def add(self, step: str = "requirements", **changes: Any) -> None:
        """Queue the planner task the way the queue does."""
        text = "---\nid: idea-1-ask\njob: plan\ndata_class: internal\n---\n# Ask\n\nBody.\n"
        (self.q.root / "inbox" / "idea-1-ask.md").write_text(text)
        self.q.ingest()
        task = self.q.load("idea-1-ask") | {"work_item": "idea-1", "work_step": step} | changes
        self.q.save(task, "queued")

    def go(self) -> dict[str, Any]:
        """One attempt, from claim to finish; returns the task afterwards."""
        task = self.q.claim(self.q.load("idea-1-ask"))
        self.q.finish(task, tq.execute(task, "unused", self.q))
        found: dict[str, Any] = self.q.load("idea-1-ask")
        return found

    def stored(self) -> list[str]:
        """The files in the item's folder."""
        return sorted(path.name for path in self.item.iterdir())


@pytest.fixture
def bench(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Bench:
    """A queue with an empty item."""
    return Bench(tmp_path, monkeypatch)


def test_good_requirements_are_stored(bench: Bench) -> None:
    """The task is done without a branch, and the answer is only in the item's folder."""
    bench.add()
    task = bench.go()
    assert (task["state"], task["note"]) == ("done", "requirements written")
    assert task.get("branch") is None
    assert bench.runs == ["origin/main"]
    events = (bench.q.root / "events.jsonl").read_text().splitlines()
    assert json.loads(events[-1])["event"] == "done"
    assert (bench.item / "requirements.md").read_text().startswith("# Count open notes")
    assert json.loads((bench.item / "requirements.json").read_text()) == REQUIREMENTS
    assert "answer" not in task["history"][-1]
    assert "Count open notes" not in (bench.q.root / "tasks" / "idea-1-ask.json").read_text()


def test_a_good_plan_is_stored(bench: Bench) -> None:
    """A plan has its own file."""
    bench.patch = PLAN
    bench.add("plan")
    assert bench.go()["note"] == "plan written"
    assert bench.stored() == ["plan.json"]
    assert len(json.loads((bench.item / "plan.json").read_text())["slices"]) == 1


def test_a_refused_answer_is_tried_again_with_the_reason(bench: Bench) -> None:
    """The reason reaches the planner's next attempt and never a note."""
    bench.patch = patch(tq.work_plan.REQUIREMENTS_FILE, json.dumps(REQUIREMENTS | {"extra": 1}))
    bench.add()
    task = bench.go()
    assert (task["state"], task["note"]) == ("pending", "the planner's answer was refused")
    assert bench.stored() == []
    advice = tq.attempt_spec(bench.q.claim(task), bench.q).read_text()
    assert "Your file was refused: " in advice
    assert "needs exactly the keys" in advice


def test_a_plan_for_a_protected_file(bench: Bench) -> None:
    """Nothing is stored for a plan the rules refuse."""
    bench.patch = PLAN
    bench.files[RULES] = "src/aiplatform/vault/"
    bench.add("plan")
    assert bench.go()["note"] == "the planner's answer was refused"
    assert bench.stored() == []


def no_list(bench: Bench) -> None:
    """The base has no protected list."""
    bench.patch = PLAN
    del bench.files[RULES]


def no_result(bench: Bench) -> None:
    """run.py ended without a result."""
    bench.reply = None


def no_patch(bench: Bench) -> None:
    """The run left no patch."""
    bench.patch = None


def no_fetch(bench: Bench) -> None:
    """GitHub can't be reached."""
    bench.fetch_result = 1


def no_folder(bench: Bench) -> None:
    """The item's folder is gone, so the answer has no place."""
    bench.item.rmdir()
    bench.patch = PLAN


@pytest.mark.parametrize(
    ("fault", "note"),
    [
        (no_list, "protected list missing on the base"),
        (no_result, "run.py gave no result: " + "x" * 193 + "the end"),
        (no_patch, "the planner left no patch"),
        (no_fetch, "git fetch of main failed"),
        (no_folder, "the planner's answer could not be stored"),
    ],
)
def test_trouble_outside_the_task(bench: Bench, fault: Any, note: str) -> None:
    """The task waits and tries again, and no attempt is counted."""
    bench.add("plan")
    fault(bench)
    task = bench.go()
    assert (task["state"], task["note"], task["attempts"]) == ("pending", note, 0)
    assert task["infra_failures"] == 1
    assert not (bench.item / "plan.json").exists()


@pytest.mark.parametrize(
    "changes", [{"work_item": None}, {"work_step": None}, {"work_step": "code"}]
)
def test_only_the_queue_starts_a_planner(bench: Bench, changes: dict[str, Any]) -> None:
    """A spec from the inbox can't: it blocks at once and nothing runs."""
    bench.add(**changes)
    task = bench.go()
    assert (task["state"], task["note"]) == ("blocked", "not a planner task the queue made")
    assert bench.runs == []


def test_the_front_matter_cannot_name_an_item(bench: Bench) -> None:
    """``work_item`` in a spec's front matter is not taken over."""
    text = (
        "---\nid: idea-1-ask\njob: plan\ndata_class: internal\n"
        "work_item: idea-1\nwork_step: plan\n---\n# Ask\n\nBody.\n"
    )
    (bench.q.root / "inbox" / "idea-1-ask.md").write_text(text)
    bench.q.ingest()
    assert bench.go()["state"] == "blocked"
    assert bench.runs == []


def test_the_numbers_of_a_run_are_kept(bench: Bench) -> None:
    """A planner's attempt is measured like any other."""
    numbers = {"steps": 4, "minutes": 2.5, "model": "m", "usage": {"calls": 1}, "sandbox": {}}
    bench.reply |= numbers
    bench.add()
    entry = bench.go()["history"][-1]
    assert numbers | {"exit_status": "X"} == {key: entry[key] for key in [*numbers, "exit_status"]}
    assert entry["task_dir"] == str(bench.run_folder)
