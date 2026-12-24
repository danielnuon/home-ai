"""Tests for review_id and review_spec in scripts/local-coder/review_job.py."""

import importlib.util
import sys
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "review_job.py"
_SPEC = importlib.util.spec_from_file_location("review_job_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
rj = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = rj
_SPEC.loader.exec_module(rj)


def _parse(text: str) -> dict:
    """Parse front matter using the queue's parser."""
    sys.path.insert(0, str(_PATH.parent))
    import task_queue

    return task_queue.parse_front(text)


class TestReviewId:
    """Test review_id function."""

    def test_basic(self) -> None:
        """review_id('abc') is 'rv-abc'."""
        assert rj.review_id("abc") == "rv-abc"

    def test_64_char_id(self) -> None:
        """A 64-char id gives a 64-char result starting rv-."""
        result = rj.review_id("a" * 64)
        assert len(result) == 64
        assert result.startswith("rv-")

    def test_cut_trailing_dashes(self) -> None:
        """A cut that would end in - drops the trailing dashes."""
        # rv- (3) + 61 chars = 64, but if the 61st char is '-', it gets dropped
        # task_id = 'a' * 60 + '-' (61 chars), cut to 64: rv- + 61 = 64
        result = rj.review_id("a" * 60 + "-")
        assert not result.endswith("-")

    def test_cut_to_max_id(self) -> None:
        """A long id is cut to MAX_ID."""
        result = rj.review_id("a" * 100)
        assert len(result) <= rj.MAX_ID


class TestReviewSpec:
    """Test review_spec function."""

    def test_parsed_front_matter(self) -> None:
        """review_spec parses with task_queue.parse_front to expected values."""
        spec = rj.review_spec(
            "mu1-changed-lines",
            "abc1234",
            "Write it",
            "## Goal\nX\n",
            "3 checks passed",
        )
        parsed = _parse(spec)
        assert parsed["id"] == "rv-mu1-changed-lines"
        assert parsed["job"] == "review"
        assert parsed["persona"] == "qa-3-redline"
        assert parsed["depends_on"] == ["mu1-changed-lines"]
        assert parsed["allowed_paths"] == ["review/verdict.md"]
        assert parsed["checks"][0] == "test -s review/verdict.md"
        assert len(parsed["checks"]) == 2

    def test_body_content(self) -> None:
        """The body names the diff file and the base, and holds every given text and heading."""
        spec = rj.review_spec(
            "mu1-changed-lines",
            "abc1234",
            "Write it",
            "## Goal\nX\n",
            "3 checks passed",
        )
        assert rj.DIFF_PATH in spec
        assert "commit abc1234." in spec
        assert "git diff" not in spec  # the sandbox has no git
        assert "# Review mu1-changed-lines: Write it" in spec
        assert "## Goal\nX" in spec
        assert "3 checks passed" in spec

        # Four section headings in docstring order
        sections = ["## Your job", "## Answer format", "## The spec", "## Check results"]
        positions = [spec.index(s) for s in sections]
        assert positions == sorted(positions)

    def test_ends_with_one_newline(self) -> None:
        """The text ends with exactly one newline."""
        spec = rj.review_spec(
            "mu1-changed-lines",
            "abc1234",
            "Write it",
            "## Goal\nX\n",
            "3 checks passed",
        )
        assert spec.endswith("\n")
        assert not spec.endswith("\n\n")

    def test_spec_body_with_dash_line(self) -> None:
        """A spec body containing a line --- does not break the front matter."""
        spec = rj.review_spec(
            "mu1-changed-lines",
            "abc1234",
            "Write it",
            "## Goal\n---\nX\n",
            "3 checks passed",
        )
        parsed = _parse(spec)
        assert parsed["id"] == "rv-mu1-changed-lines"
        assert parsed["job"] == "review"
        assert parsed["persona"] == "qa-3-redline"
        assert parsed["depends_on"] == ["mu1-changed-lines"]
        assert parsed["allowed_paths"] == ["review/verdict.md"]
        assert parsed["checks"][0] == "test -s review/verdict.md"
        assert len(parsed["checks"]) == 2


def test_review_target_is_exact_and_valid() -> None:
    """Reject invalid titles, commits and ids before writing a review."""
    import pytest

    for key, sha, title in [
        ("x\njob: code", "abcd", "job"),
        ("a" * 65, "abcd", "job"),
        ("ok", "abc", "job"),
        ("ok", "a" * 41, "job"),
        ("ok", "main", "job"),
        ("ok", "abcd HEAD", "job"),
        ("ok", "abcd", "two\nlines"),
        ("ok", "abcd", "trailing\n"),
    ]:
        with pytest.raises(ValueError):
            rj.review_spec(key, sha, title, "text", "ok")
    for sha in ("abcd", "A" * 40):
        spec = rj.review_spec("x" * 64, sha, "test", "body", "ok\n\n")
        front = _parse(spec)
        assert front["id"] == "rv-" + "x" * 61
        assert front["priority"] == "20"
        assert front["data_class"] == "public"
        assert front["minutes"] == "30"
        assert front["steps"] == "40"
        assert spec.endswith("ok\n")
        assert "Write only review/verdict.md" in spec
        assert f"commit {sha}." in spec
