"""Tests for MockForge.open_pull and MockForge.set_status."""

from aiplatform.development.forge import ForgeError, MockForge


# Part 1: open_pull basic tests
def test_open_pull_returns_number_1_for_first_repo() -> None:
    """Opening a PR in a new repo returns number 1."""
    forge = MockForge()
    forge.create_repo("my-repo")
    forge.push("my-repo", "main", "a" * 40)
    forge.push("my-repo", "feature", "b" * 40)
    num = forge.open_pull("my-repo", "feature", "main", "WIP")
    assert num == 1


def test_open_pull_returns_number_2_for_second_pr() -> None:
    """Opening a second PR in the same repo returns number 2."""
    forge = MockForge()
    forge.create_repo("my-repo")
    forge.push("my-repo", "main", "a" * 40)
    forge.push("my-repo", "feature", "b" * 40)
    forge.open_pull("my-repo", "feature", "main", "WIP")
    forge.push("my-repo", "other", "c" * 40)
    num = forge.open_pull("my-repo", "other", "main", "Other")
    assert num == 2


def test_open_pull_restarts_at_1_in_another_repo() -> None:
    """PR numbers restart at 1 in a different repo."""
    forge = MockForge()
    forge.create_repo("repo-a")
    forge.push("repo-a", "main", "a" * 40)
    forge.push("repo-a", "feat", "b" * 40)
    forge.open_pull("repo-a", "feat", "main", "WIP")
    forge.create_repo("repo-b")
    forge.push("repo-b", "main", "c" * 40)
    forge.push("repo-b", "feat", "d" * 40)
    num = forge.open_pull("repo-b", "feat", "main", "WIP")
    assert num == 1


def test_open_pull_sets_head_commit_from_branch() -> None:
    """head_commit is the head branch's commit."""
    forge = MockForge()
    forge.create_repo("my-repo")
    forge.push("my-repo", "main", "a" * 40)
    forge.push("my-repo", "feature", "b" * 40)
    num = forge.open_pull("my-repo", "feature", "main", "WIP")
    pr = forge.prs[("my-repo", num)]
    assert pr.head_commit == "b" * 40


# Part 2: open_pull error cases
def test_open_pull_missing_branch_raises() -> None:
    """Opening a PR with a missing head branch raises ForgeError."""
    forge = MockForge()
    forge.create_repo("my-repo")
    forge.push("my-repo", "main", "a" * 40)
    try:
        forge.open_pull("my-repo", "feature", "main", "WIP")
    except ForgeError as exc:
        assert "not found" in str(exc)
    else:
        raise AssertionError("expected ForgeError")


def test_open_pull_head_equals_base_raises() -> None:
    """Opening a PR where head equals base raises ForgeError."""
    forge = MockForge()
    forge.create_repo("my-repo")
    forge.push("my-repo", "main", "a" * 40)
    try:
        forge.open_pull("my-repo", "main", "main", "WIP")
    except ForgeError as exc:
        assert "must differ" in str(exc)
    else:
        raise AssertionError("expected ForgeError")


def test_open_pull_duplicate_head_raises() -> None:
    """Opening a PR from the same head as an open PR raises ForgeError."""
    forge = MockForge()
    forge.create_repo("my-repo")
    forge.push("my-repo", "main", "a" * 40)
    forge.push("my-repo", "feature", "b" * 40)
    forge.open_pull("my-repo", "feature", "main", "First")
    try:
        forge.open_pull("my-repo", "feature", "main", "Second")
    except ForgeError as exc:
        assert "already exists" in str(exc)
    else:
        raise AssertionError("expected ForgeError")


def test_open_pull_after_closed_pr_from_same_head_allowed() -> None:
    """After a PR is closed, a new one from the same head is allowed."""
    forge = MockForge()
    forge.create_repo("my-repo")
    forge.push("my-repo", "main", "a" * 40)
    forge.push("my-repo", "feature", "b" * 40)
    forge.open_pull("my-repo", "feature", "main", "First")
    forge.prs[("my-repo", 1)].merged = True
    num = forge.open_pull("my-repo", "feature", "main", "Second")
    assert num == 2


# Part 3: set_status tests
def test_set_status_records_state() -> None:
    """set_status records statuses[context] = state."""
    forge = MockForge()
    forge.create_repo("my-repo")
    forge.push("my-repo", "main", "a" * 40)
    forge.push("my-repo", "feature", "b" * 40)
    forge.open_pull("my-repo", "feature", "main", "WIP")
    forge.set_status("my-repo", 1, "ci", "success")
    assert forge.statuses[("my-repo", 1, "ci")] == "success"


def test_set_status_overwrite_same_context_keeps_latest() -> None:
    """Status overwrite for the same context keeps the latest."""
    forge = MockForge()
    forge.create_repo("my-repo")
    forge.push("my-repo", "main", "a" * 40)
    forge.push("my-repo", "feature", "b" * 40)
    forge.open_pull("my-repo", "feature", "main", "WIP")
    forge.set_status("my-repo", 1, "ci", "success")
    forge.set_status("my-repo", 1, "ci", "failure")
    assert forge.statuses[("my-repo", 1, "ci")] == "failure"


def test_set_status_bad_state_raises() -> None:
    """set_status with an invalid state raises ValueError."""
    forge = MockForge()
    forge.create_repo("my-repo")
    forge.push("my-repo", "main", "a" * 40)
    forge.push("my-repo", "feature", "b" * 40)
    forge.open_pull("my-repo", "feature", "main", "WIP")
    try:
        forge.set_status("my-repo", 1, "ci", "invalid")
    except ValueError as exc:
        assert "invalid state" in str(exc)
    else:
        raise AssertionError("expected ValueError")


def test_set_status_unknown_number_raises() -> None:
    """set_status with an unknown PR number raises ForgeError."""
    forge = MockForge()
    forge.create_repo("my-repo")
    forge.push("my-repo", "main", "a" * 40)
    try:
        forge.set_status("my-repo", 99, "ci", "success")
    except ForgeError as exc:
        assert "not found" in str(exc)
    else:
        raise AssertionError("expected ForgeError")


def test_set_status_closed_pr_raises() -> None:
    """set_status on a closed (merged) PR raises ForgeError."""
    forge = MockForge()
    forge.create_repo("my-repo")
    forge.push("my-repo", "main", "a" * 40)
    forge.push("my-repo", "feature", "b" * 40)
    forge.open_pull("my-repo", "feature", "main", "WIP")
    forge.prs[("my-repo", 1)].merged = True
    try:
        forge.set_status("my-repo", 1, "ci", "success")
    except ForgeError as exc:
        assert "closed" in str(exc)
    else:
        raise AssertionError("expected ForgeError")


def test_open_pull_empty_title_allowed() -> None:
    """Opening a PR with an empty title is allowed."""
    forge = MockForge()
    forge.create_repo("my-repo")
    forge.push("my-repo", "main", "a" * 40)
    forge.push("my-repo", "feature", "b" * 40)
    num = forge.open_pull("my-repo", "feature", "main", "")
    pr = forge.prs[("my-repo", num)]
    assert pr.title == ""
