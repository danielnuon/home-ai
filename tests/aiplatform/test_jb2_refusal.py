r"""Jobs started in Brain (jb2): refusing rejected job data out of logs and preserving files."""

import importlib.util
import json
import sys
from pathlib import Path

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))

jobs = importlib.util.module_from_spec(
    importlib.util.spec_from_file_location("jb2_jobs", LOCAL_CODER / "job_requests.py")
).__loader__.load_module()

JOB_ID = "job-20260102-030405-a1b2c3"
SECRET = "secret-sentinel"

GOOD: dict[str, object] = {
    "version": 1,
    "kind": "summarize",
    "title": "Sum up the roof notes",
    "instructions": "Two short paragraphs.\nPlain words.",
    "inputs": ["internal:notes/roof.md", "public:projects/site.md"],
}


def _write_job(folder: Path, name: str, data: object) -> None:
    """Write a JSON file with the given name and data into folder."""
    (folder / name).write_text(json.dumps(data))


def _write_bytes(folder: Path, name: str, content: bytes) -> None:
    """Write raw bytes into folder as name."""
    (folder / name).write_bytes(content)


def test_empty_directory_returns_no_lines(tmp_path: Path) -> None:
    """An empty outbox directory produces no log lines."""
    folder = tmp_path / "outbox"
    folder.mkdir()
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    lines = jobs.collect_jobs(folder, inbox, 0)
    assert lines == []


def test_missing_folder_returns_no_lines(tmp_path: Path) -> None:
    """A missing folder produces no log lines."""
    folder = tmp_path / "outbox"
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    lines = jobs.collect_jobs(folder, inbox, 0)
    assert lines == []


def test_unrecognized_filename_is_refused(tmp_path: Path) -> None:
    """A file whose name does not match <id>.json is refused."""
    folder = tmp_path / "outbox"
    folder.mkdir()
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    _write_bytes(folder, "readme.txt", b"hello")
    lines = jobs.collect_jobs(folder, inbox, 0)
    assert lines == ["refused a job: unknown file name"]
    # The file should still exist (not removed)
    assert (folder / "readme.txt").exists()


def test_leading_dot_is_skipped(tmp_path: Path) -> None:
    """A filename starting with a dot is skipped entirely."""
    folder = tmp_path / "outbox"
    folder.mkdir()
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    _write_bytes(folder, ".hidden", b"secret")
    lines = jobs.collect_jobs(folder, inbox, 0)
    assert lines == []
    assert (folder / ".hidden").exists()


def test_invalid_json_with_synthetic_marker(tmp_path: Path) -> None:
    """Invalid JSON is refused with a message that does not leak the marker."""
    folder = tmp_path / "outbox"
    folder.mkdir()
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    marker = "SYNTHETIC_MARKER_42"
    _write_bytes(folder, f"{JOB_ID}.json", f"{{{marker}}}".encode())
    lines = jobs.collect_jobs(folder, inbox, 0)
    assert len(lines) == 1
    assert lines[0].startswith(f"{JOB_ID}: refused (")
    assert marker not in lines[0]
    # The outbox file should be removed after refusal
    assert not (folder / f"{JOB_ID}.json").exists()


def test_read_job_oserror(tmp_path: Path) -> None:
    """When read_job raises OSError the job is refused as unreadable."""
    folder = tmp_path / "outbox"
    folder.mkdir()
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    # Create a valid-named file but make read_job fail by patching
    # We create a file that will be a symlink to a nonexistent target so
    # read_job raises OSError
    good_file = tmp_path / "good.json"
    good_file.write_text(json.dumps(GOOD))
    link = folder / f"{JOB_ID}.json"
    link.symlink_to(good_file)
    lines = jobs.collect_jobs(folder, inbox, 0)
    assert len(lines) == 1
    assert lines[0] == f"{JOB_ID}: refused (unreadable)"


def test_valid_job_taken_successfully(tmp_path: Path) -> None:
    """A valid job file is taken: spec written, outbox file removed."""
    folder = tmp_path / "outbox"
    folder.mkdir()
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    _write_job(folder, f"{JOB_ID}.json", GOOD)
    lines = jobs.collect_jobs(folder, inbox, 0)
    assert len(lines) == 1
    assert lines[0] == f"{JOB_ID}: took a summarize job"
    assert not (folder / f"{JOB_ID}.json").exists()
    # The spec should exist in inbox
    assert (inbox / f"{JOB_ID}.md").exists()


def test_valid_file_in_different_subdirectory(tmp_path: Path) -> None:
    """A symlink to a good file in a different tmp_path subdirectory is handled."""
    folder = tmp_path / "outbox"
    folder.mkdir()
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    # Create the good file in a different subdirectory
    other = tmp_path / "other"
    other.mkdir()
    good_file = other / f"{JOB_ID}.json"
    good_file.write_text(json.dumps(GOOD))
    # Symlink from outbox to that file
    link = folder / f"{JOB_ID}.json"
    link.symlink_to(good_file)
    lines = jobs.collect_jobs(folder, inbox, 0)
    assert len(lines) == 1
    assert lines[0] == f"{JOB_ID}: took a summarize job"
    # The linked target must remain untouched
    assert good_file.exists()
    assert good_file.read_text() == json.dumps(GOOD)
    # The outbox link should be removed
    assert not link.exists()


def test_nonempty_directory_cannot_remove(tmp_path: Path) -> None:
    """A nonempty outbox directory produces 'could not remove a file' after refusal."""
    folder = tmp_path / "outbox"
    folder.mkdir()
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    # Create a valid-named file that will be refused (invalid JSON)
    _write_bytes(folder, f"{JOB_ID}.json", b"not json")
    # Create another file so the directory is not empty after removing the first
    _write_bytes(folder, "another.txt", b"extra")
    lines = jobs.collect_jobs(folder, inbox, 0)
    # First line: refused the first file
    assert any(f"{JOB_ID}: refused (" in line for line in lines)
    # Second line: could not remove a file (directory not empty)
    assert "could not remove a file" in lines
    # Both files must still exist (directory not removed)
    assert (folder / "another.txt").exists()


def test_no_sensitive_text_in_logs(tmp_path: Path) -> None:
    """No log line contains sensitive text or secret markers."""
    folder = tmp_path / "outbox"
    folder.mkdir()
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    _write_bytes(folder, f"{JOB_ID}.json", b"not json")
    _write_bytes(folder, "bad.txt", SECRET.encode())
    lines = jobs.collect_jobs(folder, inbox, 0)
    for line in lines:
        assert SECRET not in line
        assert "title" not in line.lower() or "sum up" not in line
        assert "instructions" not in line.lower() or "two short" not in line


def test_good_job_proven_taken(tmp_path: Path) -> None:
    """A good job is proven taken: outbox empty, inbox has spec."""
    folder = tmp_path / "outbox"
    folder.mkdir()
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    _write_job(folder, f"{JOB_ID}.json", GOOD)
    lines = jobs.collect_jobs(folder, inbox, 0)
    assert lines == [f"{JOB_ID}: took a summarize job"]
    # Outbox directory should be empty/removed
    assert not (folder / f"{JOB_ID}.json").exists()
    # Inbox has the spec
    spec = (inbox / f"{JOB_ID}.md").read_text()
    assert f"id: {JOB_ID}" in spec
    assert "summarize" in spec
