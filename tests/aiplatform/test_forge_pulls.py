"""Tests for MockForge.open_pull and MockForge.set_status (spec 17.19; decision 235)."""

import pytest

from aiplatform.development.forge import ForgeError, MockForge


class TestOpenPull:
    """Tests for MockForge.open_pull."""

    def test_open_pull_returns_one(self) -> None:
        """First pull in a repo gets number 1."""
        forge = MockForge()
        forge.create_repo("my-repo")
        forge.push("my-repo", "main", "a" * 40)
        forge.push("my-repo", "feature", "b" * 40)
        assert forge.open_pull("my-repo", "feature", "main", "feat") == 1

    def test_open_pull_numbers_per_repo(self) -> None:
        """Pull numbers restart at 1 in a different repository."""
        forge = MockForge()
        forge.create_repo("repo-a")
        forge.push("repo-a", "main", "a" * 40)
        forge.push("repo-a", "feat", "b" * 40)
        forge.open_pull("repo-a", "feat", "main", "feat")
        forge.create_repo("repo-b")
        forge.push("repo-b", "main", "c" * 40)
        forge.push("repo-b", "feat", "d" * 40)
        assert forge.open_pull("repo-b", "feat", "main", "feat") == 1

    def test_open_pull_head_commit_from_branch(self) -> None:
        """head_commit is the head branch's commit."""
        forge = MockForge()
        forge.create_repo("my-repo")
        forge.push("my-repo", "main", "a" * 40)
        forge.push("my-repo", "feature", "b" * 40)
        num = forge.open_pull("my-repo", "feature", "main", "feat")
        assert forge.repos["my-repo"].pulls[num].head_commit == "b" * 40

    def test_open_pull_missing_branch_raises(self) -> None:
        """Opening a pull with a missing branch raises ForgeError."""
        forge = MockForge()
        forge.create_repo("my-repo")
        forge.push("my-repo", "main", "a" * 40)
        with pytest.raises(ForgeError):
            forge.open_pull("my-repo", "missing", "main", "feat")

    def test_open_pull_head_equals_base_raises(self) -> None:
        """Opening a pull where head equals base raises ForgeError."""
        forge = MockForge()
        forge.create_repo("my-repo")
        forge.push("my-repo", "main", "a" * 40)
        with pytest.raises(ForgeError):
            forge.open_pull("my-repo", "main", "main", "feat")

    def test_open_pull_duplicate_head_raises(self) -> None:
        """Opening a second pull from the same head raises ForgeError."""
        forge = MockForge()
        forge.create_repo("my-repo")
        forge.push("my-repo", "main", "a" * 40)
        forge.push("my-repo", "feature", "b" * 40)
        forge.open_pull("my-repo", "feature", "main", "feat1")
        with pytest.raises(ForgeError):
            forge.open_pull("my-repo", "feature", "main", "feat2")

    def test_open_pull_after_close_same_head_allowed(self) -> None:
        """After the first PR is closed, a new one from the same head is allowed."""
        forge = MockForge()
        forge.create_repo("my-repo")
        forge.push("my-repo", "main", "a" * 40)
        forge.push("my-repo", "feature", "b" * 40)
        num1 = forge.open_pull("my-repo", "feature", "main", "feat1")
        forge.repos["my-repo"].pulls[num1].state = "closed"
        num2 = forge.open_pull("my-repo", "feature", "main", "feat2")
        assert num2 == 2

    def test_open_pull_empty_title_allowed(self) -> None:
        """A pull request with an empty title is allowed."""
        forge = MockForge()
        forge.create_repo("my-repo")
        forge.push("my-repo", "main", "a" * 40)
        forge.push("my-repo", "feature", "b" * 40)
        num = forge.open_pull("my-repo", "feature", "main", "")
        assert forge.repos["my-repo"].pulls[num].title == ""


class TestSetStatus:
    """Tests for MockForge.set_status."""

    def test_set_status_records_state(self) -> None:
        """set_status records statuses[context] = state."""
        forge = MockForge()
        forge.create_repo("my-repo")
        forge.push("my-repo", "main", "a" * 40)
        forge.push("my-repo", "feature", "b" * 40)
        num = forge.open_pull("my-repo", "feature", "main", "feat")
        forge.set_status("my-repo", num, "ci", "success")
        assert forge.repos["my-repo"].pulls[num].statuses["ci"] == "success"

    def test_set_status_status_overwrite(self) -> None:
        """Status overwrite for the same context keeps the latest."""
        forge = MockForge()
        forge.create_repo("my-repo")
        forge.push("my-repo", "main", "a" * 40)
        forge.push("my-repo", "feature", "b" * 40)
        num = forge.open_pull("my-repo", "feature", "main", "feat")
        forge.set_status("my-repo", num, "ci", "failure")
        forge.set_status("my-repo", num, "ci", "success")
        assert forge.repos["my-repo"].pulls[num].statuses["ci"] == "success"

    def test_set_status_bad_state_raises(self) -> None:
        """set_status with an invalid state raises ForgeError."""
        forge = MockForge()
        forge.create_repo("my-repo")
        forge.push("my-repo", "main", "a" * 40)
        forge.push("my-repo", "feature", "b" * 40)
        num = forge.open_pull("my-repo", "feature", "main", "feat")
        with pytest.raises(ForgeError):
            forge.set_status("my-repo", num, "ci", "invalid")

    def test_set_status_unknown_number_raises(self) -> None:
        """set_status with an unknown pull number raises ForgeError."""
        forge = MockForge()
        forge.create_repo("my-repo")
        forge.push("my-repo", "main", "a" * 40)
        forge.push("my-repo", "feature", "b" * 40)
        forge.open_pull("my-repo", "feature", "main", "feat")
        with pytest.raises(ForgeError):
            forge.set_status("my-repo", 99, "ci", "success")

    def test_set_status_closed_pr_raises(self) -> None:
        """set_status on a closed pull request raises ForgeError."""
        forge = MockForge()
        forge.create_repo("my-repo")
        forge.push("my-repo", "main", "a" * 40)
        forge.push("my-repo", "feature", "b" * 40)
        num = forge.open_pull("my-repo", "feature", "main", "feat")
        forge.repos["my-repo"].pulls[num].state = "closed"
        with pytest.raises(ForgeError):
            forge.set_status("my-repo", num, "ci", "success")
