"""Tests for MockForge.create_repo and MockForge.push."""

from aiplatform.development.forge import ForgeError, MockForge


# Part 1: create_repo tests
def test_create_repo_returns_private_repo_with_no_branches() -> None:
    """create_repo returns a private repo with no branches."""
    forge = MockForge()
    repo = forge.create_repo("my-repo")
    assert repo.name == "my-repo"
    assert repo.remote is None
    assert repo.archived is False


def test_create_repo_duplicate_slug_raises() -> None:
    """Creating a repo with a duplicate slug raises ForgeError."""
    forge = MockForge()
    forge.create_repo("my-repo")
    try:
        forge.create_repo("my-repo")
    except ForgeError as exc:
        assert "already exists" in str(exc)
    else:
        raise AssertionError("expected ForgeError")


def test_create_repo_invalid_slug_raises() -> None:
    """Creating a repo with an invalid slug raises ForgeError."""
    forge = MockForge()
    try:
        forge.create_repo("INVALID")
    except ForgeError as exc:
        assert "invalid slug" in str(exc)
    else:
        raise AssertionError("expected ForgeError")


def test_create_repo_private_false_raises() -> None:
    """Creating a repo with private=False raises ForgeError."""
    forge = MockForge()
    try:
        forge.create_repo("my-repo", private=False)
    except ForgeError as exc:
        assert "private" in str(exc)
    else:
        raise AssertionError("expected ForgeError")


# Part 2: push tests
def test_push_sets_branch_and_head_commit() -> None:
    """A first push sets the branch remote and head_commit."""
    forge = MockForge()
    forge.create_repo("my-repo")
    commit = "a" * 40
    forge.push("my-repo", "main", commit)
    assert forge.repos["my-repo"].remote == "refs/heads/main"
    assert forge.repos["my-repo"].head_commit == commit


def test_push_second_push_moves_branch() -> None:
    """A second push moves the branch to the new commit."""
    forge = MockForge()
    forge.create_repo("my-repo")
    forge.push("my-repo", "main", "a" * 40)
    forge.push("my-repo", "main", "b" * 40)
    assert forge.repos["my-repo"].remote == "refs/heads/main"
    assert forge.repos["my-repo"].head_commit == "b" * 40


def test_push_unknown_repo_raises() -> None:
    """Pushing to an unknown repo raises ForgeError."""
    forge = MockForge()
    try:
        forge.push("unknown", "main", "a" * 40)
    except ForgeError as exc:
        assert "not found" in str(exc)
    else:
        raise AssertionError("expected ForgeError")


def test_push_short_commit_raises() -> None:
    """Pushing with a short commit hash raises ForgeError."""
    forge = MockForge()
    forge.create_repo("my-repo")
    try:
        forge.push("my-repo", "main", "deadbeef")
    except ForgeError as exc:
        assert "invalid commit" in str(exc)
    else:
        raise AssertionError("expected ForgeError")


def test_push_uppercase_hex_commit_raises() -> None:
    """Pushing with an upper-case hex commit raises ForgeError."""
    forge = MockForge()
    forge.create_repo("my-repo")
    try:
        forge.push("my-repo", "main", "A" * 40)
    except ForgeError as exc:
        assert "invalid commit" in str(exc)
    else:
        raise AssertionError("expected ForgeError")


# Part 3: push updates open PR head_commit
def test_push_updates_head_commit_of_open_pr() -> None:
    """Push updates head_commit of an open pull request from that branch."""
    forge = MockForge()
    forge.create_repo("my-repo")
    forge.open_pull("my-repo", "main", "main", "WIP")
    forge.push("my-repo", "main", "a" * 40)
    pr = next(iter(forge.prs.values()))
    assert pr.head_commit == "a" * 40


def test_push_does_not_update_head_commit_of_closed_pr() -> None:
    """Push does not update head_commit of a closed (merged) pull request."""
    forge = MockForge()
    forge.create_repo("my-repo")
    forge.open_pull("my-repo", "main", "main", "WIP")
    pr = next(iter(forge.prs.values()))
    pr.merged = True
    forge.push("my-repo", "main", "a" * 40)
    assert pr.head_commit is None


def test_push_to_archived_repo_raises() -> None:
    """Pushing to an archived repo raises ForgeError."""
    forge = MockForge()
    forge.create_repo("my-repo")
    repo = forge.repos["my-repo"]
    repo.archived = True
    try:
        forge.push("my-repo", "main", "a" * 40)
    except ForgeError as exc:
        assert "archived" in str(exc)
    else:
        raise AssertionError("expected ForgeError")
