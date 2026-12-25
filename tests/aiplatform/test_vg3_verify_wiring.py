"""``verify`` runs the factory's gates in clones that no check has touched (vg3)."""

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

_DIR = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
_SPEC = importlib.util.spec_from_file_location("task_queue", _DIR / "task_queue.py")
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(tq)

PATCH = "diff --git a/a.txt b/a.txt\n"
TASK = {"id": "t1", "class": "code"}
BASE_FILES = {
    "config/factory/protected_paths.txt": "secret/\n",
    "scripts/local-coder/mutate.py": "# the base's script\n",
}


class Bench:
    """A finished attempt, with stand-ins for git and Docker that record what they were asked."""

    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Write the task folder and replace every helper that would start a program."""
        self.dir = tmp_path / "t1"
        self.dir.mkdir()
        front = "---\nid: t1\nrisk: R2\nchecks:\n  - one\n  - two\n---\n# T\n"
        (self.dir / "spec.md").write_text(front)
        (self.dir / "patch.diff").write_text(PATCH)
        self.log = tmp_path / "log"
        self.base_files = dict(BASE_FILES)
        self.main_files: dict[str, str] = {}  # Main's copies, for a base older than the gates.
        self.planted: dict[str, str] = {}  # Files the patch itself adds to a clone.
        self.refuse = ""  # The clone folder in which the patch does not apply.
        self.check_result = (True, "exit 0")
        self.clones: list[tuple[str, str, Path, str]] = []
        self.commands: list[tuple[Any, ...]] = []
        monkeypatch.setitem(sys.modules, "run", SimpleNamespace(IMAGE="image"))
        monkeypatch.setattr(tq, "_base_file", self.base_file)
        monkeypatch.setattr(tq, "patched_clone", self.clone)
        monkeypatch.setattr(tq, "run_contained", self.check)
        monkeypatch.setattr(tq, "_gate_run", self.gate_run)

    def base_file(self, base: str, path: str) -> str | None:
        """A file of the base commit or of main, and of no other commit."""
        return {"abc": self.base_files, "origin/main": self.main_files}[base].get(path)

    def clone(self, folder: Path, base: str, patch: Path, log: Path, *, include: str = "") -> bool:
        """Make the clone's folder with one file that says which version it holds."""
        assert (patch, log) == (self.dir / "patch.diff", self.log)
        self.clones.append((folder.name, base, patch, include))
        if folder.name == self.refuse:
            return False
        repo = folder / "repo"
        repo.mkdir(parents=True)
        (repo / "a.txt").write_text("old" if include else "new")
        for name, text in self.planted.items():
            (repo / name).write_text(text)
        return True

    def check(
        self, _run: Any, folder: Path, _cls: str, _check: str, _log: Path
    ) -> tuple[bool, str]:
        """A check whose tests change the clone they run in."""
        (folder / "repo" / "a.txt").write_text("changed by a test")
        (folder / "repo" / "planted.py").write_text("")
        return self.check_result

    def gate_run(self, run: Any, folder: Path, *rest: Any) -> tuple[int, str]:
        """Record a gate's command and leave a report."""
        assert (run.IMAGE, rest[-1]) == ("image", self.log)
        self.commands.append((folder.name, *rest[:-1]))
        (folder / "repo" / ".mutation-report.json").write_text("the report")
        return 1, "output"

    def verify(self) -> tuple[bool, str]:
        """Run ``verify`` on the attempt; no gate folder may be left behind."""
        try:
            result: tuple[bool, str] = tq.verify(
                TASK, {"task_dir": str(self.dir), "base": "abc"}, self.log
            )
        finally:
            assert not (self.dir.parent / "t1-gates").exists()
            assert not (self.dir.parent / "t1-red").exists()
        return result


@pytest.fixture
def bench(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Bench:
    """A finished attempt whose checks pass."""
    return Bench(tmp_path, monkeypatch)


def gates(monkeypatch: pytest.MonkeyPatch, body: Any) -> None:
    """Replace ``run_gates`` with ``body(front, patch, protected, run, read_report)``."""
    monkeypatch.setattr(tq.verify_gates, "run_gates", body)


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        ((True, "mutation: score 0.9"), (True, "2 checks passed; mutation: score 0.9")),
        ((True, ""), (True, "2 checks passed")),
        (
            (False, "gate: touches protected paths: x"),
            (False, "gate: touches protected paths: x"),
        ),
    ],
)
def test_the_gates_decide(
    bench: Bench,
    monkeypatch: pytest.MonkeyPatch,
    answer: tuple[bool, str],
    expected: tuple[bool, str],
) -> None:
    """The gates get the spec, the patch and the base's protected list, and their word counts."""
    seen: list[Any] = []

    def body(front: Any, patch: str, protected: str, *_: Any) -> tuple[bool, str]:
        seen.append((front["risk"], front["checks"], patch, protected))
        return answer

    gates(monkeypatch, body)
    assert bench.verify() == expected
    assert seen == [("R2", ["one", "two"], PATCH, "secret/\n")]


def test_a_failed_check_ends_before_the_gates(
    bench: Bench, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No gate runs on a patch that fails its own checks."""
    gates(monkeypatch, lambda *_: pytest.fail("the gates ran"))
    bench.check_result = (False, "exit 1")
    assert bench.verify() == (False, "check failed: one (exit 1)")
    assert [clone[0] for clone in bench.clones] == ["t1-check"]


def test_gate_commands_run_in_a_fresh_clone(bench: Bench, monkeypatch: pytest.MonkeyPatch) -> None:
    """What the checks changed isn't there; the patch and the base's mutation script are."""

    def body(_f: Any, _p: str, _l: str, run: Any, read_report: Any) -> tuple[bool, str]:
        repo = bench.dir.parent / "t1-gates" / "repo"
        assert run("cmd", False, 5) == (1, "output")
        assert (repo / "a.txt").read_text() == "new"
        assert (repo / "patch.diff").read_text() == PATCH
        assert (repo / ".gate-mutate.py").read_text() == "# the base's script\n"
        assert not (repo / "planted.py").exists()
        assert read_report() == "the report"
        (repo / ".mutation-report.json").unlink()
        (repo / ".mutation-report.json").symlink_to(repo / "a.txt")
        with pytest.raises(OSError):
            read_report()
        return True, ""

    gates(monkeypatch, body)
    assert bench.verify()[0]
    assert bench.commands == [("t1-gates", "code", "cmd", 5)]
    assert [(clone[0], clone[1], clone[3]) for clone in bench.clones] == [
        ("t1-check", "abc", ""),
        ("t1-gates", "abc", ""),
    ]


def test_the_red_check_runs_on_the_base_with_only_the_tests(
    bench: Bench, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A second clone takes the patch's tests and nothing else, not even the gate's own files."""

    def body(_f: Any, _p: str, _l: str, run: Any, _r: Any) -> tuple[bool, str]:
        assert run("cmd", True, 7) == (1, "output")
        repo = bench.dir.parent / "t1-red" / "repo"
        assert (repo / "a.txt").read_text() == "old"
        assert not (repo / ".gate-mutate.py").exists()
        return True, ""

    gates(monkeypatch, body)
    assert bench.verify()[0]
    assert bench.commands == [("t1-red", "code", "cmd", 7)]
    assert bench.clones[-1] == ("t1-red", "abc", bench.dir / "patch.diff", "tests/*")


def test_tests_that_do_not_apply_to_the_base(bench: Bench, monkeypatch: pytest.MonkeyPatch) -> None:
    """The red check has nothing to run on, which the queue does not blame on the task."""
    gates(monkeypatch, lambda _f, _p, _l, run, _r: run("cmd", True, 7))
    bench.refuse = "t1-red"
    with pytest.raises(tq.AttemptFailed) as stop:
        bench.verify()
    assert (stop.value.note, stop.value.infra) == ("gate: no clone for the red check", True)
    assert bench.commands == []


@pytest.mark.parametrize("name", ["patch.diff", ".gate-mutate.py"])
def test_a_patch_may_not_bring_the_gates_own_files(
    bench: Bench, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    """A planted script or patch copy is refused, never used."""
    gates(monkeypatch, lambda *_: pytest.fail("the gates ran"))
    bench.planted = {name: "planted"}
    assert bench.verify() == (False, "gate: the patch may not add the gate's own files")


@pytest.mark.parametrize(
    ("path", "note"),
    [
        ("config/factory/protected_paths.txt", "protected list missing on the base and on main"),
        ("scripts/local-coder/mutate.py", "mutate.py missing on the base and on main"),
    ],
)
def test_a_base_without_the_gates_files(
    bench: Bench, monkeypatch: pytest.MonkeyPatch, path: str, note: str
) -> None:
    """Without a reviewed copy the gate refuses; it never takes its files from the patch."""
    gates(monkeypatch, lambda *_: pytest.fail("the gates ran"))
    del bench.base_files[path]
    bench.planted = {"mutate.py": "planted", "protected_paths.txt": "planted"}
    assert bench.verify() == (False, note)


def test_a_base_older_than_the_gates_uses_mains_files(
    bench: Bench, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The protected list and the script come from main; the clones still start at the base."""
    seen: list[str] = []

    def body(_front: Any, _patch: str, protected: str, *_rest: Any) -> tuple[bool, str]:
        repo = bench.dir.parent / "t1-gates" / "repo"
        seen.extend([protected, (repo / tq.verify_gates.MUTATE_SCRIPT).read_text()])
        return True, ""

    gates(monkeypatch, body)
    bench.base_files.clear()
    bench.main_files = {name: f"main's {text}" for name, text in BASE_FILES.items()}
    assert bench.verify() == (True, "2 checks passed")
    assert seen == ["main's secret/\n", "main's # the base's script\n"]
    assert {base for _, base, *_ in bench.clones} == {"abc"}


def test_the_bases_own_files_come_first(bench: Bench, monkeypatch: pytest.MonkeyPatch) -> None:
    """Main's newer list does not judge a task that started before it."""
    seen: list[str] = []

    def body(_front: Any, _patch: str, protected: str, *_rest: Any) -> tuple[bool, str]:
        seen.append(protected)
        return True, ""

    gates(monkeypatch, body)
    bench.main_files = {name: "main's" for name in BASE_FILES}
    assert bench.verify()[0]
    assert seen == ["secret/\n"]


def test_a_patch_that_does_not_apply_twice(bench: Bench, monkeypatch: pytest.MonkeyPatch) -> None:
    """The gates' clone failing is a failure, not a pass."""
    gates(monkeypatch, lambda *_: pytest.fail("the gates ran"))
    bench.refuse = "t1-gates"
    assert bench.verify() == (False, "patch does not apply to its base")


def test_folders_go_away_after_a_crash(bench: Bench, monkeypatch: pytest.MonkeyPatch) -> None:
    """An error inside the gates comes out, and ``Bench.verify`` finds no folder left."""

    def body(_f: Any, _p: str, _l: str, run: Any, _r: Any) -> tuple[bool, str]:
        run("cmd", True, 7)
        raise RuntimeError("a gate broke")

    gates(monkeypatch, body)
    with pytest.raises(RuntimeError, match="a gate broke"):
        bench.verify()


@pytest.mark.parametrize(("include", "extra"), [("tests/*", ["--include=tests/*"]), ("", [])])
def test_patched_clone_can_apply_part_of_a_patch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, include: str, extra: list[str]
) -> None:
    """Only the apply command changes, and only when a pattern is given."""
    calls: list[list[str]] = []

    def fake_sh(cmd: list[str], *_: Any, **__: Any) -> int:
        calls.append(cmd)
        return 0

    monkeypatch.setattr(tq, "sh", fake_sh)
    patch, clone = tmp_path / "patch.diff", str(tmp_path / "c" / "repo")
    assert tq.patched_clone(tmp_path / "c", "abc", patch, tmp_path / "log", include=include)
    assert calls[-1] == ["git", "-C", clone, "apply", "--index", *extra, str(patch)]
    assert len(calls) == 3


@pytest.mark.parametrize(
    ("note", "advice"),
    [
        (
            "gate: touches protected paths: x",
            "Do not change protected files (config/factory/protected_paths.txt lists them); "
            "undo those changes.",
        ),
        (
            "gate: weakens tests: y",
            "Do not remove or skip tests or weaken assertions; restore them.",
        ),
        (
            "red check: 1 passed on the base",
            "Your new tests must fail on the base before the code exists; make them test the "
            "behaviour the spec asks for.",
        ),
        (
            "mutation: score 0.5 under 0.8",
            "Your tests do not catch enough changes to the code you wrote; add assertions on "
            "exact values and edge cases.",
        ),
        ("gate: the patch may not add the gate's own files", ""),
        (
            "check failed: weakens tests touches protected paths",
            "The queue ran the spec's checks on your files. "
            "check failed: weakens tests touches protected paths",
        ),
    ],
)
def test_the_retry_is_told_what_to_change(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, note: str, advice: str
) -> None:
    """A failed gate's advice reaches the next attempt; a failed check names itself."""
    done = {"exit_status": "Submitted", "files_touched": ["a"], "task_dir": str(tmp_path)}
    monkeypatch.setattr(tq, "sh", lambda *_, **__: 0)
    monkeypatch.setattr(tq, "_preflight_or_fail", lambda *_: None)
    monkeypatch.setattr(tq, "run_agent", lambda *_: (done, ""))
    monkeypatch.setattr(tq, "verify", lambda *_: (False, note))
    with pytest.raises(tq.AttemptFailed) as caught:
        tq.attempt(TASK, "abc", SimpleNamespace(root=tmp_path), tmp_path / "log", {})
    assert (caught.value.note, caught.value.feedback) == (note, advice)
