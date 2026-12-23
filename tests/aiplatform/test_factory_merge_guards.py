"""Check the correspondence between an approved branch, its PR, files and required check."""

from typing import Any

import pytest

from tests.aiplatform.test_factory_github_pr import GitHubError, _make_github

_SHA = "a" * 40
_BRANCH = "local/abc"


def _pull(files: int = 1) -> dict[str, Any]:
    """A non-draft open PR for this repository."""
    return {
        "number": 7,
        "base": {"ref": "main", "repo": {"full_name": "owner/repo"}},
        "head": {"ref": _BRANCH, "sha": _SHA, "repo": {"full_name": "Owner/Repo"}},
        "changed_files": files,
        "state": "open",
        "draft": False,
    }


def test_complete_rename_inventory_includes_original_path() -> None:
    """Both rename paths must be checked although they are one changed file."""
    gh, log = _make_github(
        [
            (200, [_pull()]),
            (200, _pull()),
            (200, [{"status": "renamed", "filename": "new", "previous_filename": "old"}]),
        ]
    )
    number = gh.open_pr(_BRANCH, "title", "body")
    assert gh.pr_head(number) == _SHA
    assert gh.pr_files(number) == ["new", "old"]
    assert [c[0] for c in log.calls] == ["GET", "GET", "GET"]


@pytest.mark.parametrize(
    "location, field, value",
    [
        ("base", "ref", "release"),
        ("base", "repo", {"full_name": "other/repo"}),
        ("head", "repo", {"full_name": "other/repo"}),
        ("head", "ref", "local/changed"),
        ("head", "sha", "short"),
        ("", "state", "closed"),
        ("", "draft", True),
        ("", "changed_files", 0),
        ("", "changed_files", True),
        ("", "changed_files", 3001),
    ],
)
def test_mismatched_target_cannot_proceed(location: str, field: str, value: object) -> None:
    """A redirect, retarget, draft or invalid inventory must fail before listing files."""
    pull = _pull()
    (pull[location] if location else pull)[field] = value
    gh, log = _make_github([(200, []), (201, {"number": 7}), (200, pull)])
    number = gh.open_pr(_BRANCH, "title", "body")
    with pytest.raises(GitHubError):
        gh.pr_head(number)
    assert [c[0] for c in log.calls] == ["GET", "POST", "GET"]


@pytest.mark.parametrize(
    "files",
    [
        [],
        [{"filename": "one"}],
        [{"filename": "one"}] * 2,
        [{"filename": "one"}, {"filename": "two", "status": "renamed"}],
        [{"filename": "one"}, {"filename": "two", "previous_filename": ""}],
        [{"filename": "one"}, {"filename": "/absolute"}],
        [{"filename": "one"}, {"filename": "a/../b"}],
        [{"filename": "one"}, {"filename": True}],
        [{"filename": "one"}, None],
    ],
)
def test_bad_pagination_or_path_cannot_hide_a_file(files: list) -> None:
    """The count comes from the PR and each changed file must appear exactly once."""
    gh, _ = _make_github([(200, _pull(2)), (200, files)])
    assert gh.pr_head(7) == _SHA
    with pytest.raises(GitHubError):
        gh.pr_files(7)


@pytest.mark.parametrize("value", [True, 0, -1, "7", "../7"])
def test_invalid_number_refused_before_request(value: object) -> None:
    """Do not interpolate a non-number into an API path."""
    gh, log = _make_github([])
    with pytest.raises(GitHubError):
        gh.pr_head(value)
    assert not log.calls


def _success() -> dict[str, Any]:
    """A named check on the exact head from GitHub Actions."""
    return {
        "name": "ci",
        "status": "completed",
        "conclusion": "success",
        "id": 15,
        "head_sha": _SHA,
        "app": {"slug": "github-actions"},
    }


@pytest.mark.parametrize(
    "change", [{"head_sha": "b" * 40}, {"app": {"slug": "other"}}, {"app": None}]
)
def test_wrong_provider_or_commit_is_not_a_pass(change: dict) -> None:
    """A successful unrelated check with the right name cannot approve a merge."""
    gh, _ = _make_github([(200, {"total_count": 1, "check_runs": [_success() | change]})])
    assert gh.check_state(_SHA) == "failure"


@pytest.mark.parametrize(
    "rows", [[_success(), _success()], [_success() | {"id": True}], [_success() | {"id": 0}]]
)
def test_ambiguous_run_identity_refused(rows: list) -> None:
    """Duplicate or missing ids have no unambiguous latest result."""
    gh, _ = _make_github([(200, {"total_count": len(rows), "check_runs": rows})])
    with pytest.raises(GitHubError):
        gh.check_state(_SHA)


def test_sha_and_merge_confirmation_are_mandatory() -> None:
    """A truthy string or an empty or incomplete SHA cannot confirm a merge."""
    for response in ({"merged": "yes", "sha": _SHA}, {"merged": True, "sha": "abc"}, {"sha": _SHA}):
        gh, _ = _make_github([(200, response)])
        with pytest.raises(GitHubError):
            gh._put_merge(7, _SHA)


@pytest.mark.parametrize("bad", [None, [], {"head": None}, {"head": {}}])
def test_incomplete_metadata_is_an_api_error(bad: object) -> None:
    """No incidental attribute error should abort a pass on an incomplete response."""
    gh, _ = _make_github([(200, bad)])
    with pytest.raises(GitHubError):
        gh.pr_head(1)


def test_files_endpoint_includes_repository_and_page() -> None:
    """Every page must come from the client repository and selected pull request."""
    files = [{"filename": f"pkg/f{i}.py"} for i in range(100)]
    gh, log = _make_github([(200, _pull(101)), (200, files), (200, [{"filename": "last"}])])
    assert gh.pr_head(7) == _SHA
    assert len(gh.pr_files(7)) == 101
    assert [url for _, url, _, _ in log.calls[1:]] == [
        f"https://api.github.com/repos/owner/repo/pulls/7/files?per_page=100&page={i}"
        for i in (1, 2)
    ]


def test_oversized_inventory_page_refused() -> None:
    """One page cannot silently exceed the requested page size."""
    gh, _ = _make_github([(200, [{"filename": str(i)} for i in range(101)])])
    with pytest.raises(GitHubError, match="invalid file page"):
        gh.pr_files(7)
