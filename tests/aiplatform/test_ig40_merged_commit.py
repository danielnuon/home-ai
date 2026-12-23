"""Tests for GitHub.merged_commit."""

import pytest

from tests.aiplatform.test_factory_github_pr import (
    API_ROOT,
    GitHubError,
    _make_github,
)

GOOD_REPLY = {
    "number": 7,
    "merged": True,
    "base": {"ref": "main"},
    "head": {"ref": "local/t7", "sha": "a" * 40},
    "merge_commit_sha": "b" * 40,
}


def test_good_reply_returns_merge_commit_sha():
    """The good reply returns "b" * 40 with exactly one call, a GET of /repos/owner/repo/pulls/7."""
    gh, transport = _make_github([(200, GOOD_REPLY)])
    result = gh.merged_commit(7, "local/t7", "a" * 40)
    assert result == "b" * 40
    assert len(transport.calls) == 1
    assert transport.calls[0] == (
        "GET",
        f"{API_ROOT}/repos/owner/repo/pulls/7",
        None,
        {
            "Authorization": "Bearer tok",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )


def test_merged_false_returns_none():
    """Merged False returns None, even with a merge_commit_sha set."""
    reply = dict(GOOD_REPLY, merged=False, merge_commit_sha="b" * 40)
    gh, _transport = _make_github([(200, reply)])
    result = gh.merged_commit(7, "local/t7", "a" * 40)
    assert result is None


def test_merged_missing_raises():
    """Merged missing raises GitHubError."""
    reply = dict(GOOD_REPLY)
    del reply["merged"]
    gh, _transport = _make_github([(200, reply)])
    with pytest.raises(GitHubError) as exc_info:
        gh.merged_commit(7, "local/t7", "a" * 40)
    assert exc_info.value.status == 200
    assert str(exc_info.value) == "unexpected merged pull request"


def test_merged_none_raises():
    """Merged None raises GitHubError."""
    reply = dict(GOOD_REPLY, merged=None)
    gh, _transport = _make_github([(200, reply)])
    with pytest.raises(GitHubError) as exc_info:
        gh.merged_commit(7, "local/t7", "a" * 40)
    assert exc_info.value.status == 200
    assert str(exc_info.value) == "unexpected merged pull request"


def test_merged_string_true_raises():
    """Merged "true" raises GitHubError."""
    reply = dict(GOOD_REPLY, merged="true")
    gh, _transport = _make_github([(200, reply)])
    with pytest.raises(GitHubError) as exc_info:
        gh.merged_commit(7, "local/t7", "a" * 40)
    assert exc_info.value.status == 200
    assert str(exc_info.value) == "unexpected merged pull request"


def test_merged_int_one_raises():
    """Merged 1 raises GitHubError."""
    reply = dict(GOOD_REPLY, merged=1)
    gh, _transport = _make_github([(200, reply)])
    with pytest.raises(GitHubError) as exc_info:
        gh.merged_commit(7, "local/t7", "a" * 40)
    assert exc_info.value.status == 200
    assert str(exc_info.value) == "unexpected merged pull request"


def test_base_ref_release_raises():
    """base.ref "release" raises GitHubError."""
    reply = dict(GOOD_REPLY, base={"ref": "release"})
    gh, _transport = _make_github([(200, reply)])
    with pytest.raises(GitHubError) as exc_info:
        gh.merged_commit(7, "local/t7", "a" * 40)
    assert exc_info.value.status == 200
    assert str(exc_info.value) == "unexpected merged pull request"


def test_head_ref_other_raises():
    """head.ref "local/other" raises GitHubError."""
    reply = dict(GOOD_REPLY, head={"ref": "local/other", "sha": "a" * 40})
    gh, _transport = _make_github([(200, reply)])
    with pytest.raises(GitHubError) as exc_info:
        gh.merged_commit(7, "local/t7", "a" * 40)
    assert exc_info.value.status == 200
    assert str(exc_info.value) == "unexpected merged pull request"


def test_head_sha_other_raises():
    """head.sha "c" * 40 raises GitHubError."""
    reply = dict(GOOD_REPLY, head={"ref": "local/t7", "sha": "c" * 40})
    gh, _transport = _make_github([(200, reply)])
    with pytest.raises(GitHubError) as exc_info:
        gh.merged_commit(7, "local/t7", "a" * 40)
    assert exc_info.value.status == 200
    assert str(exc_info.value) == "unexpected merged pull request"


def test_base_none_raises():
    """Base None raises GitHubError."""
    reply = dict(GOOD_REPLY, base=None)
    gh, _transport = _make_github([(200, reply)])
    with pytest.raises(GitHubError) as exc_info:
        gh.merged_commit(7, "local/t7", "a" * 40)
    assert exc_info.value.status == 200
    assert str(exc_info.value) == "invalid GitHub object"


def test_head_none_raises():
    """Head None raises GitHubError."""
    reply = dict(GOOD_REPLY, head=None)
    gh, _transport = _make_github([(200, reply)])
    with pytest.raises(GitHubError) as exc_info:
        gh.merged_commit(7, "local/t7", "a" * 40)
    assert exc_info.value.status == 200
    assert str(exc_info.value) == "invalid GitHub object"


def test_merge_commit_sha_none_raises():
    """merge_commit_sha None raises GitHubError."""
    reply = dict(GOOD_REPLY, merge_commit_sha=None)
    gh, _transport = _make_github([(200, reply)])
    with pytest.raises(GitHubError) as exc_info:
        gh.merged_commit(7, "local/t7", "a" * 40)
    assert exc_info.value.status == 200
    assert str(exc_info.value) == "invalid commit id"


def test_merge_commit_sha_short_raises():
    """merge_commit_sha "short" raises GitHubError."""
    reply = dict(GOOD_REPLY, merge_commit_sha="short")
    gh, _transport = _make_github([(200, reply)])
    with pytest.raises(GitHubError) as exc_info:
        gh.merged_commit(7, "local/t7", "a" * 40)
    assert exc_info.value.status == 200
    assert str(exc_info.value) == "invalid commit id"


def test_404_raises():
    """A 404 reply raises GitHubError with status 404."""
    gh, _transport = _make_github([(404, {"message": "Not Found"})])
    with pytest.raises(GitHubError) as exc_info:
        gh.merged_commit(7, "local/t7", "a" * 40)
    assert exc_info.value.status == 404


def test_number_zero_raises():
    """Number 0 raises with no call."""
    gh, transport = _make_github([])
    with pytest.raises(GitHubError) as exc_info:
        gh.merged_commit(0, "local/t7", "a" * 40)
    assert exc_info.value.status == 200
    assert str(exc_info.value) == "invalid pull request number"
    assert len(transport.calls) == 0


def test_number_negative_raises():
    """Number -1 raises with no call."""
    gh, transport = _make_github([])
    with pytest.raises(GitHubError) as exc_info:
        gh.merged_commit(-1, "local/t7", "a" * 40)
    assert exc_info.value.status == 200
    assert str(exc_info.value) == "invalid pull request number"
    assert len(transport.calls) == 0


def test_number_true_raises():
    """Number True raises with no call."""
    gh, transport = _make_github([])
    with pytest.raises(GitHubError) as exc_info:
        gh.merged_commit(True, "local/t7", "a" * 40)
    assert exc_info.value.status == 200
    assert str(exc_info.value) == "invalid pull request number"
    assert len(transport.calls) == 0
