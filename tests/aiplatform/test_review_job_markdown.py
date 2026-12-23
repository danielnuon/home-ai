"""Tests for review_job.review_spec Markdown formatting."""

import sys

sys.path.insert(0, "scripts/local-coder")
import review_job


def test_no_double_backticks_after_front_matter():
    """Ensure no double backticks appear after the front matter closing ---."""
    spec = review_job.review_spec("t1", "abcd1234", "T", "body", "ok")
    # Find the closing --- of front matter
    lines = spec.split("\n")
    front_end = None
    for i, line in enumerate(lines):
        if line.strip() == "---" and i > 0:
            front_end = i
            break
    assert front_end is not None, "Could not find closing --- in front matter"
    body_part = "\n".join(lines[front_end + 1 :])
    assert "``" not in body_part, f"Found double backticks in body: {body_part!r}"


def test_single_backticks_for_the_diff_file():
    """Ensure the diff file's path uses single backticks."""
    spec = review_job.review_spec("t1", "abcd1234", "T", "body", "ok")
    assert f"`{review_job.DIFF_PATH}`" in spec


def test_ends_with_exactly_one_newline():
    """Ensure spec ends with exactly one newline."""
    spec = review_job.review_spec("t1", "abcd1234", "T", "body\n", "ok\n")
    assert spec.endswith("\n"), "Spec must end with a newline"
    assert not spec.endswith("\n\n"), "Spec must not end with double newline"
