"""Tests for review_fix.fix_spec."""

import importlib
import re
import sys
from pathlib import Path

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))

review_fix = importlib.import_module("review_fix")
work_plan = importlib.import_module("work_plan")
task_queue = importlib.import_module("task_queue")

ORIGINAL_FRONT = {
    "id": "ab1-thing",
    "kind": "feature",
    "risk": "R1",
    "priority": 3,
    "steps": 50,
    "minutes": 30,
    "data_class": "public",
    "gates": ["done:x"],
    "replaces": ["ab0"],
    "red": "true",
    "allowed_paths": ["scripts/local-coder/x.py", "tests/aiplatform/test_x.py"],
    "checks": ["python -m pytest -q tests/aiplatform/test_x.py"],
}

ORIGINAL_BODY = """## Goal

This is the original goal text that should appear in the fix spec.

## Read only these

Only these files should be read.

## Boundaries

Change only the listed files.
"""


def _make_front(spec_text: str) -> dict:
    """Parse front matter from a spec string."""
    return task_queue.parse_front(spec_text)


def test_basic_fix_spec():
    """Test basic fix spec generation."""
    new_id, spec = review_fix.fix_spec(
        task_id="ab1-thing",
        front=ORIGINAL_FRONT,
        body=ORIGINAL_BODY,
        findings="x.py:12: off by one\ny.py:3: wrong value",
        number=1,
    )
    assert new_id == "ab1-thing-f1"
    front = _make_front(spec)
    assert front["id"] == "ab1-thing-f1"
    assert front["kind"] == "fix"
    assert front["depends_on"] == ["ab1-thing"]
    assert front["risk"] == "R1"
    assert front["priority"] == "3"
    assert front["steps"] == "50"
    assert front["minutes"] == "30"
    assert front["data_class"] == "public"
    assert front["allowed_paths"] == [
        "scripts/local-coder/x.py",
        "tests/aiplatform/test_x.py",
    ]
    assert front["checks"] == ["python -m pytest -q tests/aiplatform/test_x.py"]
    # These should be absent
    assert "gates" not in front
    assert "replaces" not in front
    assert "red" not in front


def test_findings_parsing():
    """Test findings are parsed correctly."""
    _new_id, spec = review_fix.fix_spec(
        task_id="ab1-thing",
        front=ORIGINAL_FRONT,
        body=ORIGINAL_BODY,
        findings="x.py:12: off by one\n\n# note\n  y.py:3:   too   many spaces  \n",
        number=1,
    )
    # Check findings appear as bullets
    assert "- x.py:12: off by one" in spec
    assert "- y.py:3: too many spaces" in spec
    # Check under ## Findings
    assert "## Findings" in spec


def test_findings_limit():
    """Test that only MAX_FINDINGS findings are kept."""
    findings_lines = [f"finding {i}" for i in range(25)]
    findings = "\n".join(findings_lines)
    _new_id, spec = review_fix.fix_spec(
        task_id="ab1-thing",
        front=ORIGINAL_FRONT,
        body=ORIGINAL_BODY,
        findings=findings,
        number=1,
    )
    # Should have exactly 20 findings
    count = spec.count("- finding ")
    assert count == 20
    # Finding 20 should not be present
    assert "- finding 20" not in spec


def test_finding_truncation():
    """Test that findings over 300 chars are cut."""
    long_finding = "x" * 400
    _new_id, spec = review_fix.fix_spec(
        task_id="ab1-thing",
        front=ORIGINAL_FRONT,
        body=ORIGINAL_BODY,
        findings=long_finding,
        number=1,
    )
    # The finding should be truncated to 300
    assert f"- {long_finding[:300]}" in spec
    assert long_finding not in spec


def test_no_findings_raises():
    """Test that empty findings raise ValueError."""
    with pytest.raises(ValueError, match="no findings"):
        review_fix.fix_spec(
            task_id="ab1-thing",
            front=ORIGINAL_FRONT,
            body=ORIGINAL_BODY,
            findings="",
            number=1,
        )


def test_only_comments_raises():
    """Test that only comment/blank lines raise ValueError."""
    with pytest.raises(ValueError, match="no findings"):
        review_fix.fix_spec(
            task_id="ab1-thing",
            front=ORIGINAL_FRONT,
            body=ORIGINAL_BODY,
            findings="# comment\n\n# another\n",
            number=1,
        )


def test_number_zero_raises():
    """Test that number < 1 raises ValueError."""
    with pytest.raises(ValueError, match="number must be 1 or more"):
        review_fix.fix_spec(
            task_id="ab1-thing",
            front=ORIGINAL_FRONT,
            body=ORIGINAL_BODY,
            findings="some finding",
            number=0,
        )


def test_number_negative_raises():
    """Test that negative number raises ValueError."""
    with pytest.raises(ValueError, match="number must be 1 or more"):
        review_fix.fix_spec(
            task_id="ab1-thing",
            front=ORIGINAL_FRONT,
            body=ORIGINAL_BODY,
            findings="some finding",
            number=-1,
        )


def test_original_goal_in_spec():
    """Test that the original goal text appears under ## Original goal."""
    _new_id, spec = review_fix.fix_spec(
        task_id="ab1-thing",
        front=ORIGINAL_FRONT,
        body=ORIGINAL_BODY,
        findings="some finding",
        number=1,
    )
    assert "## Original goal" in spec
    assert "This is the original goal text that should appear in the fix spec." in spec


def test_read_only_these_in_spec():
    """Test that ## Read only these text is copied."""
    _new_id, spec = review_fix.fix_spec(
        task_id="ab1-thing",
        front=ORIGINAL_FRONT,
        body=ORIGINAL_BODY,
        findings="some finding",
        number=1,
    )
    assert "## Read only these" in spec
    assert "Only these files should be read." in spec


def test_body_without_goal_and_read_only():
    """Test that a body without those headings gives a spec without those headings."""
    body_no_sections = """## Boundaries

Some boundaries.
"""
    _new_id, spec = review_fix.fix_spec(
        task_id="ab1-thing",
        front=ORIGINAL_FRONT,
        body=body_no_sections,
        findings="some finding",
        number=1,
    )
    assert "## Original goal" not in spec
    assert "## Read only these" not in spec


def test_number_two_gives_f2():
    """Test that number=2 gives -f2 suffix."""
    new_id, _spec = review_fix.fix_spec(
        task_id="ab1-thing",
        front=ORIGINAL_FRONT,
        body=ORIGINAL_BODY,
        findings="some finding",
        number=2,
    )
    assert new_id == "ab1-thing-f2"


def test_long_task_id():
    """Test that a 64-character task id gives a valid new id."""
    long_task_id = "a" * 64
    new_id, _spec = review_fix.fix_spec(
        task_id=long_task_id,
        front=ORIGINAL_FRONT,
        body=ORIGINAL_BODY,
        findings="some finding",
        number=1,
    )
    # The new id should match the pattern
    assert re.match(r"^[a-z0-9][a-z0-9-]{0,63}$", new_id)


def test_boundaries_in_spec():
    """Test that the spec contains work_plan.BOUNDARIES."""
    _new_id, spec = review_fix.fix_spec(
        task_id="ab1-thing",
        front=ORIGINAL_FRONT,
        body=ORIGINAL_BODY,
        findings="some finding",
        number=1,
    )
    assert work_plan.BOUNDARIES in spec


def test_default_values():
    """Test that default values are used when front is missing keys."""
    minimal_front = {"id": "ab1-thing", "kind": "feature"}
    _new_id, spec = review_fix.fix_spec(
        task_id="ab1-thing",
        front=minimal_front,
        body=ORIGINAL_BODY,
        findings="some finding",
        number=1,
    )
    front = _make_front(spec)
    assert front["risk"] == "R1"
    assert front["priority"] == "50"
    assert front["steps"] == "60"
    assert front["minutes"] == "40"
    assert front["data_class"] == "public"


def test_finding_truncation_exact_length():
    """A 400-char finding becomes exactly 300 chars; a 300-char one is kept whole."""
    long_finding = "x" * 400
    short_finding = "y" * 300
    _new_id, spec = review_fix.fix_spec(
        task_id="ab1-thing",
        front=ORIGINAL_FRONT,
        body=ORIGINAL_BODY,
        findings=f"{long_finding}\n{short_finding}",
        number=1,
    )
    # The 400-char finding should be truncated to exactly 300
    truncated = f"- {long_finding[:300]}"
    assert truncated in spec
    assert len(truncated) == 300 + 2  # "- " prefix
    # The 300-char finding should be kept whole
    assert f"- {short_finding}" in spec


def test_goal_truncation():
    """A ## Goal text of 3500 characters is cut to exactly 3000."""
    goal_text = "g" * 3500
    body = f"## Goal\n\n{goal_text}\n\n## Boundaries\n\nSome boundaries."
    _new_id, spec = review_fix.fix_spec(
        task_id="ab1-thing",
        front=ORIGINAL_FRONT,
        body=body,
        findings="some finding",
        number=1,
    )
    assert "## Original goal" in spec
    # The goal text in the spec should be exactly 3000 chars
    goal_section = spec.split("## Original goal\n")[1].split("\n\n")[0]
    assert len(goal_section) == 3000


def test_long_task_id_prefix():
    """A 64-character task id gives a new id whose part before -f1 is exactly the first 58 chars."""
    long_task_id = "a" * 64
    new_id, _spec = review_fix.fix_spec(
        task_id=long_task_id,
        front=ORIGINAL_FRONT,
        body=ORIGINAL_BODY,
        findings="some finding",
        number=1,
    )
    assert new_id == f"{long_task_id[:58]}-f1"


def test_tests_key_copied():
    """Tests are copied when present; when absent there is no tests key."""
    front_with_tests = {**ORIGINAL_FRONT, "tests": ["test_x.py"]}
    _new_id, spec = review_fix.fix_spec(
        task_id="ab1-thing",
        front=front_with_tests,
        body=ORIGINAL_BODY,
        findings="some finding",
        number=1,
    )
    front = _make_front(spec)
    assert front["tests"] == ["test_x.py"]

    front_without_tests = {k: v for k, v in ORIGINAL_FRONT.items() if k != "tests"}
    _new_id2, spec2 = review_fix.fix_spec(
        task_id="ab1-thing",
        front=front_without_tests,
        body=ORIGINAL_BODY,
        findings="some finding",
        number=1,
    )
    front2 = _make_front(spec2)
    assert "tests" not in front2


def test_spec_headings_and_title():
    """The spec has ## Goal, ## Findings, ## Boundaries and the title line."""
    _new_id, spec = review_fix.fix_spec(
        task_id="ab1-thing",
        front=ORIGINAL_FRONT,
        body=ORIGINAL_BODY,
        findings="some finding",
        number=1,
    )
    assert "## Goal" in spec
    assert "## Findings" in spec
    assert "## Boundaries" in spec
    assert "# Fix what the review of ab1-thing found" in spec


def test_findings_on_separate_lines():
    """Findings bullets are on separate lines."""
    _new_id, spec = review_fix.fix_spec(
        task_id="ab1-thing",
        front=ORIGINAL_FRONT,
        body=ORIGINAL_BODY,
        findings="a\nb",
        number=1,
    )
    assert "- a\n- b" in spec


def test_goal_heading_with_trailing_spaces():
    """A ## Goal heading with trailing spaces is still found."""
    body = "## Goal   \n\nSome goal text.\n\n## Boundaries\n\nSome boundaries."
    _new_id, spec = review_fix.fix_spec(
        task_id="ab1-thing",
        front=ORIGINAL_FRONT,
        body=body,
        findings="some finding",
        number=1,
    )
    assert "## Original goal" in spec
    assert "Some goal text." in spec
