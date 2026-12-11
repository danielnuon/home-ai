"""Tests for MockForge.mirror_merged and MockForge.archive."""

import pytest

from aiplatform.development.forge import ForgeError, MockForge


class TestMirrorMerged:
    """Tests for MockForge.mirror_merged."""

    def test_mirrors_and_sets_merged_state(self) -> None:
        """mirror_merged sets PR state to merged and updates base branch."""
        forge = MockForge()
        forge.create_repo("my-repo")
        forge.push("my-repo", "main", "a" * 40)
        forge.push("my-repo", "feature", "b" * 40)
        forge.open_pull("my-repo", "feature", "main", "WIP")
        forge.mirror_merged("my-repo", 1, "c" * 40)
        pr = forge.repos["my-repo"].pulls[1]
        assert pr.state == "merged"
        assert forge.repos["my-repo"].branches["main"] == "c" * 40

    def test_second_mirror_merged_raises(self) -> None:
        """A second mirror_merged on the same PR raises ForgeError."""
        forge = MockForge()
        forge.create_repo("my-repo")
        forge.push("my-repo", "main", "a" * 40)
        forge.push("my-repo", "feature", "b" * 40)
        forge.open_pull("my-repo", "feature", "main", "WIP")
        forge.mirror_merged("my-repo", 1, "c" * 40)
        with pytest.raises(ForgeError):
            forge.mirror_merged("my-repo", 1, "d" * 40)

    def test_bad_commit_raises(self) -> None:
        """mirror_merged with an invalid commit raises ForgeError."""
        forge = MockForge()
        forge.create_repo("my-repo")
        forge.push("my-repo", "main", "a" * 40)
        forge.push("my-repo", "feature", "b" * 40)
        forge.open_pull("my-repo", "feature", "main", "WIP")
        with pytest.raises(ForgeError):
            forge.mirror_merged("my-repo", 1, "not-a-commit")

    def test_closed_pr_raises(self) -> None:
        """mirror_merged on a closed PR raises ForgeError."""
        forge = MockForge()
        forge.create_repo("my-repo")
        forge.push("my-repo", "main", "a" * 40)
        forge.push("my-repo", "feature", "b" * 40)
        forge.open_pull("my-repo", "feature", "main", "WIP")
        pr = forge.repos["my-repo"].pulls[1]
        pr.state = "closed"
        with pytest.raises(ForgeError):
            forge.mirror_merged("my-repo", 1, "c" * 40)


class TestArchive:
    """Tests for MockForge.archive."""

    def test_archive_sets_archived_flag(self) -> None:
        """Archive sets the repo's archived flag to True."""
        forge = MockForge()
        forge.create_repo("my-repo")
        forge.archive("my-repo")
        assert forge.repos["my-repo"].archived is True

    def test_push_after_archive_raises(self) -> None:
        """Pushing to an archived repository raises ForgeError."""
        forge = MockForge()
        forge.create_repo("my-repo")
        forge.archive("my-repo")
        with pytest.raises(ForgeError):
            forge.push("my-repo", "main", "a" * 40)

    def test_unknown_slug_raises(self) -> None:
        """Archive with an unknown slug raises ForgeError."""
        forge = MockForge()
        with pytest.raises(ForgeError):
            forge.archive("unknown-repo")

    def test_archive_twice_is_idempotent(self) -> None:
        """Calling archive twice on the same repo is allowed."""
        forge = MockForge()
        forge.create_repo("my-repo")
        forge.archive("my-repo")
        forge.archive("my-repo")
        assert forge.repos["my-repo"].archived is True
