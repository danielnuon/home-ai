"""Tests for seeded_review.build: the two commits of a seeded review."""

import importlib
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
seeded_review = importlib.import_module("seeded_review")


class _FakeGit:
    """Record each call and return canned answers."""

    def __init__(self, answers: list[str]) -> None:
        self.answers = iter(answers)
        self.calls: list[tuple] = []

    def __call__(self, *args: str, stdin: str = "") -> str:
        self.calls.append((args, stdin))
        return next(self.answers)


def _make_seed(
    path: str = "src/bug.py",
    hide: tuple[str, ...] = ("tests/test_bug.py", "tests/test_other.py"),
    diff: str = "--- a/src/bug.py\n+++ b/src/bug.py\n@@ -1 +1 @@\n-old\n+new\n",
) -> seeded_review.Seed:
    return seeded_review.Seed(id="test-seed", path=path, hide=hide, diff=diff)


class TestBuildCalls:
    """The ten calls in order for a seed with two files in hide."""

    def test_ten_calls_ordered(self) -> None:
        """Ten calls, compared as one list with their arguments and stdin."""
        seed = _make_seed()
        fake_git = _FakeGit(
            answers=[
                "",  # read-tree
                "good text\n",  # show good
                "",  # apply
                "bad text\n",  # show bad
                "",  # rm hide
                "head-tree-id\n",  # write-tree (head)
                "",  # rm path
                "base-tree-id\n",  # write-tree (base)
                "base-commit-id\n",  # commit-tree base
                "head-commit-id\n",  # commit-tree head
            ]
        )
        seeded_review.build(seed, "origin/main", fake_git)

        expected = [
            (("read-tree", "origin/main"), ""),
            (("show", ":src/bug.py"), ""),
            (("apply", "--cached", "-"), seed.diff),
            (("show", ":src/bug.py"), ""),
            (
                (
                    "rm",
                    "-r",
                    "-q",
                    "-f",
                    "--cached",
                    "--ignore-unmatch",
                    "--",
                    "docs/quality/seeded-defects",
                    "tests/test_bug.py",
                    "tests/test_other.py",
                ),
                "",
            ),
            (("write-tree",), ""),
            (("rm", "-q", "-f", "--cached", "--", "src/bug.py"), ""),
            (("write-tree",), ""),
            (("commit-tree", "base-tree-id", "-m", "Base"), ""),
            (("commit-tree", "head-tree-id", "-p", "base-commit-id", "-m", "Add the file"), ""),
        ]
        assert fake_git.calls == expected


class TestBuildResult:
    """The answer's base, head and lines."""

    def test_result_when_ids_end_with_line_break(self) -> None:
        """base, head and lines when canned ids end with a line break."""
        seed = _make_seed()
        fake_git = _FakeGit(
            answers=[
                "",
                "good text\n",
                "",
                "bad text\n",
                "",
                "head-tree-id\n",
                "",
                "base-tree-id\n",
                "base-commit-id\n",
                "head-commit-id\n",
            ]
        )
        result = seeded_review.build(seed, "origin/main", fake_git)

        assert result.base == "base-commit-id"
        assert result.head == "head-commit-id"
        assert result.lines == seeded_review.defect_lines("good text\n", "bad text\n")


class TestBuildSameText:
    """ValueError when the patch changes nothing."""

    def test_same_good_and_bad_raises_value_error(self) -> None:
        """ValueError and no commit-tree call when texts are identical."""
        seed = _make_seed(diff="--- a/src/bug.py\n+++ b/src/bug.py\n@@ -1 +1 @@\n-old\n+old\n")
        fake_git = _FakeGit(
            answers=[
                "",
                "same text\n",
                "",
                "same text\n",
                "",
            ]
        )
        with pytest.raises(ValueError, match="the patch changes nothing"):
            seeded_review.build(seed, "origin/main", fake_git)

        # No commit-tree calls made
        commit_calls = [c for c in fake_git.calls if c[0][0] == "commit-tree"]
        assert len(commit_calls) == 0


class TestBuildApplyFails:
    """apply raising subprocess.CalledProcessError."""

    def test_apply_raises_called_process_error(self) -> None:
        """It is raised on, and nothing is called after it."""
        seed = _make_seed()

        class _FailGit:
            def __init__(self) -> None:
                self.calls: list[tuple] = []
                self.call_count = 0

            def __call__(self, *args: str, stdin: str = "") -> str:
                self.calls.append((args, stdin))
                self.call_count += 1
                if self.call_count == 3:
                    raise subprocess.CalledProcessError(1, "git apply")
                if self.call_count == 2:
                    return "good text\n"
                return ""

        fake_git = _FailGit()
        with pytest.raises(subprocess.CalledProcessError):
            seeded_review.build(seed, "origin/main", fake_git)

        # Only the first 3 calls were made (read-tree, show good, apply)
        assert fake_git.call_count == 3
