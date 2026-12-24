"""Tests for GitHub.failed_jobs."""

import importlib.util
import sys
from pathlib import Path

import pytest

# Load the module under test
_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "github_client.py"
sys.path.insert(0, str(_PATH.parent))
_SPEC = importlib.util.spec_from_file_location("github_client_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
ghc = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = ghc
_SPEC.loader.exec_module(ghc)

GitHub = ghc.GitHub
GitHubError = ghc.GitHubError


class FakeTransport:
    """A fake transport that pops the next (status, json) from a list."""

    def __init__(self, responses: list[tuple[int, dict | list]]) -> None:
        """Initialize with a list of (status, json) responses."""
        self.responses = list(responses)
        self.calls: list[tuple[str, str, dict | None, dict]] = []

    def __call__(
        self, method: str, url: str, body: dict | None, headers: dict[str, str]
    ) -> tuple[int, dict | list]:
        """Record the call and pop the next response."""
        self.calls.append((method, url, body, headers))
        status, json_data = self.responses.pop(0)
        return status, json_data


def _make_github(responses: list[tuple[int, dict | list]]) -> tuple[GitHub, FakeTransport]:
    """Create a GitHub client with a fake transport."""
    transport = FakeTransport(responses)
    gh = GitHub("owner/repo", "tok", transport)
    return gh, transport


def _make_run(
    name: str,
    conclusion: str | None = "failure",
    status: str = "completed",
    head_sha: str = "a" * 40,
    app_slug: str = "github-actions",
) -> dict:
    """Create a check run dict."""
    return {
        "name": name,
        "conclusion": conclusion,
        "status": status,
        "head_sha": head_sha,
        "app": {"slug": app_slug},
    }


def test_test_and_ci_failed_lint_succeeded_motion_skipped_x_neutral() -> None:
    """Test and ci failed, lint succeeded, motion skipped, x neutral: [test]."""
    sha = "a" * 40
    gh, transport = _make_github(
        [
            (
                200,
                {
                    "check_runs": [
                        _make_run("test", "failure"),
                        _make_run("ci", "failure"),
                        _make_run("lint", "success"),
                        _make_run("motion", "skipped"),
                        _make_run("x", "neutral"),
                    ],
                    "total_count": 5,
                },
            ),
        ]
    )
    result = gh.failed_jobs(sha)
    assert result == ["test"]
    assert len(transport.calls) == 1


def test_cancelled_timed_out_none_count_as_failed() -> None:
    """Cancelled, timed_out and None on a completed run count as failed."""
    sha = "a" * 40
    gh, _transport = _make_github(
        [
            (
                200,
                {
                    "check_runs": [
                        _make_run("a", "cancelled"),
                        _make_run("b", "timed_out"),
                        _make_run("c", None),
                        _make_run("d", "failure", status="in_progress"),
                    ],
                    "total_count": 4,
                },
            ),
        ]
    )
    result = gh.failed_jobs(sha)
    assert result == ["a", "b", "c"]


def test_dependency_audit_failed_with_test() -> None:
    """Dependency audit failed beside test: [test]."""
    sha = "a" * 40
    gh, _transport = _make_github(
        [
            (
                200,
                {
                    "check_runs": [
                        _make_run("test", "failure"),
                        _make_run("dependency audit", "failure"),
                    ],
                    "total_count": 2,
                },
            ),
        ]
    )
    result = gh.failed_jobs(sha)
    assert result == ["test"]


def test_only_dependency_audit_failed() -> None:
    """Only dependency audit failed: []."""
    sha = "a" * 40
    gh, _transport = _make_github(
        [
            (
                200,
                {
                    "check_runs": [
                        _make_run("dependency audit", "failure"),
                    ],
                    "total_count": 1,
                },
            ),
        ]
    )
    result = gh.failed_jobs(sha)
    assert result == []


def test_another_app_or_head_sha_left_out() -> None:
    """Another app, or another head_sha: left out."""
    sha = "a" * 40
    gh, _transport = _make_github(
        [
            (
                200,
                {
                    "check_runs": [
                        _make_run("test", "failure", app_slug="github-actions"),
                        _make_run("test", "failure", app_slug="other-app"),
                        _make_run("test", "failure", head_sha="b" * 40),
                    ],
                    "total_count": 3,
                },
            ),
        ]
    )
    result = gh.failed_jobs(sha)
    assert result == ["test"]


def test_two_runs_one_name_named_once() -> None:
    """Two runs with one name: named once. Order: sorted."""
    sha = "a" * 40
    gh, _transport = _make_github(
        [
            (
                200,
                {
                    "check_runs": [
                        _make_run("z", "failure"),
                        _make_run("a", "failure"),
                        _make_run("z", "failure"),
                    ],
                    "total_count": 3,
                },
            ),
        ]
    )
    result = gh.failed_jobs(sha)
    assert result == ["a", "z"]


def test_invalid_name_becomes_other() -> None:
    """A name with a backtick, a line break, 61 chars or None: other."""
    sha = "a" * 40
    gh, _transport = _make_github(
        [
            (
                200,
                {
                    "check_runs": [
                        _make_run("name with `backtick`", "failure"),
                        _make_run("name\nwith\nlinebreak", "failure"),
                        _make_run("a" * 61, "failure"),
                        _make_run(None, "failure"),
                    ],
                    "total_count": 4,
                },
            ),
        ]
    )
    result = gh.failed_jobs(sha)
    assert result == ["other"]


def test_list_reply_raises() -> None:
    """A list reply raises."""
    sha = "a" * 40
    gh, _transport = _make_github(
        [
            (200, []),
        ]
    )
    with pytest.raises(GitHubError, match="invalid GitHub response"):
        gh.failed_jobs(sha)


def test_check_runs_missing_raises() -> None:
    """check_runs missing raises."""
    sha = "a" * 40
    gh, _transport = _make_github(
        [
            (200, {"total_count": 0}),
        ]
    )
    with pytest.raises(GitHubError, match="incomplete check runs"):
        gh.failed_jobs(sha)


def test_check_runs_holding_string_raises() -> None:
    """One entry that is not an object raises, so it never reads as no failure."""
    gh, _transport = _make_github([(200, {"check_runs": ["test"], "total_count": 1})])
    with pytest.raises(GitHubError, match="incomplete check runs"):
        gh.failed_jobs("a" * 40)


def test_check_runs_being_a_string_raises() -> None:
    """check_runs being a string raises."""
    sha = "a" * 40
    gh, _transport = _make_github(
        [
            (200, {"check_runs": "not a list", "total_count": 0}),
        ]
    )
    with pytest.raises(GitHubError, match="incomplete check runs"):
        gh.failed_jobs(sha)


def test_total_count_2_with_one_run_raises() -> None:
    """total_count 2 with one run raises."""
    sha = "a" * 40
    gh, _transport = _make_github(
        [
            (
                200,
                {
                    "check_runs": [_make_run("test", "failure")],
                    "total_count": 2,
                },
            ),
        ]
    )
    with pytest.raises(GitHubError, match="incomplete check runs"):
        gh.failed_jobs(sha)


def test_total_count_true_with_one_run_raises() -> None:
    """total_count True with one run raises."""
    sha = "a" * 40
    gh, _transport = _make_github(
        [
            (
                200,
                {
                    "check_runs": [_make_run("test", "failure")],
                    "total_count": True,
                },
            ),
        ]
    )
    with pytest.raises(GitHubError, match="incomplete check runs"):
        gh.failed_jobs(sha)


def test_404_raises() -> None:
    """A 404 raises."""
    sha = "a" * 40
    gh, _transport = _make_github(
        [
            (404, {"message": "Not Found"}),
        ]
    )
    with pytest.raises(GitHubError):
        gh.failed_jobs(sha)


def test_short_sha_no_call() -> None:
    """A short sha (no call)."""
    gh, transport = _make_github([])
    with pytest.raises(GitHubError, match="invalid commit id"):
        gh.failed_jobs("abcdef")
    assert len(transport.calls) == 0
