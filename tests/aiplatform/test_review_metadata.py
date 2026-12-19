"""Tests for GitHub.open_pr, pr_head, check_state and merge edge cases."""

import importlib.util
import sys
from pathlib import Path

import pytest

# Load the module under test
_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "github_client.py"
_SPEC = importlib.util.spec_from_file_location("github_client_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
ghc = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = ghc
_SPEC.loader.exec_module(ghc)

GitHub = ghc.GitHub
GitHubError = ghc.GitHubError
API_ROOT = ghc.API_ROOT
PAGE_SIZE = ghc.PAGE_SIZE
MAX_PAGES = ghc.MAX_PAGES


class FakeTransport:
    """A fake transport that pops the next (status, json) from a list and records each call."""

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


def test_open_pr_reuses_only_matching_base() -> None:
    """An open pull against another base must not be reused.

    When the second list entry targets main, the first entry
    (targeting develop) must not be reused.
    """
    gh, transport = _make_github(
        [
            (
                200,
                [
                    {"number": 1, "base": {"ref": "develop"}},
                    {"number": 2, "base": {"ref": "main"}},
                ],
            ),
        ]
    )
    # The first entry targets develop, not main. open_pr must not reuse it.
    # It should create a new PR instead.
    result = gh.open_pr("local/x", "T", "B")
    assert result == 42
    assert len(transport.calls) == 2


def test_check_state_total_count_exceeds_runs() -> None:
    """A completed green check must never win when total_count exceeds runs.

    When total_count exceeds the returned check_runs length,
    GitHubError must be raised or a non-success state returned.
    """
    gh, _transport = _make_github(
        [
            (
                200,
                {
                    "total_count": 5,
                    "check_runs": [
                        {"id": 1, "name": "ci", "status": "completed", "conclusion": "success"},
                    ],
                },
            ),
        ]
    )
    # total_count is 5 but only 1 check_run is returned.
    # This must raise GitHubError or return a non-success state.
    with pytest.raises(GitHubError):
        gh.check_state("a" * 40)


def test_merge_200_put_merged_false_raises() -> None:
    """A 200 PUT with merged False and an apparent sha must raise GitHubError."""
    gh, _transport = _make_github(
        [
            (
                200,
                {"sha": "b" * 40, "merged": False},
            ),
        ]
    )
    # merged=False on a 200 response must raise GitHubError.
    with pytest.raises(GitHubError):
        gh.merge(5, "a" * 40)


def test_pr_head_changed_files_above_3000_raises() -> None:
    """A PR with changed_files above 3000 must make pr_head raise GitHubError.

    pr_head must raise GitHubError before it can proceed.
    """
    gh, _transport = _make_github(
        [
            (
                200,
                {
                    "head": {"sha": "a" * 40},
                    "changed_files": 3001,
                },
            ),
        ]
    )
    # changed_files > 3000 must raise GitHubError.
    with pytest.raises(GitHubError):
        gh.pr_head(5)


def test_error_message_no_token() -> None:
    """Error messages must not contain the sentinel token."""
    gh, _transport = _make_github(
        [
            (404, {"message": "Not Found"}),
        ]
    )
    with pytest.raises(GitHubError) as exc_info:
        gh.open_pr("local/x", "T", "B")
    assert "tok" not in str(exc_info.value)


def test_error_message_no_response_body_details() -> None:
    """Error messages must not contain response-body details."""
    gh, _transport = _make_github(
        [
            (404, {"message": "Not Found", "documentation_url": "https://example.com"}),
        ]
    )
    with pytest.raises(GitHubError) as exc_info:
        gh.open_pr("local/x", "T", "B")
    assert "Not Found" not in str(exc_info.value)
    assert "example.com" not in str(exc_info.value)


def test_unrelated_exception_not_caught() -> None:
    """Never accept an unrelated exception."""

    def bad_transport(
        method: str, url: str, body: dict | None, headers: dict[str, str]
    ) -> tuple[int, dict]:
        raise ValueError("unrelated")

    gh = GitHub("owner/repo", "tok", bad_transport)
    with pytest.raises(ValueError, match="unrelated"):
        gh.open_pr("local/x", "T", "B")
