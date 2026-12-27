"""Tests for JobOutbox.start – job admission boundaries and refusal privacy (jb5).

Tests that Brain's job start correctly refuses invalid input while never leaking
a valid job title or instruction into refusal messages, and that the waiting-file
limit is enforced exactly.
"""

import json
import secrets
from pathlib import Path

import pytest

from control_center.backends.errors import ConflictError, RefusedError
from control_center.backends.job_outbox import MAX_WAITING, JobOutbox
from control_center.contract.vault import JobNote, JobStart


def _make_outbox(tmp_path: Path) -> JobOutbox:
    """Create a JobOutbox backed by a temporary folder."""
    folder = tmp_path / "job-requests"
    folder.mkdir()
    return JobOutbox(folder=folder)


def _make_request(
    kind: str = "draft",
    title: str = "Test job",
    instructions: str = "Do the thing",
    notes: list[JobNote] | None = None,
) -> JobStart:
    """Build a JobStart for testing."""
    return JobStart(
        kind=kind,
        title=title,
        instructions=instructions,
        notes=notes or [],
    )


def _write_job_file(
    folder: Path, item_id: str, kind: str, title: str, instructions: str, inputs: list[str]
) -> None:
    """Write a job JSON file to a folder for testing the waiting limit."""
    data = {
        "version": 1,
        "kind": kind,
        "title": title,
        "instructions": instructions,
        "inputs": inputs,
    }
    path = folder / f"{item_id}.json"
    path.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")


# ── RefusedError: blank title ────────────────────────────────────────────


def test_blank_title_raises_refused(tmp_path: Path) -> None:
    """A blank title raises RefusedError."""
    ob = _make_outbox(tmp_path)
    request = _make_request(title="")
    with pytest.raises(RefusedError):
        ob.start(request, [])


def test_whitespace_only_title_raises_refused(tmp_path: Path) -> None:
    """A whitespace-only title raises RefusedError."""
    ob = _make_outbox(tmp_path)
    request = _make_request(title="   ")
    with pytest.raises(RefusedError):
        ob.start(request, [])


# ── RefusedError: blank instructions ─────────────────────────────────────


def test_blank_instructions_raises_refused(tmp_path: Path) -> None:
    """A blank instructions field raises RefusedError."""
    ob = _make_outbox(tmp_path)
    request = _make_request(instructions="")
    with pytest.raises(RefusedError):
        ob.start(request, [])


def test_whitespace_only_instructions_raises_refused(tmp_path: Path) -> None:
    """A whitespace-only instructions field raises RefusedError."""
    ob = _make_outbox(tmp_path)
    request = _make_request(instructions="   ")
    with pytest.raises(RefusedError):
        ob.start(request, [])


# ── RefusedError: triage without notes ───────────────────────────────────


def test_triage_without_notes_raises_refused(tmp_path: Path) -> None:
    """A triage job with no notes raises RefusedError."""
    ob = _make_outbox(tmp_path)
    request = _make_request(kind="triage")
    with pytest.raises(RefusedError):
        ob.start(request, [])


# ── RefusedError: summarize without notes ────────────────────────────────


def test_summarize_without_notes_raises_refused(tmp_path: Path) -> None:
    """A summarize job with no notes raises RefusedError."""
    ob = _make_outbox(tmp_path)
    request = _make_request(kind="summarize")
    with pytest.raises(RefusedError):
        ob.start(request, [])


# ── RefusedError: invalid note paths ─────────────────────────────────────


def test_parent_dir_note_path_raises_refused(tmp_path: Path) -> None:
    """A note path with ../ raises RefusedError."""
    ob = _make_outbox(tmp_path)
    request = _make_request(
        notes=[JobNote(cls="internal", rel="../marker.md")],
    )
    with pytest.raises(RefusedError):
        ob.start(request, [])


def test_txt_extension_note_path_raises_refused(tmp_path: Path) -> None:
    """A note path with .txt extension raises RefusedError."""
    ob = _make_outbox(tmp_path)
    request = _make_request(
        notes=[JobNote(cls="internal", rel="notes/marker.txt")],
    )
    with pytest.raises(RefusedError):
        ob.start(request, [])


def test_system_dir_note_path_raises_refused(tmp_path: Path) -> None:
    """A note path under _system raises RefusedError."""
    ob = _make_outbox(tmp_path)
    request = _make_request(
        notes=[JobNote(cls="internal", rel="_system/marker.md")],
    )
    with pytest.raises(RefusedError):
        ob.start(request, [])


def test_newline_in_note_path_raises_refused(tmp_path: Path) -> None:
    """A note path with a newline raises RefusedError."""
    ob = _make_outbox(tmp_path)
    request = _make_request(
        notes=[JobNote(cls="internal", rel="notes/a\nmarker.md")],
    )
    with pytest.raises(RefusedError):
        ob.start(request, [])


def test_backslash_in_note_path_raises_refused(tmp_path: Path) -> None:
    """A note path with a backslash raises RefusedError."""
    ob = _make_outbox(tmp_path)
    request = _make_request(
        notes=[JobNote(cls="internal", rel="notes\\marker.md")],
    )
    with pytest.raises(RefusedError):
        ob.start(request, [])


# ── Valid job does not leak title/instructions ───────────────────────────


def test_valid_job_title_not_in_refusal(tmp_path: Path) -> None:
    """A valid job title and instruction must not appear in any refusal message.

    We create a job with a distinctive title and instruction, then trigger a
    RefusedError (e.g. by providing an invalid note path) and verify the
    refusal message does not contain the title or instruction.
    """
    ob = _make_outbox(tmp_path)
    secret_title = "SECRET-DISCLOSED-TITLE"
    secret_instructions = "SECRET-DISCLOSED-INSTRUCTIONS"
    request = _make_request(
        kind="draft",
        title=secret_title,
        instructions=secret_instructions,
        notes=[JobNote(cls="internal", rel="../marker.md")],
    )
    try:
        ob.start(request, [])
    except RefusedError as exc:
        msg = str(exc)
        assert secret_title not in msg, f"Title leaked in refusal: {msg}"
        assert secret_instructions not in msg, f"Instructions leaked in refusal: {msg}"


def test_valid_job_with_synthetic_marker_succeeds(tmp_path: Path) -> None:
    """A valid job title and instruction with a synthetic marker must not appear in refusals.

    This test starts a valid draft job with a synthetic marker note and confirms
    the job starts successfully without any refusal.
    """
    ob = _make_outbox(tmp_path)
    request = _make_request(
        kind="draft",
        title="Valid Job Title",
        instructions="Valid instructions here",
        notes=[JobNote(cls="internal", rel="notes/marker.md")],
    )
    result = ob.start(request, [])
    assert isinstance(result, JobStart) or hasattr(result, "id")


# ── MAX_WAITING: 20 files raise ConflictError ────────────────────────────


def test_twenty_waiting_files_raise_conflict(tmp_path: Path) -> None:
    """Exactly 20 non-hidden waiting files raise ConflictError with no change."""
    ob = _make_outbox(tmp_path)
    folder = tmp_path / "job-requests"

    # Pre-populate with exactly MAX_WAITING (20) non-hidden job files
    for i in range(MAX_WAITING):
        _write_job_file(
            folder,
            f"job-20240101-120000-{secrets.token_hex(3)}-{i:06x}",
            "draft",
            f"Existing job {i}",
            f"Instructions for job {i}",
            ["internal:notes/marker.md"],
        )

    # The 21st job should raise ConflictError
    request = _make_request(
        notes=[JobNote(cls="internal", rel="notes/marker.md")],
    )
    with pytest.raises(ConflictError):
        ob.start(request, [])

    # No new file was created
    non_hidden = [f for f in folder.iterdir() if not f.name.startswith(".")]
    assert len(non_hidden) == MAX_WAITING


# ── 19 files permit one more draft, then refuse another ──────────────────


def test_nineteen_permits_one_more_then_refuses(tmp_path: Path) -> None:
    """19 non-hidden waiting files permit one more draft, then refuse another."""
    ob = _make_outbox(tmp_path)
    folder = tmp_path / "job-requests"

    # Pre-populate with 19 non-hidden job files
    for i in range(19):
        _write_job_file(
            folder,
            f"job-20240101-120000-{secrets.token_hex(3)}-{i:06x}",
            "draft",
            f"Existing job {i}",
            f"Instructions for job {i}",
            ["internal:notes/marker.md"],
        )

    # The 20th job should succeed
    request1 = _make_request(
        notes=[JobNote(cls="internal", rel="notes/marker.md")],
    )
    result = ob.start(request1, [])
    assert hasattr(result, "id")

    # The 21st job should now raise ConflictError
    request2 = _make_request(
        notes=[JobNote(cls="internal", rel="notes/marker.md")],
    )
    with pytest.raises(ConflictError):
        ob.start(request2, [])


# ── Dot-files do not count toward MAX_WAITING ─────────────────────────────


def test_dot_files_do_not_count_toward_limit(tmp_path: Path) -> None:
    """Dot-files permit one more draft; they don't count toward MAX_WAITING."""
    ob = _make_outbox(tmp_path)
    folder = tmp_path / "job-requests"

    # Pre-populate with 20 non-hidden files
    for i in range(MAX_WAITING):
        _write_job_file(
            folder,
            f"job-20240101-120000-{secrets.token_hex(3)}-{i:06x}",
            "draft",
            f"Existing job {i}",
            f"Instructions for job {i}",
            ["internal:notes/marker.md"],
        )

    # Add a dot-file (should not count toward MAX_WAITING)
    _write_job_file(
        folder,
        f"job-20240101-120000-{secrets.token_hex(3)}-dot006x",
        "draft",
        "Dot file job",
        "Dot file instructions",
        ["internal:notes/marker.md"],
    )

    # One more draft should still be permitted
    request = _make_request(
        notes=[JobNote(cls="internal", rel="notes/marker.md")],
    )
    result = ob.start(request, [])
    assert hasattr(result, "id")


# ── Files already present retain their bytes ─────────────────────────────


def test_existing_files_retain_bytes(tmp_path: Path) -> None:
    """Files already present retain their bytes after a start attempt."""
    ob = _make_outbox(tmp_path)
    folder = tmp_path / "job-requests"

    # Create a file with known content
    existing_id = f"job-20240101-120000-{secrets.token_hex(3)}-exist006x"
    original_content = json.dumps(
        {
            "version": 1,
            "kind": "draft",
            "title": "Original",
            "instructions": "Original",
            "inputs": ["internal:notes/marker.md"],
        },
        separators=(",", ":"),
    )
    path = folder / f"{existing_id}.json"
    path.write_text(original_content, encoding="utf-8")

    # Start a new job
    request = _make_request(
        notes=[JobNote(cls="internal", rel="notes/marker.md")],
    )
    ob.start(request, [])

    # The existing file must be unchanged
    assert path.read_text(encoding="utf-8") == original_content


# ── Missing folder raises ConflictError ──────────────────────────────────


def test_missing_folder_raises_conflict(tmp_path: Path) -> None:
    """A missing folder raises ConflictError with no folder created."""
    folder = tmp_path / "nonexistent"
    ob = JobOutbox(folder=folder)
    request = _make_request(
        notes=[JobNote(cls="internal", rel="notes/marker.md")],
    )
    with pytest.raises(ConflictError):
        ob.start(request, [])

    # No folder was created
    assert not folder.exists()


# ── Exact exception classes ──────────────────────────────────────────────


def test_raises_exact_refused_error_class(tmp_path: Path) -> None:
    """Raises RefusedError, not a subclass or broad exception."""
    ob = _make_outbox(tmp_path)
    request = _make_request(title="")
    with pytest.raises(RefusedError) as exc_info:
        ob.start(request, [])
    assert type(exc_info.value) is RefusedError


def test_raises_exact_conflict_error_class(tmp_path: Path) -> None:
    """Raises ConflictError, not a subclass or broad exception."""
    folder = tmp_path / "nonexistent"
    ob = JobOutbox(folder=folder)
    request = _make_request(
        notes=[JobNote(cls="internal", rel="notes/marker.md")],
    )
    with pytest.raises(ConflictError) as exc_info:
        ob.start(request, [])
    assert type(exc_info.value) is ConflictError
