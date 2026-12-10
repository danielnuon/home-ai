"""Tests for MockForge.mirror_merged and MockForge.archive."""

from aiplatform.development.forge import ForgeError, MockForge


# Part 1: mirror_merged basic tests
def test_mirror_merged_sets_merged_and_head_commit() -> None:
    """After mirror_merged the PR is merged and the base branch points at the commit."""
    forge = MockForge()
    forge.create_repo("my-repo")
    forge.push("my-repo", "main", "a" * 40)
    forge.push("my-repo", "feature", "b" * 40)
    forge.open_pull("my-repo", "feature", "main", "WIP")
    forge.mirror_merged("my-repo", 1, "c" * 40)
    pr = forge.prs[("my-repo", 1)]
    assert pr.merged is True
    assert pr.head_commit == "c" * 40
    assert forge.repos["my-repo"].head_commit == "c" * 40


def test_mirror_merged_second_raises() -> None:
    """A second mirror_merged on the same PR raises."""
    forge = MockForge()
    forge.create_repo("my-repo")
    forge.push("my-repo", "main", "a" * 40)
    forge.push("my-repo", "feature", "b" * 40)
    forge.open_pull("my-repo", "feature", "main", "WIP")
    forge.mirror_merged("my-repo", 1, "c" * 40)
    try:
        forge.mirror_merged("my-repo", 1, "d" * 40)
    except ForgeError as exc:
        assert "closed" in str(exc)
    else:
        raise AssertionError("expected ForgeError")


def test_mirror_merged_bad_commit_raises() -> None:
    """mirror_merged with a bad commit raises."""
    forge = MockForge()
    forge.create_repo("my-repo")
    forge.push("my-repo", "main", "a" * 40)
    forge.push("my-repo", "feature", "b" * 40)
    forge.open_pull("my-repo", "feature", "main", "WIP")
    try:
        forge.mirror_merged("my-repo", 1, "not-a-commit")
    except ForgeError as exc:
        assert "invalid commit" in str(exc)
    else:
        raise AssertionError("expected ForgeError")


# Part 2: archive basic tests
def test_archive_sets_archived() -> None:
    """Archive sets archived on the repo."""
    forge = MockForge()
    forge.create_repo("my-repo")
    forge.archive("my-repo")
    assert forge.repos["my-repo"].archived is True


def test_push_after_archive_raises() -> None:
    """Push after archive raises ForgeError."""
    forge = MockForge()
    forge.create_repo("my-repo")
    forge.archive("my-repo")
    try:
        forge.push("my-repo", "main", "a" * 40)
    except ForgeError as exc:
        assert "archived" in str(exc)
    else:
        raise AssertionError("expected ForgeError")


def test_archive_unknown_slug_raises() -> None:
    """Archive with an unknown slug raises."""
    forge = MockForge()
    try:
        forge.archive("unknown-repo")
    except ForgeError as exc:
        assert "not found" in str(exc)
    else:
        raise AssertionError("expected ForgeError")


# Part 3: edge cases
def test_mirror_merged_on_closed_pr_raises() -> None:
    """mirror_merged on a closed PR raises."""
    forge = MockForge()
    forge.create_repo("my-repo")
    forge.push("my-repo", "main", "a" * 40)
    forge.push("my-repo", "feature", "b" * 40)
    forge.open_pull("my-repo", "feature", "main", "WIP")
    forge.prs[("my-repo", 1)].merged = True
    try:
        forge.mirror_merged("my-repo", 1, "c" * 40)
    except ForgeError as exc:
        assert "closed" in str(exc)
    else:
        raise AssertionError("expected ForgeError")


def test_archive_twice_is_idempotent() -> None:
    """Archive twice is allowed (idempotent)."""
    forge = MockForge()
    forge.create_repo("my-repo")
    forge.archive("my-repo")
    forge.archive("my-repo")
    assert forge.repos["my-repo"].archived is True
