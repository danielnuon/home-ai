"""Tests for review_job.rework_spec (task rj3-rework-spec)."""

import importlib.util
import sys
from pathlib import Path

import pytest

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "review_job.py"
_SPEC = importlib.util.spec_from_file_location("review_job_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
rj = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = rj
_SPEC.loader.exec_module(rj)

_TASK_QUEUE_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_TQ_SPEC = importlib.util.spec_from_file_location("task_queue_under_test", _TASK_QUEUE_PATH)
assert _TQ_SPEC is not None and _TQ_SPEC.loader is not None
tq = importlib.util.module_from_spec(_TQ_SPEC)
sys.modules[_TQ_SPEC.name] = tq
_TQ_SPEC.loader.exec_module(tq)


def _make_spec(
    id_: str = "abc",
    allowed_paths: list[str] | None = None,
    body: str = "some code\n",
) -> str:
    """Build a minimal spec text for testing."""
    lines = ["---"]
    lines.append(f"id: {id_}")
    if allowed_paths is not None:
        lines.append(f"allowed_paths: {allowed_paths}")
    lines.append("---")
    lines.append("")
    lines.append(body)
    return "\n".join(lines) + "\n"


def test_id_becomes_rw1_and_replaces_line():
    """Id becomes abc-rw1 and a replaces: [abc] line follows the id line."""
    spec = _make_spec("abc")
    result = rj.rework_spec(spec, [], [])
    lines = result.split("\n")
    # Find the id line in front matter
    id_line = [line for line in lines if line.startswith("id:")]
    assert len(id_line) == 1
    assert id_line[0] == "id: abc-rw1"
    # The line after id should be replaces
    id_idx = lines.index(id_line[0])
    assert lines[id_idx + 1] == "replaces: [abc]"


def test_id_becomes_rw2_with_existing_replaces():
    """abc-rw1 with replaces: [abc] becomes abc-rw2 with replaces: [abc-rw1]."""
    spec = _make_spec("abc-rw1")
    spec = spec.replace("id: abc-rw1", "id: abc-rw1\nreplaces: [abc]")
    result = rj.rework_spec(spec, [], [])
    lines = result.split("\n")
    id_line = [line for line in lines if line.startswith("id:")]
    assert len(id_line) == 1
    assert id_line[0] == "id: abc-rw2"
    id_idx = lines.index(id_line[0])
    assert lines[id_idx + 1] == "replaces: [abc-rw1]"


def test_block_list_replaces_removed():
    """Block-list style replaces is removed and replaced with flow style."""
    spec = _make_spec("abc-rw1")
    spec = spec.replace("id: abc-rw1", "id: abc-rw1\nreplaces:\n  - abc")
    result = rj.rework_spec(spec, [], [])
    lines = result.split("\n")
    # Count replaces lines
    replaces_lines = [line for line in lines if line.startswith("replaces:")]
    assert len(replaces_lines) == 1
    assert replaces_lines[0] == "replaces: [abc-rw1]"
    # No block-list entries should remain
    for line in lines:
        assert not line.startswith("  - abc")
    # Unrelated fields retained
    assert "id: abc-rw2" in result


def test_second_rework_round():
    """A second rework round: abc-rw2 with replaces: [abc-rw1] becomes abc-rw3."""
    spec = _make_spec("abc-rw2")
    spec = spec.replace("id: abc-rw2", "id: abc-rw2\nreplaces: [abc-rw1]")
    result = rj.rework_spec(spec, [], [])
    lines = result.split("\n")
    id_line = [line for line in lines if line.startswith("id:")]
    assert len(id_line) == 1
    assert id_line[0] == "id: abc-rw3"
    id_idx = lines.index(id_line[0])
    assert lines[id_idx + 1] == "replaces: [abc-rw2]"
    # Only one replaces key
    replaces_lines = [line for line in lines if line.startswith("replaces:")]
    assert len(replaces_lines) == 1


def test_unrelated_fields_retained():
    """Unrelated front-matter fields are preserved through rework."""
    spec = _make_spec("abc")
    spec = spec.replace("id: abc", "id: abc\nallowed_paths: [a.py, b.py]\nstatus: open")
    result = rj.rework_spec(spec, [], [])
    assert "allowed_paths: [a.py, b.py]" in result
    assert "status: open" in result
    # Only one replaces key
    lines = result.split("\n")
    replaces_lines = [line for line in lines if line.startswith("replaces:")]
    assert len(replaces_lines) == 1


def test_64_char_id_stays_valid():
    """A 64-char id still gives a valid id of at most 64 chars ending -rw1."""
    long_id = "a" * 60
    spec = _make_spec(long_id)
    result = rj.rework_spec(spec, [], [])
    lines = result.split("\n")
    id_line = [line for line in lines if line.startswith("id:")]
    assert len(id_line) == 1
    new_id = id_line[0].split(" ", 1)[1]
    assert len(new_id) <= 64
    assert new_id.endswith("-rw1")


def test_findings_as_bullets():
    """Findings appear as bullets under ## Review findings to fix."""
    from dataclasses import dataclass

    @dataclass
    class Finding:
        file: str
        line: int
        severity: str
        why: str

    findings = [
        Finding("src/a.py", 3, "blocking", "missing type"),
        Finding("src/b.py", 7, "minor", "style issue"),
    ]
    spec = _make_spec("abc")
    result = rj.rework_spec(spec, findings, [])
    assert "## Review findings to fix" in result
    assert "- src/a.py:3 (blocking): missing type" in result
    assert "- src/b.py:7 (minor): style issue" in result
    # Check order
    idx_a = result.index("src/a.py")
    idx_b = result.index("src/b.py")
    assert idx_a < idx_b


def test_probe_failures_heading():
    """Probe failures add ## Probe tests that failed; with none, absent."""
    spec = _make_spec("abc")
    # With probe failures
    result = rj.rework_spec(spec, [], ["test_foo", "test_bar"])
    assert "## Probe tests that failed" in result
    assert "- test_foo" in result
    assert "- test_bar" in result
    # Without probe failures
    result2 = rj.rework_spec(spec, [], [])
    assert "## Probe tests that failed" not in result2


def test_no_front_matter_or_no_id_raises():
    """A text without front matter, or without id, raises ValueError."""
    # No front matter
    with pytest.raises(ValueError):
        rj.rework_spec("just some text\n", [], [])
    # Front matter but no id
    with pytest.raises(ValueError):
        rj.rework_spec("---\nallowed_paths: [a.py]\n---\n\nbody\n", [], [])


def test_output_parses_and_ends_with_one_newline():
    """Output parses with task_queue.parse_front and ends with one newline."""
    spec = _make_spec("abc")
    result = rj.rework_spec(spec, [], [])
    assert result.endswith("\n")
    assert not result.endswith("\n\n")
    front = tq.parse_front(result)
    assert front["id"] == "abc-rw1"
    assert front["replaces"] == ["abc"]


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "a b",
        "id\nid: two",
        "../outside",
        "-bad",
        "a" * 65,
        "one\u2028id: two",
        "a-rw" + "9" * 60,
    ],
)
def test_bad_or_ambiguous_identity(bad: str) -> None:
    """No output on blank, duplicate or invalid identities or an overflowing suffix."""
    with pytest.raises(ValueError):
        rj.rework_spec(_make_spec(bad), [], [])


def test_queue_lists_survive_another_round() -> None:
    """A comment and different indentation can separate two predecessor items."""
    spec = """---
replaces:
    - a
# old predecessors

 - b
id: abc-rw9
allowed_paths:
  - src/a.py
checks:
  - python -m pytest
---
# Preserve
---
id: extra
"""
    result = rj.rework_spec(spec, [], [])
    assert tq.parse_front(result) == {
        "id": "abc-rw10",
        "replaces": ["abc-rw9"],
        "allowed_paths": ["src/a.py"],
        "checks": ["python -m pytest"],
    }
    assert " - a\n" not in result and " - b\n" not in result
    assert result.endswith("# Preserve\n---\nid: extra\n")


def test_real_boundary_keeps_the_round() -> None:
    """The id limit applies after incrementing the full round suffix."""
    old = "a" * 60 + "-rw9"
    text = rj.rework_spec(_make_spec(old), [], [])
    assert tq.parse_front(text) == {"id": "a" * 59 + "-rw10", "replaces": [old]}


def test_reviewer_text_stays_in_its_bullet() -> None:
    """A multiline reason cannot add another section or a front matter block."""
    from types import SimpleNamespace

    reason = SimpleNamespace(file="a.py", line=1, severity="blocking", why="missing\n## Heading")
    result = rj.rework_spec(_make_spec(), [reason], ["test_x"])
    assert result.endswith(
        "## Review findings to fix\n- a.py:1 (blocking): missing ## Heading\n"
        "## Probe tests that failed\n- test_x\n"
    )


def test_compact_id_and_nonround_suffix() -> None:
    """A valid id with no space after the colon is read exactly as by the queue."""
    for key in ("v2", "x-rw", "x-rwbranch", "2"):
        result = rj.rework_spec(f"---\nid:{key}\n---\n", [], [])
        assert result == f"---\nid: {key}-rw1\nreplaces: [{key}]\n---\n"
        assert tq.parse_front(result)["id"] == f"{key}-rw1"


def test_ambiguous_line_break_outside_id() -> None:
    """The queue would see an extra field in an apparently single-line value."""
    with pytest.raises(ValueError, match="line break"):
        rj.rework_spec("---\nid: x\ntitle: job\u2028id: y\n---\nbody", [], [])
