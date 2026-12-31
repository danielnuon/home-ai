"""Tests that the factory undoes its own merges when they broke main, and nothing else."""

import json
import sys
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))
import github_client  # noqa: E402
import integrator  # noqa: E402
import main_heal  # noqa: E402
import rollback  # noqa: E402

GREEN, OLD, HEAD = "a" * 40, "b" * 40, "c" * 40
UNDO, MERGED = "d" * 40, "e" * 40
NOW = datetime(2026, 5, 1, 12, tzinfo=UTC)
BRANCH = f"local/recover-{HEAD}"


class Fake:
    """A main that two factory merges turned red."""

    def __init__(self) -> None:
        """Two red commits on a green one, and no undo yet."""
        self.rows = [(HEAD, OLD, "red"), (OLD, GREEN, "red"), (GREEN, "", "green")]
        self.trees = {GREEN: "1" * 40, OLD: "2" * 40, HEAD: "3" * 40, MERGED: "1" * 40}
        self.check = "missing"
        self.state = "open"
        self.done: list[Any] = []
        self.broken: set[str] = set()
        self.ended = (NOW + timedelta(minutes=5)).isoformat()
        self.branch: str | None = None

    def _call(self, name: str) -> None:
        if name in self.broken:
            raise github_client.GitHubError(500, "made-up failure")
        self.done.append(name)

    def _main_history(self) -> list[tuple[str, str, str]]:
        return self.rows

    def tree_of(self, commit: str) -> str:
        """The files of a commit."""
        return self.trees[commit]

    def commit_tree(self, tree: str, parent: str, message: str) -> str:
        """Make the undo."""
        self._call("commit")
        assert parent == HEAD
        assert "Status-Unchanged: " in message
        self.trees[UNDO] = tree
        return UNDO

    def undo_branch(self, branch: str, commit: str) -> None:
        """Make the branch."""
        self._call("branch")
        assert (branch, commit) == (BRANCH, UNDO)
        assert self.branch in {None, UNDO}
        self.branch = commit

    def branch_commit(self, branch: str) -> str | None:
        """Where the branch points."""
        assert branch == BRANCH
        return self.branch

    def ci_ended(self, sha: str) -> str:
        """When CI answered about main."""
        assert sha == HEAD
        return self.ended

    def open_pr(self, head: str, _title: str, body: str) -> int:
        """Open or find the pull request."""
        self._call("pr")
        assert head == BRANCH
        assert "trial" not in body
        return 7

    def pr_open(self, _number: int) -> bool:
        """Whether nobody closed it."""
        return self.state == "open"

    def close_pr(self, _number: int) -> None:
        """Close it."""
        self._call("close")
        self.state = "closed"

    def merged_commit(self, _number: int, branch: str, sha: str) -> str | None:
        """The merge commit once merged."""
        assert (branch, sha) == (BRANCH, UNDO)
        return MERGED if self.state == "merged" else None

    def check_state(self, sha: str) -> str:
        """CI's answer about the undo."""
        assert sha == UNDO
        return self.check

    def merge(self, number: int, sha: str) -> str:
        """Merge it."""
        assert (number, sha) == (7, UNDO)
        self.state = "merged"
        self._call("merge")
        self.rows = [(MERGED, HEAD, "pending"), *self.rows]
        return MERGED


def merge_row(sha: str, item: str) -> dict[str, Any]:
    """One merge in the ledger."""
    flags = {"owner_tapped": False, "reverted": False, "escape": False}
    return {"sha": sha, "item": item, "risk": "R0", **flags, "date": "2026-05-01"}


@pytest.fixture
def queue(tmp_path: Path) -> Path:
    """A switched-on queue whose case ran the failed jobs again."""
    (tmp_path / rollback.SWITCH).touch()
    rows = [merge_row("9" * 40, "trial-a"), merge_row(OLD, "trial-b"), merge_row(HEAD, "trial-c")]
    ledger = {"version": 1, "merges": rows, "seeded": [True], "prs": {"trial-c": 3}}
    integrator.save_ledger(str(tmp_path / rollback.LEDGER), ledger)
    save_case(tmp_path, "rerun")
    return tmp_path


def save_case(queue: Path, step: str, **more: str) -> None:
    """The open case about main."""
    case = {"version": 1, "signature": "s", "first": OLD, "head": HEAD, "jobs": ["test"]}
    times = {"opened": NOW.isoformat(), "since": NOW.isoformat()}
    main_heal.save_case(queue, {**case, **times, "step": step, **more})


def step_of(queue: Path) -> str:
    """The step of the open case."""
    case = main_heal.read_case(queue)
    assert case is not None
    return str(case["step"])


def go(queue: Path, fake: Fake, hours: float = 0) -> list[str]:
    """One pass, some hours later."""
    return rollback.run(queue, lambda: fake, NOW + timedelta(hours=hours))


def reverted(queue: Path) -> list[str]:
    """The items the ledger calls reverted."""
    ledger = integrator.load_ledger(str(queue / rollback.LEDGER))
    return [m["item"] for m in ledger["merges"] if m["reverted"]]


def test_whole_undo(queue: Path) -> None:
    """Opened, waited for, merged, recorded, and forgotten once main is green."""
    fake = Fake()
    assert go(queue, fake) == ["undo: pull request opened"]
    assert fake.done == ["commit", "branch", "pr"]
    assert step_of(queue) == "fix"
    fake.check = "pending"
    assert go(queue, fake, 1) == []
    assert reverted(queue) == []
    fake.check = "success"
    assert go(queue, fake, 2) == ["undo: merged"]
    assert reverted(queue) == ["trial-b", "trial-c"]
    ledger = integrator.load_ledger(str(queue / rollback.LEDGER))
    assert (ledger["seeded"], ledger["prs"]) == ([True], {"trial-c": 3})
    assert ledger["merges"][2] == {**merge_row(HEAD, "trial-c"), "reverted": True}
    assert go(queue, fake, 3) == []
    fake.rows[0] = (MERGED, HEAD, "green")
    assert go(queue, fake, 4) == ["undo: main is green again"]
    assert not (queue / rollback.UNDO).exists()
    assert fake.done.count("commit") == fake.done.count("merge") == 1


def test_off(queue: Path) -> None:
    """Without the switch, or with a link in its place, GitHub isn't even set up."""

    def connect() -> Fake:
        raise AssertionError("the token was read")

    (queue / rollback.SWITCH).unlink()
    assert rollback.run(queue, connect, NOW) == []
    (queue / "real").touch()
    (queue / rollback.SWITCH).symlink_to(queue / "real")
    assert rollback.run(queue, connect, NOW) == []


@pytest.mark.parametrize("step", ["waiting", "fix", "parked"])
def test_only_after_the_rerun(queue: Path, step: str) -> None:
    """The failed jobs must have run twice, and nobody else may be on it."""
    save_case(queue, step)
    fake = Fake()
    assert go(queue, fake) == []
    assert fake.done == []


def test_no_case(queue: Path) -> None:
    """Without a case there is nothing to undo."""
    (queue / main_heal.CASE).unlink()
    assert go(queue, Fake()) == []


OTHER = "f" * 40


@pytest.mark.parametrize(
    "rows",
    [
        [(HEAD, OLD, "pending"), (OLD, GREEN, "red"), (GREEN, "", "green")],
        [(HEAD, OLD, "green")],
        [(OTHER, HEAD, "red"), (HEAD, OLD, "red"), (OLD, GREEN, "red"), (GREEN, "", "green")],
        [(HEAD, OTHER, "red"), (OTHER, OLD, "red"), (OLD, GREEN, "red"), (GREEN, "", "green")],
        [(HEAD, OLD, "red"), (OLD, GREEN, "pending"), (GREEN, "", "green")],
        [(HEAD, OLD, "red"), (OLD, GREEN, "red")],
        [(HEAD, GREEN, "red"), (GREEN, "", "green")],
    ],
    ids=["again", "green", "newer", "somebody else's", "unknown", "no green", "another case"],
)
def test_leaves_main_alone(queue: Path, rows: list[tuple[str, str, str]]) -> None:
    """Anything but an unbroken run of the factory's own merges is not touched."""
    fake = Fake()
    fake.rows = rows
    assert go(queue, fake) == []
    assert fake.done == []
    assert step_of(queue) == "rerun"


def test_never_undoes_twice(queue: Path) -> None:
    """A merge that the ledger already calls reverted isn't the factory's to undo again."""
    path = str(queue / rollback.LEDGER)
    ledger = integrator.load_ledger(path)
    ledger["merges"][1]["reverted"] = True
    integrator.save_ledger(path, ledger)
    assert go(queue, Fake()) == []


def after(name: str, value: Any) -> Callable[[Fake], None]:
    """A change to the fake."""
    return lambda fake: setattr(fake, name, value)


def moved(fake: Fake) -> None:
    """Somebody merged something else into the red main."""
    fake.rows = [(OTHER, HEAD, "red"), *fake.rows]


def other_files(fake: Fake) -> None:
    """The undo doesn't hold the last green files."""
    fake.check = "success"
    fake.trees[UNDO] = "7" * 40


@pytest.mark.parametrize(
    "change",
    [after("check", "failure"), after("state", "closed"), moved, other_files],
    ids=["ci failed", "closed", "main moved", "other files"],
)
def test_asks_the_owner(queue: Path, change: Callable[[Fake], None]) -> None:
    """An undo that can't go on is dropped, the ledger stays, and Today gets a card."""
    fake = Fake()
    go(queue, fake)
    change(fake)
    assert go(queue, fake, 1) == ["undo: needs the Owner"]
    assert step_of(queue) == "parked"
    assert reverted(queue) == []
    assert go(queue, fake, 2) == []


def test_not_needed_any_more(queue: Path) -> None:
    """Main turned green without it: nothing is merged."""
    fake = Fake()
    go(queue, fake)
    fake.rows = [(HEAD, OLD, "green")]
    fake.check = "success"
    assert go(queue, fake, 1) == ["undo: not needed any more"]
    assert "merge" not in fake.done
    assert fake.state == "closed"
    assert not (queue / rollback.UNDO).exists()


def test_not_closed_yet(queue: Path) -> None:
    """The undo is not forgotten before its pull request is closed."""
    fake = Fake()
    go(queue, fake)
    fake.rows = [(HEAD, OLD, "green")]
    fake.broken = {"close"}
    assert go(queue, fake, 1) == ["undo: not checked"]
    fake.broken = set()
    assert go(queue, fake, 2) == ["undo: not needed any more"]
    assert fake.state == "closed"


def test_closed_by_hand_and_green(queue: Path) -> None:
    """Nothing is left to close."""
    fake = Fake()
    go(queue, fake)
    fake.rows = [(HEAD, OLD, "green")]
    fake.state = "closed"
    assert go(queue, fake, 1) == ["undo: not needed any more"]
    assert "close" not in fake.done


def test_lost_merge_reply(queue: Path) -> None:
    """GitHub merged but the answer got lost: the next pass records it, also on a green main."""
    fake = Fake()
    go(queue, fake)
    fake.check = "success"
    fake.broken = {"merge"}
    assert go(queue, fake, 1) == ["undo: not checked"]
    fake.rows = [(MERGED, HEAD, "green")]
    assert go(queue, fake, 2) == ["undo: merged"]
    assert reverted(queue) == ["trial-b", "trial-c"]


@pytest.mark.parametrize("name", ["branch", "pr"])
def test_goes_on_after_a_failure(queue: Path, name: str) -> None:
    """The same commit is used again when the branch or the pull request failed at first."""
    fake = Fake()
    fake.broken = {name}
    assert go(queue, fake) == ["undo: not checked"]
    assert step_of(queue) == "fix"
    fake.broken = set()
    assert go(queue, fake, 1) == ["undo: pull request opened"]
    assert fake.done.count("commit") == 1


def test_no_start_after_a_failure(queue: Path) -> None:
    """When the commit can't be made, main_heal goes on as if there were no undo."""
    fake = Fake()
    fake.broken = {"commit"}
    assert go(queue, fake) == ["undo: not checked"]
    assert step_of(queue) == "rerun"
    assert not (queue / rollback.UNDO).exists()


@pytest.mark.parametrize("broken", [set[str](), {"pr"}])
def test_gives_up_after_six_hours(queue: Path, broken: set[str]) -> None:
    """No answer from CI, or none from GitHub: the Owner is asked."""
    fake = Fake()
    fake.broken = broken
    go(queue, fake)
    expected = ["undo: not checked"] if broken else []
    assert go(queue, fake, 6) == (expected or [])
    assert go(queue, fake, 6.1) == ["undo: needs the Owner"]
    assert step_of(queue) == "parked"


@pytest.mark.parametrize(("state", "hours"), [("red", 3), ("pending", 9)])
def test_undo_did_not_help(queue: Path, state: str, hours: float) -> None:
    """Main is still red after the undo, or CI never answers: the Owner is asked."""
    fake = Fake()
    go(queue, fake)
    fake.check = "success"
    go(queue, fake, 2)
    fake.rows[0] = (MERGED, HEAD, state)
    assert go(queue, fake, hours) == ["undo: needs the Owner"]
    assert reverted(queue) == ["trial-b", "trial-c"]


@pytest.mark.parametrize(
    "change",
    [
        {"version": 2},
        {"pr": True},
        {"targets": []},
        {"targets": [[HEAD]]},
        {"since": "x"},
        {"x": 1},
    ],
)
def test_damaged_file(queue: Path, change: dict[str, Any]) -> None:
    """A file that isn't as documented is never acted on."""
    fake = Fake()
    go(queue, fake)
    path = queue / rollback.UNDO
    path.write_text(json.dumps({**json.loads(path.read_text()), **change}))
    fake.check = "success"
    assert go(queue, fake, 1) == ["undo: needs the Owner"]
    assert "merge" not in fake.done


def test_linked_file(queue: Path) -> None:
    """A link in place of the file is dropped, not followed."""
    fake = Fake()
    go(queue, fake)
    path = queue / rollback.UNDO
    path.rename(queue / "elsewhere")
    path.symlink_to(queue / "elsewhere")
    assert go(queue, fake, 1) == ["undo: needs the Owner"]
    assert (queue / "elsewhere").exists()
    assert not path.is_symlink()


def test_main_heal_waits_and_closes(queue: Path) -> None:
    """While an undo runs no fix is requested, and a green main closes the case."""
    fake = Fake()
    go(queue, fake)
    tools = main_heal.Tools(lambda: fake.rows, lambda _sha: ["test"], lambda _sha: None)
    assert main_heal.watch(queue, tools, NOW) == []
    assert not (queue / "work").exists()
    fake.rows = [(MERGED, HEAD, "green")]
    assert main_heal.watch(queue, tools, NOW) == ["main: green again"]
    assert json.loads((queue / main_heal.CLOSED).read_text())["state"] == "cleared"


def test_reruns_the_newest_commit_first(queue: Path) -> None:
    """The jobs ran again for an older commit; a factory merge has landed since."""
    save_case(queue, "rerun", head=OLD)
    fake = Fake()
    assert go(queue, fake) == []
    assert fake.done == []


@pytest.mark.parametrize("state", ["open", "merged"])
def test_merged_with_other_files(queue: Path, state: str) -> None:
    """Something else landed in between: the brake learns of the undo, and the Owner is asked."""
    fake = Fake()
    go(queue, fake)
    fake.state, fake.check = state, "success"
    fake.trees[MERGED] = "7" * 40
    assert go(queue, fake, 1) == ["undo: needs the Owner"]
    assert reverted(queue) == ["trial-b", "trial-c"]
    assert not (queue / rollback.UNDO).exists()


def test_another_pull_request(queue: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Only the pull request that CI answered for is merged."""
    fake = Fake()
    go(queue, fake)
    fake.check = "success"
    monkeypatch.setattr(fake, "open_pr", lambda *_args: 8)
    assert go(queue, fake, 1) == ["undo: needs the Owner"]
    assert "merge" not in fake.done


def test_each_step_has_its_own_six_hours(queue: Path) -> None:
    """The time starts again when the pull request is opened and when it is merged."""
    fake = Fake()
    fake.broken = {"pr"}
    go(queue, fake)
    fake.broken = set()
    assert go(queue, fake, 5) == ["undo: pull request opened"]
    assert go(queue, fake, 10) == []
    fake.check = "success"
    assert go(queue, fake, 11) == ["undo: merged"]
    assert go(queue, fake, 16) == []


def test_crash_after_the_ledger(queue: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The ledger was written and the undo's file wasn't: nothing is merged a second time."""
    fake = Fake()
    go(queue, fake)
    fake.check = "success"

    def full(*_args: object) -> None:
        raise OSError("disk full")

    with monkeypatch.context() as patch:
        patch.setattr(rollback, "_save", full)
        assert go(queue, fake, 1) == ["undo: not checked"]
    assert reverted(queue) == ["trial-b", "trial-c"]
    assert go(queue, fake, 2) == ["undo: merged"]
    assert fake.done.count("merge") == 1
    assert reverted(queue) == ["trial-b", "trial-c"]


@pytest.mark.parametrize(
    "ended",
    ["", "2026-05-01T11:59:00Z", "2026-05-01T12:00:29Z"],
    ids=["none", "before", "just then"],
)
def test_a_refused_rerun_undoes_nothing(queue: Path, ended: str) -> None:
    """The red answer is still the first run's, which could be a flaky check."""
    fake = Fake()
    fake.ended = ended
    assert go(queue, fake) == []
    assert (fake.done, step_of(queue)) == ([], "rerun")
    fake.ended = "2026-05-01T12:00:30Z"
    assert go(queue, fake) == ["undo: pull request opened"]


def test_no_merge_while_main_is_pending(queue: Path) -> None:
    """Somebody runs main's checks again: the undo may not be needed."""
    fake = Fake()
    go(queue, fake)
    fake.check = "success"
    fake.rows[0] = (HEAD, OLD, "pending")
    assert go(queue, fake, 1) == []
    assert "merge" not in fake.done
    fake.rows[0] = (HEAD, OLD, "red")
    assert go(queue, fake, 2) == ["undo: merged"]


def test_no_token_for_hours(queue: Path) -> None:
    """An undo that can't reach GitHub at all ends with the Owner too."""

    def locked() -> Fake:
        raise OSError("no token")

    assert rollback.run(queue, locked, NOW) == ["undo: not checked"]
    assert step_of(queue) == "rerun"
    go(queue, Fake())
    assert rollback.run(queue, locked, NOW + timedelta(hours=1)) == ["undo: not checked"]
    assert rollback.run(queue, locked, NOW + timedelta(hours=9)) == ["undo: needs the Owner"]


@pytest.mark.parametrize("same", [True, False])
def test_red_again(queue: Path, same: bool) -> None:
    """The same commit fails later: its undo is used again, but only with the green files."""
    fake = Fake()
    go(queue, fake)
    fake.rows = [(HEAD, OLD, "green")]
    go(queue, fake, 1)
    save_case(queue, "rerun")
    fake.rows, fake.state = Fake().rows, "open"
    if not same:
        fake.trees[UNDO] = "7" * 40
    assert go(queue, fake) == ["undo: pull request opened"]
    assert fake.done.count("commit") == (1 if same else 2)
