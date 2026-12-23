"""Tests for GitHub.open_pr, pr_head, check_state and merge edge cases."""

import pytest

from tests.aiplatform.test_factory_github_pr import GitHub, GitHubError, _make_github


def test_open_pr_reuses_only_matching_base() -> None:
    """The matching PR may follow another PR against a different base."""
    gh, transport = _make_github(
        [(200, [{"number": 1, "base": {"ref": "develop"}}, {"number": 2, "base": {"ref": "main"}}])]
    )
    assert gh.open_pr("local/x", "T", "B") == 2
    assert len(transport.calls) == 1


def test_wrong_base_only_opens_new_pr() -> None:
    """Only an unrelated PR exists, so create the requested PR against main."""
    gh, transport = _make_github(
        [(200, [{"number": 1, "base": {"ref": "develop"}}]), (201, {"number": 42})]
    )
    assert gh.open_pr("local/x", "T", "B") == 42
    assert len(transport.calls) == 2
    assert transport.calls[1][2]["base"] == "main"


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
        gh._put_merge(5, "a" * 40)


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
