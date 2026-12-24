"""Tests for GitHub._main_history and main_watch.response integration."""

import importlib
import sys
from pathlib import Path

import pytest

BASE = "a" * 40
HEAD = "b" * 40

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
ig = importlib.import_module("integrator")
ghc = importlib.import_module("github_client")
mw = importlib.import_module("main_watch")


class Remote:
    """In-memory fake transport for GitHub API calls."""

    def __init__(self) -> None:
        """Initialize the fake transport with default values."""
        self.calls: list[tuple[str, str, dict | None]] = []
        self.main_sha_val: str = BASE
        self.commits: list[dict] = []
        self.check_runs: dict[str, dict] = {}

    def __call__(self, method: str, url: str, body: dict | None, headers: dict) -> tuple[int, dict]:
        """Handle the call and return (200, data)."""
        self.calls.append((method, url, body))
        if method == "GET" and url.endswith("/git/ref/heads/main"):
            return (200, {"object": {"sha": self.main_sha_val}})
        if method == "GET" and "/commits?sha=" in url and "&per_page=30" in url:
            return (200, self.commits)
        if method == "GET" and "/check-runs" in url:
            # Extract sha from URL: /repos/owner/repo/commits/<sha>/check-runs
            parts = url.split("/commits/")
            sha = parts[1].split("/check-runs")[0]
            run = self.check_runs.get(sha)
            if run is None:
                return (200, {"check_runs": [], "total_count": 0})
            return (200, {"check_runs": [run], "total_count": 1})
        raise RuntimeError(f"Unexpected call: {method} {url}")


def client(remote: Remote) -> ig.GitHub:
    """Return a GitHub instance with the remote transport."""
    return ig.GitHub("org/repo", "synthetic", remote)


def _make_run(status: str, conclusion: str | None, head_sha: str) -> dict:
    """Create a check run dict."""
    return {
        "id": 1,
        "name": "ci",
        "status": status,
        "conclusion": conclusion,
        "head_sha": head_sha,
        "app": {"slug": "github-actions"},
    }


def _make_commit(sha: str, parents: list[dict] | None = None) -> dict:
    """Create a commit dict."""
    commit: dict = {"sha": sha}
    if parents is not None:
        commit["parents"] = parents
    return commit


# --- Head green: one row, exactly one check-runs request ---


def test_head_green() -> None:
    """One green commit returns one row and one check-runs request."""
    sha = "a" * 40
    remote = Remote()
    remote.commits = [_make_commit(sha, [_make_commit("f" * 40)])]
    remote.check_runs[sha] = _make_run("completed", "success", sha)
    gh = client(remote)
    result = gh._main_history()
    assert len(result) == 1
    assert result[0] == (sha, "f" * 40, "green")
    # One main_sha call + one commits call + one check-runs call
    assert len(remote.calls) == 3


# --- Red, red, green, green: three rows, newest first, with the right parents ---


def test_red_red_green() -> None:
    """Two reds then green: three rows, stops at first green."""
    s1 = "a" * 40
    s2 = "b" * 40
    s3 = "c" * 40
    s4 = "d" * 40
    remote = Remote()
    remote.commits = [
        _make_commit(s1, [_make_commit(s2)]),
        _make_commit(s2, [_make_commit(s3)]),
        _make_commit(s3, [_make_commit(s4)]),
        _make_commit(s4, []),
    ]
    remote.check_runs[s1] = _make_run("completed", "failure", s1)
    remote.check_runs[s2] = _make_run("completed", "failure", s2)
    remote.check_runs[s3] = _make_run("completed", "success", s3)
    remote.check_runs[s4] = _make_run("completed", "success", s4)
    gh = client(remote)
    result = gh._main_history()
    assert len(result) == 3
    assert result[0] == (s1, s2, "red")
    assert result[1] == (s2, s3, "red")
    assert result[2] == (s3, s4, "green")


# --- A run in progress and a commit without runs are both "pending" ---


def test_pending_run() -> None:
    """A run in progress maps to pending."""
    sha = "a" * 40
    remote = Remote()
    remote.commits = [_make_commit(sha, [_make_commit("f" * 40)])]
    remote.check_runs[sha] = _make_run("in_progress", None, sha)
    gh = client(remote)
    result = gh._main_history()
    assert result[0] == (sha, "f" * 40, "pending")


def test_missing_run() -> None:
    """A commit without runs maps to pending."""
    sha = "a" * 40
    remote = Remote()
    remote.commits = [_make_commit(sha, [_make_commit("f" * 40)])]
    # No entry in check_runs
    gh = client(remote)
    result = gh._main_history()
    assert result[0] == (sha, "f" * 40, "pending")


# --- The root commit has parent "" ---


def test_root_commit() -> None:
    """A commit with no parents has parent empty string."""
    sha = "a" * 40
    remote = Remote()
    remote.commits = [_make_commit(sha, [])]
    remote.check_runs[sha] = _make_run("completed", "success", sha)
    gh = client(remote)
    result = gh._main_history()
    assert result[0] == (sha, "", "green")


# --- A break in the parent line ends the list with that entry ---


def test_break_in_parent_line() -> None:
    """When a parent does not match the next commit sha, stop with that entry."""
    s1 = "a" * 40
    s2 = "b" * 40
    s3 = "c" * 40
    remote = Remote()
    # s1 parent=s2 matches data[1], but s2 parent=e != data[2].sha=s3
    remote.commits = [
        _make_commit(s1, [_make_commit(s2)]),
        _make_commit(s2, [_make_commit("e" * 40)]),
        _make_commit(s3, [_make_commit("f" * 40)]),
    ]
    remote.check_runs[s1] = _make_run("completed", "failure", s1)
    remote.check_runs[s2] = _make_run("completed", "failure", s2)
    remote.check_runs[s3] = _make_run("completed", "failure", s3)
    gh = client(remote)
    result = gh._main_history()
    assert result == [(s1, s2, "red"), (s2, "e" * 40, "red")]


def test_a_break_right_after_main_still_lists_main() -> None:
    """Main's own commit is listed even when the next entry is not its parent."""
    remote = Remote()
    remote.commits = [_make_commit(BASE, [_make_commit("e" * 40)]), _make_commit(HEAD, [])]
    remote.check_runs[BASE] = _make_run("completed", "failure", BASE)
    assert client(remote)._main_history() == [(BASE, "e" * 40, "red")]


def test_a_merge_commit_follows_its_first_parent() -> None:
    """A commit with two parents is read by its first one."""
    remote = Remote()
    parents = [_make_commit(HEAD), _make_commit("e" * 40)]
    remote.commits = [_make_commit(BASE, parents), _make_commit(HEAD, [])]
    remote.check_runs[BASE] = _make_run("completed", "failure", BASE)
    remote.check_runs[HEAD] = _make_run("completed", "success", HEAD)
    assert client(remote)._main_history() == [(BASE, HEAD, "red"), (HEAD, "", "green")]


# --- Refused: a reply that is a dict ---


def test_refused_dict() -> None:
    """A dict reply for commits raises GitHubError."""
    remote = Remote()
    remote.commits = {"not": "a list"}
    gh = client(remote)
    with pytest.raises(ghc.GitHubError) as exc_info:
        gh._main_history()
    assert exc_info.value.status == 200
    assert "invalid" in str(exc_info.value)


# --- Refused: an empty list ---


def test_refused_empty_list() -> None:
    """An empty list raises GitHubError."""
    remote = Remote()
    remote.commits = []
    gh = client(remote)
    with pytest.raises(ghc.GitHubError) as exc_info:
        gh._main_history()
    assert exc_info.value.status == 200
    assert "invalid commit list" in str(exc_info.value)


# --- Refused: 31 entries ---


def test_refused_31_entries() -> None:
    """A list of 31 entries raises GitHubError."""
    remote = Remote()
    remote.commits = [_make_commit(f"{i:040d}") for i in range(31)]
    gh = client(remote)
    with pytest.raises(ghc.GitHubError) as exc_info:
        gh._main_history()
    assert exc_info.value.status == 200
    assert "invalid commit list" in str(exc_info.value)


# --- Refused: an entry without sha ---


def test_refused_no_sha() -> None:
    """An entry without sha raises GitHubError."""
    remote = Remote()
    remote.commits = [{"parents": []}]
    gh = client(remote)
    with pytest.raises(ghc.GitHubError) as exc_info:
        gh._main_history()
    assert exc_info.value.status == 200
    assert "invalid commit id" in str(exc_info.value)


# --- Refused: a short sha ---


def test_refused_short_sha() -> None:
    """A short sha raises GitHubError."""
    remote = Remote()
    remote.commits = [_make_commit("abc123", [])]
    gh = client(remote)
    with pytest.raises(ghc.GitHubError) as exc_info:
        gh._main_history()
    assert exc_info.value.status == 200
    assert "invalid commit id" in str(exc_info.value)


# --- Refused: parents missing ---


def test_refused_no_parents() -> None:
    """An entry without parents key raises GitHubError."""
    remote = Remote()
    remote.commits = [{"sha": "a" * 40}]
    gh = client(remote)
    with pytest.raises(ghc.GitHubError) as exc_info:
        gh._main_history()
    assert exc_info.value.status == 200
    assert "invalid commit list" in str(exc_info.value)


# --- Refused: another first commit than main's ---


def test_refused_first_commit_mismatch() -> None:
    """First commit sha differs from main_sha raises GitHubError."""
    remote = Remote()
    remote.main_sha_val = "a" * 40
    remote.commits = [_make_commit("b" * 40, [])]
    gh = client(remote)
    with pytest.raises(ghc.GitHubError) as exc_info:
        gh._main_history()
    assert exc_info.value.status == 200
    assert "main changed while reading" in str(exc_info.value)


# --- main_watch.response integration ---


def test_response_integration() -> None:
    """main_watch.response works on the red, red, green case."""
    s1 = "a" * 40
    s2 = "b" * 40
    s3 = "c" * 40
    s4 = "d" * 40
    remote = Remote()
    remote.commits = [
        _make_commit(s1, [_make_commit(s2)]),
        _make_commit(s2, [_make_commit(s3)]),
        _make_commit(s3, [_make_commit(s4)]),
    ]
    remote.check_runs[s1] = _make_run("completed", "failure", s1)
    remote.check_runs[s2] = _make_run("completed", "failure", s2)
    remote.check_runs[s3] = _make_run("completed", "success", s3)
    gh = client(remote)
    history = gh._main_history()
    assert mw.response(history, s1, {s1, s2}) == ("propose", (s1, s2))
    assert mw.response(history, s1, {s4}) == ("pause", ())
