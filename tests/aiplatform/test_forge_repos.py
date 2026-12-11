"""Tests for MockForge.create_repo and MockForge.push (spec 17.19, decision 235)."""

import pytest

from aiplatform.development.forge import ForgeError, MockForge, PullRequest


class TestCreateRepo:
    """Tests for MockForge.create_repo."""

    def test_create_returns_private_repo_with_no_branches(self):
        """A new repo is private and has no branches."""
        forge = MockForge()
        repo = forge.create_repo("my-repo")
        assert repo.private is True
        assert repo.slug == "my-repo"
        assert repo.branches == {}

    def test_create_duplicate_slug_raises(self):
        """Creating a repo with an existing slug raises ForgeError."""
        forge = MockForge()
        forge.create_repo("my-repo")
        with pytest.raises(ForgeError):
            forge.create_repo("my-repo")

    def test_create_invalid_slug_raises(self):
        """Creating a repo with an invalid slug raises ForgeError."""
        forge = MockForge()
        with pytest.raises(ForgeError):
            forge.create_repo("INVALID")

    def test_create_private_false_raises(self):
        """Creating a repo with private=False raises ForgeError."""
        forge = MockForge()
        with pytest.raises(ForgeError):
            forge.create_repo("my-repo", private=False)


class TestPush:
    """Tests for MockForge.push."""

    def test_push_sets_branch(self):
        """Pushing sets the branch to the commit."""
        forge = MockForge()
        forge.create_repo("my-repo")
        commit = "a" * 40
        forge.push("my-repo", "main", commit)
        assert forge.repos["my-repo"].branches["main"] == commit

    def test_push_second_push_moves_branch(self):
        """A second push to the same branch updates it."""
        forge = MockForge()
        forge.create_repo("my-repo")
        commit1 = "a" * 40
        commit2 = "b" * 40
        forge.push("my-repo", "main", commit1)
        forge.push("my-repo", "main", commit2)
        assert forge.repos["my-repo"].branches["main"] == commit2

    def test_push_unknown_repo_raises(self):
        """Pushing to a non-existent repo raises ForgeError."""
        forge = MockForge()
        with pytest.raises(ForgeError):
            forge.push("unknown", "main", "a" * 40)

    def test_push_short_commit_raises(self):
        """Pushing with a short commit id raises ForgeError."""
        forge = MockForge()
        forge.create_repo("my-repo")
        with pytest.raises(ForgeError):
            forge.push("my-repo", "main", "abc123")

    def test_push_uppercase_hex_commit_raises(self):
        """Pushing with an uppercase hex commit raises ForgeError."""
        forge = MockForge()
        forge.create_repo("my-repo")
        with pytest.raises(ForgeError):
            forge.push("my-repo", "main", "A" * 40)

    def test_push_archived_repo_raises(self):
        """Pushing to an archived repo raises ForgeError."""
        forge = MockForge()
        repo = forge.create_repo("my-repo")
        repo.archived = True
        with pytest.raises(ForgeError):
            forge.push("my-repo", "main", "a" * 40)

    def test_push_updates_open_pr_head_commit(self):
        """Pushing updates head_commit of an open PR from that branch."""
        forge = MockForge()
        forge.create_repo("my-repo")
        commit1 = "a" * 40
        commit2 = "b" * 40
        forge.push("my-repo", "main", commit1)
        pr = PullRequest(number=1, head="main", base="main", title="Test", head_commit=commit1)
        forge.repos["my-repo"].pulls[1] = pr
        forge.push("my-repo", "main", commit2)
        assert pr.head_commit == commit2

    def test_push_does_not_update_closed_pr_head_commit(self):
        """Pushing does not update head_commit of a closed PR."""
        forge = MockForge()
        forge.create_repo("my-repo")
        commit1 = "a" * 40
        commit2 = "b" * 40
        forge.push("my-repo", "main", commit1)
        pr = PullRequest(number=1, head="main", base="main", title="Test", head_commit=commit1)
        pr.state = "closed"
        forge.repos["my-repo"].pulls[1] = pr
        forge.push("my-repo", "main", commit2)
        assert pr.head_commit == commit1
