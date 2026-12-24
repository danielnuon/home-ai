"""Tests for GitHub.rerun_failed."""

import importlib.util
import sys
from pathlib import Path
from typing import Any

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
    name: str = "test",
    conclusion: str | None = "failure",
    status: str = "completed",
    head_sha: str = "a" * 40,
    app_slug: str = "github-actions",
    **kwargs: Any,
) -> dict:
    """Create a check run dict."""
    run: dict = {
        "name": name,
        "conclusion": conclusion,
        "status": status,
        "head_sha": head_sha,
        "app": {"slug": app_slug},
    }
    run.update(kwargs)
    return run


def test_two_failed_jobs_of_run_7_and_one_of_run_12() -> None:
    """Two failed jobs of run 7 and one of run 12: exactly one POST for 7.

    Then one for 12, and one GET.

    """
    sha = "a" * 40
    gh, transport = _make_github(
        [
            (
                200,
                {
                    "check_runs": [
                        _make_run(
                            "job-a",
                            "failure",
                            details_url="https://github.com/owner/repo/actions/runs/7/job/100",
                        ),
                        _make_run(
                            "job-b",
                            "failure",
                            details_url="https://github.com/owner/repo/actions/runs/7/job/101",
                        ),
                        _make_run(
                            "job-c",
                            "failure",
                            details_url="https://github.com/owner/repo/actions/runs/12/job/200",
                        ),
                    ],
                    "total_count": 3,
                },
            ),
            (201, {}),
            (201, {}),
        ]
    )
    gh.rerun_failed(sha)
    assert len(transport.calls) == 3
    # First call is GET
    assert transport.calls[0][0] == "GET"
    # Then POST for run 7, then POST for run 12
    assert transport.calls[1][0] == "POST"
    assert "actions/runs/7/rerun-failed-jobs" in transport.calls[1][1]
    assert transport.calls[2][0] == "POST"
    assert "actions/runs/12/rerun-failed-jobs" in transport.calls[2][1]


def test_run_in_progress_success_other_app_other_sha_left_out() -> None:
    """A run in progress, a success, another app and another head_sha are left out."""
    sha = "a" * 40
    gh, transport = _make_github(
        [
            (
                200,
                {
                    "check_runs": [
                        _make_run(
                            "in-progress",
                            "failure",
                            status="in_progress",
                            details_url="https://github.com/owner/repo/actions/runs/7/job/100",
                        ),
                        _make_run(
                            "success",
                            "success",
                            details_url="https://github.com/owner/repo/actions/runs/7/job/101",
                        ),
                        _make_run(
                            "other-app",
                            "failure",
                            app_slug="other-app",
                            details_url="https://github.com/owner/repo/actions/runs/7/job/102",
                        ),
                        _make_run(
                            "other-sha",
                            "failure",
                            head_sha="b" * 40,
                            details_url="https://github.com/owner/repo/actions/runs/7/job/103",
                        ),
                    ],
                    "total_count": 4,
                },
            ),
        ]
    )
    with pytest.raises(GitHubError, match="no failed run"):
        gh.rerun_failed(sha)
    # Only the GET call, no POST
    assert len(transport.calls) == 1
    assert transport.calls[0][0] == "GET"


def test_no_failed_run_only_excluded() -> None:
    """When only excluded runs exist: 'no failed run' and no POST."""
    sha = "a" * 40
    gh, transport = _make_github(
        [
            (
                200,
                {
                    "check_runs": [
                        _make_run(
                            "skipped",
                            "skipped",
                            details_url="https://github.com/owner/repo/actions/runs/7/job/100",
                        ),
                        _make_run(
                            "neutral",
                            "neutral",
                            details_url="https://github.com/owner/repo/actions/runs/7/job/101",
                        ),
                    ],
                    "total_count": 2,
                },
            ),
        ]
    )
    with pytest.raises(GitHubError, match="no failed run"):
        gh.rerun_failed(sha)
    assert len(transport.calls) == 1


def test_details_url_missing() -> None:
    """details_url missing raises GitHubError."""
    sha = "a" * 40
    gh, transport = _make_github(
        [
            (
                200,
                {
                    "check_runs": [
                        _make_run("no-url", "failure"),
                    ],
                    "total_count": 1,
                },
            ),
        ]
    )
    with pytest.raises(GitHubError, match="invalid check run link"):
        gh.rerun_failed(sha)
    assert len(transport.calls) == 1


def test_details_url_none() -> None:
    """details_url None raises GitHubError."""
    sha = "a" * 40
    gh, transport = _make_github(
        [
            (
                200,
                {
                    "check_runs": [
                        _make_run("null-url", "failure", details_url=None),
                    ],
                    "total_count": 1,
                },
            ),
        ]
    )
    with pytest.raises(GitHubError, match="invalid check run link"):
        gh.rerun_failed(sha)
    assert len(transport.calls) == 1


def test_details_url_other_repository() -> None:
    """details_url of another repository raises GitHubError."""
    sha = "a" * 40
    gh, transport = _make_github(
        [
            (
                200,
                {
                    "check_runs": [
                        _make_run(
                            "other-repo",
                            "failure",
                            details_url="https://github.com/other/repo/actions/runs/7/job/100",
                        ),
                    ],
                    "total_count": 1,
                },
            ),
        ]
    )
    with pytest.raises(GitHubError, match="invalid check run link"):
        gh.rerun_failed(sha)
    assert len(transport.calls) == 1


def test_details_url_http() -> None:
    """details_url with 'http:' raises GitHubError."""
    sha = "a" * 40
    gh, transport = _make_github(
        [
            (
                200,
                {
                    "check_runs": [
                        _make_run(
                            "http",
                            "failure",
                            details_url="http://github.com/owner/repo/actions/runs/7/job/100",
                        ),
                    ],
                    "total_count": 1,
                },
            ),
        ]
    )
    with pytest.raises(GitHubError, match="invalid check run link"):
        gh.rerun_failed(sha)
    assert len(transport.calls) == 1


def test_details_url_dotdot() -> None:
    """details_url with '/../' raises GitHubError."""
    sha = "a" * 40
    gh, transport = _make_github(
        [
            (
                200,
                {
                    "check_runs": [
                        _make_run(
                            "dotdot",
                            "failure",
                            details_url="https://github.com/owner/repo/actions/runs/../7/job/100",
                        ),
                    ],
                    "total_count": 1,
                },
            ),
        ]
    )
    with pytest.raises(GitHubError, match="invalid check run link"):
        gh.rerun_failed(sha)
    assert len(transport.calls) == 1


def test_details_url_query() -> None:
    """details_url with a query raises GitHubError."""
    sha = "a" * 40
    gh, transport = _make_github(
        [
            (
                200,
                {
                    "check_runs": [
                        _make_run(
                            "query",
                            "failure",
                            details_url="https://github.com/owner/repo/actions/runs/7/job/100?foo=bar",
                        ),
                    ],
                    "total_count": 1,
                },
            ),
        ]
    )
    with pytest.raises(GitHubError, match="invalid check run link"):
        gh.rerun_failed(sha)
    assert len(transport.calls) == 1


def test_details_url_line_break() -> None:
    """details_url with a line break at the end raises GitHubError."""
    sha = "a" * 40
    gh, transport = _make_github(
        [
            (
                200,
                {
                    "check_runs": [
                        _make_run(
                            "newline",
                            "failure",
                            details_url="https://github.com/owner/repo/actions/runs/7/job/100\n",
                        ),
                    ],
                    "total_count": 1,
                },
            ),
        ]
    )
    with pytest.raises(GitHubError, match="invalid check run link"):
        gh.rerun_failed(sha)
    assert len(transport.calls) == 1


def test_403_on_post_raises() -> None:
    """A 403 on the POST raises GitHubError with status 403, and the token is not in its text."""
    sha = "a" * 40
    gh, _transport = _make_github(
        [
            (
                200,
                {
                    "check_runs": [
                        _make_run(
                            "job-a",
                            "failure",
                            details_url="https://github.com/owner/repo/actions/runs/7/job/100",
                        ),
                    ],
                    "total_count": 1,
                },
            ),
            (403, {"message": "Forbidden"}),
        ]
    )
    with pytest.raises(GitHubError) as exc_info:
        gh.rerun_failed(sha)
    err = exc_info.value
    assert err.status == 403
    assert "tok" not in str(err)


def test_short_sha_no_request() -> None:
    """A short sha: GitHubError as _sha raises, and no request at all."""
    gh, transport = _make_github([])
    with pytest.raises(GitHubError, match="invalid commit id"):
        gh.rerun_failed("abcdef")
    assert len(transport.calls) == 0
