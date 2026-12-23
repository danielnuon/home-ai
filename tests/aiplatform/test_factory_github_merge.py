"""Tests for GitHub.check_state, GitHub.merge, and GitHub.main_sha."""

import importlib.util
import sys
from pathlib import Path

import pytest

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "github_client.py"
sys.path.insert(0, str(_PATH.parent))
_SPEC = importlib.util.spec_from_file_location("github_client_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
ghc = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = ghc
_SPEC.loader.exec_module(ghc)

GitHub = ghc.GitHub
GitHubError = ghc.GitHubError
API_ROOT = ghc.API_ROOT


class FakeTransport:
    """A transport that pops the next (status, json) from a list and records each call."""

    def __init__(self, responses: list[tuple[int, dict]]) -> None:
        """Initialize with a list of (status, data) responses.

        Args:
            responses: The list of responses to return in order.
        """
        self.responses = list(responses)
        self.calls: list[tuple[str, str, dict | None, dict]] = []

    def __call__(self, method: str, url: str, body: dict | None, headers: dict) -> tuple[int, dict]:
        """Record the call and return the next response.

        Args:
            method: HTTP method.
            url: Request URL.
            body: JSON body or None.
            headers: Request headers.

        Returns:
            The next (status, data) tuple from the responses list.
        """
        self.calls.append((method, url, body, headers))
        status, data = self.responses.pop(0)
        return status, data


def make_client(responses: list[tuple[int, dict]]) -> GitHub:
    """Create a GitHub client with a FakeTransport.

    Args:
        responses: The list of (status, data) responses.

    Returns:
        A configured GitHub instance.
    """
    # Shape normal check fixtures like the Actions API. Incomplete pages,
    # other apps and mismatched heads have dedicated refusal tests.
    for _, page in responses:
        if "check_runs" in page:
            page["total_count"] = len(page["check_runs"])
            for row in page["check_runs"]:
                row["head_sha"] = "s"
                row["app"] = {"slug": "github-actions"}
    return GitHub("owner/repo", "fake-token", FakeTransport(responses))


# --- check_state tests ---


def test_check_state_sends_correct_request() -> None:
    """check_state('s') sends GET .../commits/s/check-runs?check_name=ci&per_page=100."""
    client = make_client([(200, {"check_runs": []})])
    client.check_state("s")
    transport = client.transport
    assert len(transport.calls) == 1
    method, url, body, _headers = transport.calls[0]
    assert method == "GET"
    assert url == f"{API_ROOT}/repos/owner/repo/commits/s/check-runs?check_name=ci&per_page=100"
    assert body is None


def test_check_state_no_runs_returns_missing() -> None:
    """No runs gives 'missing'."""
    client = make_client([(200, {"check_runs": []})])
    assert client.check_state("s") == "missing"


def test_check_state_ignores_other_names() -> None:
    """Runs named other than 'ci' are ignored."""
    client = make_client(
        [
            (
                200,
                {
                    "check_runs": [
                        {"name": "lint", "id": 1, "status": "completed", "conclusion": "success"}
                    ]
                },
            )
        ]
    )
    assert client.check_state("s") == "missing"


def test_check_state_two_ci_runs_success_then_failure() -> None:
    """Two ci runs: id 1 completed/failure and id 2 completed/success gives 'success'."""
    client = make_client(
        [
            (
                200,
                {
                    "check_runs": [
                        {"id": 1, "name": "ci", "status": "completed", "conclusion": "failure"},
                        {"id": 2, "name": "ci", "status": "completed", "conclusion": "success"},
                    ]
                },
            )
        ]
    )
    assert client.check_state("s") == "success"


def test_check_state_two_ci_runs_reversed() -> None:
    """Reversed ids give 'failure'."""
    client = make_client(
        [
            (
                200,
                {
                    "check_runs": [
                        {"id": 1, "name": "ci", "status": "completed", "conclusion": "success"},
                        {"id": 2, "name": "ci", "status": "completed", "conclusion": "failure"},
                    ]
                },
            )
        ]
    )
    assert client.check_state("s") == "failure"


def test_check_state_in_progress_returns_pending() -> None:
    """Status in_progress gives 'pending'."""
    client = make_client(
        [
            (
                200,
                {
                    "check_runs": [
                        {"id": 1, "name": "ci", "status": "in_progress", "conclusion": None},
                    ]
                },
            )
        ]
    )
    assert client.check_state("s") == "pending"


def test_check_state_skipped_returns_failure() -> None:
    """Conclusion skipped gives 'failure'."""
    client = make_client(
        [
            (
                200,
                {
                    "check_runs": [
                        {"id": 1, "name": "ci", "status": "completed", "conclusion": "skipped"},
                    ]
                },
            )
        ]
    )
    assert client.check_state("s") == "failure"


def test_check_state_neutral_returns_failure() -> None:
    """Conclusion neutral gives 'failure'."""
    client = make_client(
        [
            (
                200,
                {
                    "check_runs": [
                        {"id": 1, "name": "ci", "status": "completed", "conclusion": "neutral"},
                    ]
                },
            )
        ]
    )
    assert client.check_state("s") == "failure"


def test_check_state_cancelled_returns_failure() -> None:
    """Conclusion cancelled gives 'failure'."""
    client = make_client(
        [
            (
                200,
                {
                    "check_runs": [
                        {"id": 1, "name": "ci", "status": "completed", "conclusion": "cancelled"},
                    ]
                },
            )
        ]
    )
    assert client.check_state("s") == "failure"


def test_check_state_timed_out_returns_failure() -> None:
    """Conclusion timed_out gives 'failure'."""
    client = make_client(
        [
            (
                200,
                {
                    "check_runs": [
                        {"id": 1, "name": "ci", "status": "completed", "conclusion": "timed_out"},
                    ]
                },
            )
        ]
    )
    assert client.check_state("s") == "failure"


# --- merge tests ---


def test_merge_sends_correct_request() -> None:
    """merge(9, 'c'*40) sends PUT .../pulls/9/merge with sha and merge_method squash."""
    sha = "c" * 40
    client = make_client([(200, {"sha": "d" * 40, "merged": True})])
    result = client._put_merge(9, sha)
    transport = client.transport
    assert len(transport.calls) == 1
    method, url, body, _headers = transport.calls[0]
    assert method == "PUT"
    assert url == f"{API_ROOT}/repos/owner/repo/pulls/9/merge"
    assert body == {"sha": sha, "merge_method": "squash"}
    assert result == "d" * 40


def test_merge_409_raises_github_error() -> None:
    """Merge answered 409 raises GitHubError with status 409."""
    client = make_client([(409, {})])
    with pytest.raises(GitHubError) as exc_info:
        client._put_merge(9, "c" * 40)
    assert exc_info.value.status == 409


def test_merge_405_raises_github_error() -> None:
    """Merge answered 405 raises GitHubError with status 405."""
    client = make_client([(405, {})])
    with pytest.raises(GitHubError) as exc_info:
        client._put_merge(9, "c" * 40)
    assert exc_info.value.status == 405


# --- main_sha tests ---


def test_main_sha_sends_correct_request() -> None:
    """main_sha() sends GET .../git/ref/heads/main and returns object.sha."""
    expected_sha = "a" * 40
    client = make_client([(200, {"object": {"sha": expected_sha, "type": "commit"}})])
    result = client.main_sha()
    transport = client.transport
    assert len(transport.calls) == 1
    method, url, body, _headers = transport.calls[0]
    assert method == "GET"
    assert url == f"{API_ROOT}/repos/owner/repo/git/ref/heads/main"
    assert body is None
    assert result == expected_sha
