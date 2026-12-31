"""Tests of the GitHub calls that make an undo: exact requests, and refusals."""

import sys
from pathlib import Path
from typing import Any

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))
import github_client  # noqa: E402

REPO = "octo/demo"
ROOT = f"{github_client.API_ROOT}/repos/{REPO}"
COMMIT, TREE, PARENT = "a" * 40, "b" * 40, "c" * 40
BRANCH = f"local/recover-{PARENT}"
REF = f"{ROOT}/git/ref/heads/{BRANCH}"


class Script:
    """A transport that gives prepared answers and remembers the requests."""

    def __init__(self, *answers: tuple[int, Any]) -> None:
        """The answers, in order."""
        self.answers = list(answers)
        self.asked: list[tuple[str, str, Any]] = []

    def __call__(self, method: str, url: str, body: Any, _headers: Any) -> tuple[int, Any]:
        """One request."""
        self.asked.append((method, url, body))
        return self.answers.pop(0)


def client(script: Script) -> github_client.GitHub:
    """A client with a made-up token."""
    return github_client.GitHub(REPO, "made-up", script)


def test_tree_of() -> None:
    """The tree of exactly the commit that was asked for."""
    script = Script((200, {"sha": COMMIT, "tree": {"sha": TREE}}))
    assert client(script).tree_of(COMMIT) == TREE
    assert script.asked == [("GET", f"{ROOT}/git/commits/{COMMIT}", None)]


@pytest.mark.parametrize(
    "answer",
    [{"sha": PARENT, "tree": {"sha": TREE}}, {"sha": COMMIT}, {"sha": COMMIT, "tree": {"sha": ""}}],
)
def test_tree_of_refuses(answer: dict[str, Any]) -> None:
    """Another commit, or no tree."""
    with pytest.raises(github_client.GitHubError):
        client(Script((200, answer))).tree_of(COMMIT)


def test_commit_tree() -> None:
    """One parent, the given files, and the answer checked."""
    script = Script((201, {"sha": COMMIT, "tree": {"sha": TREE}, "parents": [{"sha": PARENT}]}))
    assert client(script).commit_tree(TREE, PARENT, "words") == COMMIT
    body = {"message": "words", "tree": TREE, "parents": [PARENT]}
    assert script.asked == [("POST", f"{ROOT}/git/commits", body)]


@pytest.mark.parametrize(
    "answer",
    [
        {"sha": COMMIT, "tree": {"sha": PARENT}, "parents": [{"sha": PARENT}]},
        {"sha": COMMIT, "tree": {"sha": TREE}, "parents": []},
        {"sha": COMMIT, "tree": {"sha": TREE}},
        {"tree": {"sha": TREE}, "parents": [{"sha": PARENT}]},
    ],
)
def test_commit_tree_refuses(answer: dict[str, Any]) -> None:
    """Other files, other parents or no id."""
    with pytest.raises(github_client.GitHubError):
        client(Script((201, answer))).commit_tree(TREE, PARENT, "words")


def test_branch_made() -> None:
    """A missing branch is made."""
    script = Script((404, None), (201, {"object": {"sha": COMMIT}}))
    client(script).undo_branch(BRANCH, COMMIT)
    body = {"ref": f"refs/heads/{BRANCH}", "sha": COMMIT}
    assert script.asked == [("GET", REF, None), ("POST", f"{ROOT}/git/refs", body)]


def test_branch_is_there() -> None:
    """Nothing is sent when it already points at the undo."""
    script = Script((200, {"object": {"sha": COMMIT}}))
    client(script).undo_branch(BRANCH, COMMIT)
    assert script.asked == [("GET", REF, None)]


@pytest.mark.parametrize(
    "answers",
    [[(200, {"object": {"sha": PARENT}})], [(500, None)], [(404, None), (422, None)]],
)
def test_branch_refuses(answers: list[tuple[int, Any]]) -> None:
    """A branch with another commit is never moved, and errors stay errors."""
    script = Script(*answers)
    with pytest.raises(github_client.GitHubError):
        client(script).undo_branch(BRANCH, COMMIT)
    assert not script.answers


@pytest.mark.parametrize("name", ["main", "local/recover-abc", f"{BRANCH}/x", f"x{BRANCH}", ""])
def test_no_other_branch(name: str) -> None:
    """Only an undo's own branch can be made; nothing is sent for another name."""
    script = Script()
    with pytest.raises(ValueError, match="not an undo branch"):
        client(script).undo_branch(name, COMMIT)
    with pytest.raises(ValueError, match="not an undo branch"):
        client(script).branch_commit(name)
    assert script.asked == []


def test_pr_open() -> None:
    """Open, closed, and anything else is refused."""
    assert client(Script((200, {"state": "open"}))).pr_open(7) is True
    script = Script((200, {"state": "closed"}))
    assert client(script).pr_open(7) is False
    assert script.asked == [("GET", f"{ROOT}/pulls/7", None)]
    with pytest.raises(github_client.GitHubError):
        client(Script((200, {}))).pr_open(7)


def test_close_pr() -> None:
    """One PATCH, and the answer must say closed."""
    script = Script((200, {"state": "closed"}))
    client(script).close_pr(7)
    assert script.asked == [("PATCH", f"{ROOT}/pulls/7", {"state": "closed"})]
    with pytest.raises(github_client.GitHubError):
        client(Script((200, {"state": "open"}))).close_pr(7)


@pytest.mark.parametrize(
    "path", ["git/refs/heads/main", "pulls/7/merge", "pulls/0", "pulls/7?x=1", ""]
)
def test_patch_only_closes(path: str) -> None:
    """The transport changes nothing but a pull request that way."""
    with pytest.raises(ValueError, match="unexpected GitHub target"):
        github_client._validate_target("PATCH", f"{ROOT}/{path}")
    github_client._validate_target("PATCH", f"{ROOT}/pulls/7")
    with pytest.raises(ValueError, match="unexpected GitHub target"):
        github_client._validate_target("DELETE", f"{ROOT}/pulls/7")


@pytest.mark.parametrize(
    ("status", "app", "state"),
    [
        ("in_progress", "github-actions", "pending"),
        ("queued", "github-actions", "pending"),
        ("completed", "github-actions", "red"),
        ("queued", "something-else", "red"),
    ],
)
def test_a_rerun_is_not_a_failure(
    monkeypatch: pytest.MonkeyPatch, status: str, app: str, state: str
) -> None:
    """GitHub keeps the old failed "ci" while the failed jobs run again."""
    runs = [{"status": "completed"}, {"status": status, "app": {"slug": app}}]
    made = client(Script((200, [{"sha": COMMIT, "parents": []}])))
    monkeypatch.setattr(made, "main_sha", lambda: COMMIT)
    monkeypatch.setattr(made, "check_state", lambda _sha: "failure")
    monkeypatch.setattr(made, "_runs", lambda _sha: runs)
    assert made._main_history() == [(COMMIT, "", state)]


def test_a_green_main_stays_green(monkeypatch: pytest.MonkeyPatch) -> None:
    """Other jobs may still run beside a passed "ci"."""
    made = client(Script((200, [{"sha": COMMIT, "parents": []}])))
    monkeypatch.setattr(made, "main_sha", lambda: COMMIT)
    monkeypatch.setattr(made, "check_state", lambda _sha: "success")
    running = {"status": "queued", "app": {"slug": "github-actions"}}
    monkeypatch.setattr(made, "_runs", lambda _sha: [running])
    assert made._main_history() == [(COMMIT, "", "green")]


@pytest.mark.parametrize(
    ("runs", "ended"),
    [
        ([], ""),
        ([{"id": 3, "name": "test", "completed_at": "t3"}], ""),
        ([{"id": 2, "name": "ci", "completed_at": "t2"}, {"id": 1, "name": "ci"}], "t2"),
        ([{"id": 2, "name": "ci", "completed_at": None}, {"id": 1, "name": "ci"}], ""),
    ],
)
def test_ci_ended(runs: list[dict[str, Any]], ended: str) -> None:
    """The newest "ci" check counts, and only that one."""
    script = Script((200, {"total_count": len(runs), "check_runs": runs}))
    assert client(script).ci_ended(COMMIT) == ended


def test_branch_commit() -> None:
    """Where the branch points, or None."""
    assert client(Script((200, {"object": {"sha": COMMIT}}))).branch_commit(BRANCH) == COMMIT
    assert client(Script((404, None))).branch_commit(BRANCH) is None
    with pytest.raises(github_client.GitHubError):
        client(Script((500, None))).branch_commit(BRANCH)
