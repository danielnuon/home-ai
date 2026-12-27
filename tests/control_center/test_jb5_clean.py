"""Tests for JobOutbox.start title and instructions cleaning (jb5)."""

import json
from pathlib import Path

import pytest

from control_center.backends.errors import RefusedError
from control_center.backends.job_outbox import JobOutbox
from control_center.contract.vault import JobNote, JobStart


def _make_outbox(tmp_path: Path) -> JobOutbox:
    """Create a JobOutbox backed by a temporary folder."""
    folder = tmp_path / "job-requests"
    folder.mkdir()
    return JobOutbox(folder=folder)


# ── Title cleaning ───────────────────────────────────────────────────────


def test_clean_title_tabs_become_spaces(tmp_path: Path) -> None:
    """Tabs in a title become single spaces."""
    ob = _make_outbox(tmp_path)
    request = JobStart(
        kind="draft",
        title="line1\tline2\tline3",
        instructions="Do it",
        notes=[JobNote(cls="internal", rel="notes/roof.md")],
    )
    result = ob.start(request, [])
    job_file = tmp_path / "job-requests" / f"{result.id}.json"
    data = json.loads(job_file.read_text())
    assert data["title"] == "line1 line2 line3"


def test_clean_title_crlf_becomes_space(tmp_path: Path) -> None:
    """CRLF in a title becomes one space."""
    ob = _make_outbox(tmp_path)
    request = JobStart(
        kind="draft",
        title="line1\r\nline2",
        instructions="Do it",
        notes=[JobNote(cls="internal", rel="notes/roof.md")],
    )
    result = ob.start(request, [])
    job_file = tmp_path / "job-requests" / f"{result.id}.json"
    data = json.loads(job_file.read_text())
    assert data["title"] == "line1 line2"


def test_clean_title_lone_cr_becomes_space(tmp_path: Path) -> None:
    """A lone CR in a title becomes one space."""
    ob = _make_outbox(tmp_path)
    request = JobStart(
        kind="draft",
        title="line1\rline2",
        instructions="Do it",
        notes=[JobNote(cls="internal", rel="notes/roof.md")],
    )
    result = ob.start(request, [])
    job_file = tmp_path / "job-requests" / f"{result.id}.json"
    data = json.loads(job_file.read_text())
    assert data["title"] == "line1 line2"


def test_clean_title_u0085_becomes_space(tmp_path: Path) -> None:
    """U+0085 (NEL) in a title becomes one space."""
    ob = _make_outbox(tmp_path)
    request = JobStart(
        kind="draft",
        title="line1\u0085line2",
        instructions="Do it",
        notes=[JobNote(cls="internal", rel="notes/roof.md")],
    )
    result = ob.start(request, [])
    job_file = tmp_path / "job-requests" / f"{result.id}.json"
    data = json.loads(job_file.read_text())
    assert data["title"] == "line1 line2"


def test_clean_title_u2028_becomes_space(tmp_path: Path) -> None:
    """U+2028 (line separator) in a title becomes one space."""
    ob = _make_outbox(tmp_path)
    request = JobStart(
        kind="draft",
        title="line1\u2028line2",
        instructions="Do it",
        notes=[JobNote(cls="internal", rel="notes/roof.md")],
    )
    result = ob.start(request, [])
    job_file = tmp_path / "job-requests" / f"{result.id}.json"
    data = json.loads(job_file.read_text())
    assert data["title"] == "line1 line2"


def test_clean_title_u2029_becomes_space(tmp_path: Path) -> None:
    """U+2029 (paragraph separator) in a title becomes one space."""
    ob = _make_outbox(tmp_path)
    request = JobStart(
        kind="draft",
        title="line1\u2029line2",
        instructions="Do it",
        notes=[JobNote(cls="internal", rel="notes/roof.md")],
    )
    result = ob.start(request, [])
    job_file = tmp_path / "job-requests" / f"{result.id}.json"
    data = json.loads(job_file.read_text())
    assert data["title"] == "line1 line2"


def test_clean_title_nul_vanishes(tmp_path: Path) -> None:
    """NUL characters vanish from a title."""
    ob = _make_outbox(tmp_path)
    request = JobStart(
        kind="draft",
        title="hel\x00lo",
        instructions="Do it",
        notes=[JobNote(cls="internal", rel="notes/roof.md")],
    )
    result = ob.start(request, [])
    job_file = tmp_path / "job-requests" / f"{result.id}.json"
    data = json.loads(job_file.read_text())
    assert data["title"] == "hello"


def test_clean_title_zero_width_vanishes(tmp_path: Path) -> None:
    """Zero-width spaces vanish from a title."""
    ob = _make_outbox(tmp_path)
    request = JobStart(
        kind="draft",
        title="hel\u200blo",
        instructions="Do it",
        notes=[JobNote(cls="internal", rel="notes/roof.md")],
    )
    result = ob.start(request, [])
    job_file = tmp_path / "job-requests" / f"{result.id}.json"
    data = json.loads(job_file.read_text())
    assert data["title"] == "hello"


def test_clean_title_surrounding_whitespace_stripped(tmp_path: Path) -> None:
    """Surrounding whitespace is stripped from a title."""
    ob = _make_outbox(tmp_path)
    request = JobStart(
        kind="draft",
        title="  hello  ",
        instructions="Do it",
        notes=[JobNote(cls="internal", rel="notes/roof.md")],
    )
    result = ob.start(request, [])
    job_file = tmp_path / "job-requests" / f"{result.id}.json"
    data = json.loads(job_file.read_text())
    assert data["title"] == "hello"


def test_clean_title_non_ascii_word_kept(tmp_path: Path) -> None:
    """A valid non-ASCII word is kept in a title."""
    ob = _make_outbox(tmp_path)
    request = JobStart(
        kind="draft",
        title="café",
        instructions="Do it",
        notes=[JobNote(cls="internal", rel="notes/roof.md")],
    )
    result = ob.start(request, [])
    job_file = tmp_path / "job-requests" / f"{result.id}.json"
    data = json.loads(job_file.read_text())
    assert data["title"] == "café"


# ── Instructions cleaning ────────────────────────────────────────────────


def test_clean_instructions_crlf_becomes_lf(tmp_path: Path) -> None:
    """CRLF in instructions becomes LF."""
    ob = _make_outbox(tmp_path)
    request = JobStart(
        kind="draft",
        title="A title",
        instructions="line1\r\nline2",
        notes=[JobNote(cls="internal", rel="notes/roof.md")],
    )
    result = ob.start(request, [])
    job_file = tmp_path / "job-requests" / f"{result.id}.json"
    data = json.loads(job_file.read_text())
    assert data["instructions"] == "line1\nline2"


def test_clean_instructions_lone_cr_becomes_lf(tmp_path: Path) -> None:
    """A lone CR in instructions becomes LF."""
    ob = _make_outbox(tmp_path)
    request = JobStart(
        kind="draft",
        title="A title",
        instructions="line1\rline2",
        notes=[JobNote(cls="internal", rel="notes/roof.md")],
    )
    result = ob.start(request, [])
    job_file = tmp_path / "job-requests" / f"{result.id}.json"
    data = json.loads(job_file.read_text())
    assert data["instructions"] == "line1\nline2"


def test_clean_instructions_u0085_becomes_lf(tmp_path: Path) -> None:
    """U+0085 in instructions becomes LF."""
    ob = _make_outbox(tmp_path)
    request = JobStart(
        kind="draft",
        title="A title",
        instructions="line1\u0085line2",
        notes=[JobNote(cls="internal", rel="notes/roof.md")],
    )
    result = ob.start(request, [])
    job_file = tmp_path / "job-requests" / f"{result.id}.json"
    data = json.loads(job_file.read_text())
    assert data["instructions"] == "line1\nline2"


def test_clean_instructions_u2028_becomes_lf(tmp_path: Path) -> None:
    """U+2028 in instructions becomes LF."""
    ob = _make_outbox(tmp_path)
    request = JobStart(
        kind="draft",
        title="A title",
        instructions="line1\u2028line2",
        notes=[JobNote(cls="internal", rel="notes/roof.md")],
    )
    result = ob.start(request, [])
    job_file = tmp_path / "job-requests" / f"{result.id}.json"
    data = json.loads(job_file.read_text())
    assert data["instructions"] == "line1\nline2"


def test_clean_instructions_u2029_becomes_lf(tmp_path: Path) -> None:
    """U+2029 in instructions becomes LF."""
    ob = _make_outbox(tmp_path)
    request = JobStart(
        kind="draft",
        title="A title",
        instructions="line1\u2029line2",
        notes=[JobNote(cls="internal", rel="notes/roof.md")],
    )
    result = ob.start(request, [])
    job_file = tmp_path / "job-requests" / f"{result.id}.json"
    data = json.loads(job_file.read_text())
    assert data["instructions"] == "line1\nline2"


def test_clean_instructions_tab_becomes_space(tmp_path: Path) -> None:
    """Tabs in instructions become single spaces."""
    ob = _make_outbox(tmp_path)
    request = JobStart(
        kind="draft",
        title="A title",
        instructions="col1\tcol2",
        notes=[JobNote(cls="internal", rel="notes/roof.md")],
    )
    result = ob.start(request, [])
    job_file = tmp_path / "job-requests" / f"{result.id}.json"
    data = json.loads(job_file.read_text())
    assert data["instructions"] == "col1 col2"


def test_clean_instructions_nul_vanishes(tmp_path: Path) -> None:
    """NUL characters vanish from instructions."""
    ob = _make_outbox(tmp_path)
    request = JobStart(
        kind="draft",
        title="A title",
        instructions="hel\x00lo",
        notes=[JobNote(cls="internal", rel="notes/roof.md")],
    )
    result = ob.start(request, [])
    job_file = tmp_path / "job-requests" / f"{result.id}.json"
    data = json.loads(job_file.read_text())
    assert data["instructions"] == "hello"


def test_clean_instructions_zero_width_vanishes(tmp_path: Path) -> None:
    """Zero-width spaces vanish from instructions."""
    ob = _make_outbox(tmp_path)
    request = JobStart(
        kind="draft",
        title="A title",
        instructions="hel\u200blo",
        notes=[JobNote(cls="internal", rel="notes/roof.md")],
    )
    result = ob.start(request, [])
    job_file = tmp_path / "job-requests" / f"{result.id}.json"
    data = json.loads(job_file.read_text())
    assert data["instructions"] == "hello"


def test_clean_instructions_surrounding_whitespace_stripped(tmp_path: Path) -> None:
    """Surrounding whitespace is stripped from instructions."""
    ob = _make_outbox(tmp_path)
    request = JobStart(
        kind="draft",
        title="A title",
        instructions="  hello  ",
        notes=[JobNote(cls="internal", rel="notes/roof.md")],
    )
    result = ob.start(request, [])
    job_file = tmp_path / "job-requests" / f"{result.id}.json"
    data = json.loads(job_file.read_text())
    assert data["instructions"] == "hello"


def test_clean_instructions_non_ascii_word_kept(tmp_path: Path) -> None:
    """A valid non-ASCII word is kept in instructions."""
    ob = _make_outbox(tmp_path)
    request = JobStart(
        kind="draft",
        title="A title",
        instructions="café",
        notes=[JobNote(cls="internal", rel="notes/roof.md")],
    )
    result = ob.start(request, [])
    job_file = tmp_path / "job-requests" / f"{result.id}.json"
    data = json.loads(job_file.read_text())
    assert data["instructions"] == "café"


# ── Refusals ─────────────────────────────────────────────────────────────


def test_blank_cleaned_title_refused(tmp_path: Path) -> None:
    """A title that becomes blank after cleaning is refused."""
    ob = _make_outbox(tmp_path)
    request = JobStart(
        kind="draft",
        title="\t\r\n  \u0085\u2028\u2029",
        instructions="Do it",
        notes=[JobNote(cls="internal", rel="notes/roof.md")],
    )
    with pytest.raises(RefusedError):
        ob.start(request, [])


def test_blank_cleaned_instructions_refused(tmp_path: Path) -> None:
    """Instructions that become blank after cleaning are refused."""
    ob = _make_outbox(tmp_path)
    request = JobStart(
        kind="draft",
        title="A title",
        instructions="\t\r\n  \u0085\u2028\u2029",
        notes=[JobNote(cls="internal", rel="notes/roof.md")],
    )
    with pytest.raises(RefusedError):
        ob.start(request, [])


def test_overlong_triage_refused(tmp_path: Path) -> None:
    """An overlong fully rendered triage with a valid note and many areas is refused."""
    ob = _make_outbox(tmp_path)
    areas = [(f"area{i}", f"Area Name {i}") for i in range(200)]
    request = JobStart(
        kind="triage",
        title="A title",
        instructions="Do it",
        notes=[JobNote(cls="internal", rel="notes/roof.md")],
    )
    with pytest.raises(RefusedError):
        ob.start(request, areas)


def test_refused_error_without_planted_marker(tmp_path: Path) -> None:
    """RefusedError does not contain a planted marker string."""
    ob = _make_outbox(tmp_path)
    request = JobStart(
        kind="draft",
        title="\t\r\n  \u0085\u2028\u2029",
        instructions="Do it",
        notes=[JobNote(cls="internal", rel="notes/roof.md")],
    )
    marker = "secret-sentinel"
    with pytest.raises(RefusedError) as caught:
        ob.start(request, [])
    assert marker not in str(caught.value)


def test_no_new_files_on_refusal(tmp_path: Path) -> None:
    """No new files are created when a request is refused."""
    folder = tmp_path / "job-requests"
    folder.mkdir()
    ob = JobOutbox(folder=folder)
    request = JobStart(
        kind="draft",
        title="\t\r\n  \u0085\u2028\u2029",
        instructions="Do it",
        notes=[JobNote(cls="internal", rel="notes/roof.md")],
    )
    with pytest.raises(RefusedError):
        ob.start(request, [])
    files = list(folder.iterdir())
    assert len(files) == 0
