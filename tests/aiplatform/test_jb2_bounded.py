"""Tests for collect_jobs: ordering, batching, limits and retry (jb2)."""

import importlib.util
import json
import sys
from pathlib import Path

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))

jobs = importlib.util.spec_from_file_location("jb2_jobs", LOCAL_CODER / "job_requests.py")
assert jobs is not None and jobs.loader is not None
module = importlib.util.module_from_spec(jobs)
jobs.loader.exec_module(module)
collect_jobs = module.collect_jobs
render_job = module.render_job
JOB_ID_RE = module.JOB_ID


def _make_id(index: int) -> str:
    """Return a distinct valid job id with a numeric suffix."""
    day = f"2026010{index}"
    time = f"{index:02d}{index:02d}{index:02d}"
    hex_part = f"{index:06x}"
    return f"job-{day}-{time}-{hex_part}"


def _make_job(index: int, kind: str = "summarize") -> dict[str, object]:
    """Return a valid job dict with unique id."""
    return {
        "version": 1,
        "kind": kind,
        "title": f"Job number {index}",
        "instructions": f"Process item {index}.\nDone.",
        "inputs": [f"internal:notes/item{index}.md"],
    }


def _write_job(folder: Path, index: int, kind: str = "summarize") -> Path:
    """Write a valid job json file to folder and return its path."""
    path = folder / f"{_make_id(index)}.json"
    path.write_text(json.dumps(_make_job(index, kind)))
    return path


def _make_waiting_ids(count: int) -> list[str]:
    """Return the ids of files that would be written in reverse order."""
    return [_make_id(i) for i in range(count, 0, -1)]


def _collect(folder: Path, inbox: Path, waiting: int) -> list[str]:
    """Helper to call collect_jobs and return the lines."""
    return collect_jobs(folder, inbox, waiting)


class TestMissingFolder:
    """A missing folder returns an empty list."""

    def test_missing_folder_returns_empty(self, tmp_path: Path) -> None:
        """When the outbox folder does not exist, collect_jobs returns []."""
        missing = tmp_path / "no_such_folder"
        inbox = tmp_path / "inbox"
        inbox.mkdir()
        lines = _collect(missing, inbox, 0)
        assert lines == []


class TestMaxWaitingLimit:
    """At waiting=MAX_WAITING, no pickup or output."""

    def test_at_max_waiting_no_pickup(self, tmp_path: Path) -> None:
        """When waiting equals MAX_WAITING, no jobs are taken and no lines are produced."""
        folder = tmp_path / "outbox"
        folder.mkdir()
        inbox = tmp_path / "inbox"
        inbox.mkdir()
        # Write 3 jobs
        for i in range(1, 4):
            _write_job(folder, i)
        lines = _collect(folder, inbox, module.MAX_WAITING)
        assert lines == []
        assert list(folder.iterdir()) == [folder / f"{_make_id(i)}.json" for i in range(1, 4)]
        assert list(inbox.iterdir()) == []

    def test_below_max_waiting_takes_smallest(self, tmp_path: Path) -> None:
        """One below the limit: only the smallest id is taken."""
        folder = tmp_path / "outbox"
        folder.mkdir()
        inbox = tmp_path / "inbox"
        inbox.mkdir()
        # Write 3 jobs with ids that sort ascending
        for i in range(1, 4):
            _write_job(folder, i)
        lines = _collect(folder, inbox, module.MAX_WAITING - 1)
        assert len(lines) == 1
        smallest_id = _make_id(1)
        assert lines[0] == f"{smallest_id}: took a summarize job"
        # The smallest id file is removed from outbox
        remaining = [f.name for f in folder.iterdir()]
        assert f"{smallest_id}.json" not in remaining
        # The spec is in inbox
        inbox_files = list(inbox.iterdir())
        assert len(inbox_files) == 1
        assert inbox_files[0].name == f"{smallest_id}.md"

    def test_later_pass_takes_next(self, tmp_path: Path) -> None:
        """Take the next on a later pass and verify repeat returns no extra log."""
        folder = tmp_path / "outbox"
        folder.mkdir()
        inbox = tmp_path / "inbox"
        inbox.mkdir()
        for i in range(1, 4):
            _write_job(folder, i)
        # First pass: waiting = MAX_WAITING - 1, takes smallest
        lines1 = _collect(folder, inbox, module.MAX_WAITING - 1)
        smallest_id = _make_id(1)
        assert lines1 == [f"{smallest_id}: took a summarize job"]
        # Second pass: same waiting, takes next smallest
        lines2 = _collect(folder, inbox, module.MAX_WAITING - 1)
        next_id = _make_id(2)
        assert lines2 == [f"{next_id}: took a summarize job"]
        # Third pass: no more to take, no extra log
        lines3 = _collect(folder, inbox, module.MAX_WAITING - 1)
        assert lines3 == []


class TestReverseOrderCreation:
    """Valid summarize JSON in reverse creation order with distinct ids."""

    def test_reverse_order_sorted_first(self, tmp_path: Path) -> None:
        """Files written in reverse order are handled in sorted (ascending) order."""
        folder = tmp_path / "outbox"
        folder.mkdir()
        inbox = tmp_path / "inbox"
        inbox.mkdir()
        # Write in reverse: 5, 4, 3, 2, 1
        for i in reversed(range(1, 6)):
            _write_job(folder, i)
        lines = _collect(folder, inbox, 0)
        expected_ids = [_make_id(i) for i in range(1, 6)]
        expected_lines = [f"{jid}: took a summarize job" for jid in expected_ids]
        assert lines == expected_lines


class TestRenderJobVerification:
    """Assert exact rendered text, final file names."""

    def test_inbox_spec_matches_render_job(self, tmp_path: Path) -> None:
        """The inbox .md file content matches render_job output."""
        folder = tmp_path / "outbox"
        folder.mkdir()
        inbox = tmp_path / "inbox"
        inbox.mkdir()
        index = 1
        job = _make_job(index)
        _write_job(folder, index)
        _collect(folder, inbox, 0)
        expected_id = _make_id(index)
        spec_path = inbox / f"{expected_id}.md"
        assert spec_path.exists()
        spec_text = spec_path.read_text()
        expected_text = render_job(expected_id, job)
        assert spec_text == expected_text

    def test_outbox_file_removed(self, tmp_path: Path) -> None:
        """The original outbox json file is removed after processing."""
        folder = tmp_path / "outbox"
        folder.mkdir()
        inbox = tmp_path / "inbox"
        inbox.mkdir()
        index = 1
        _write_job(folder, index)
        _collect(folder, inbox, 0)
        expected_id = _make_id(index)
        assert not (folder / f"{expected_id}.json").exists()


class TestOneSuccessLinePerAction:
    """One safe success line per action and removal from outbox."""

    def test_single_job_single_line(self, tmp_path: Path) -> None:
        """A single valid job produces exactly one success line."""
        folder = tmp_path / "outbox"
        folder.mkdir()
        inbox = tmp_path / "inbox"
        inbox.mkdir()
        _write_job(folder, 1)
        lines = _collect(folder, inbox, 0)
        assert len(lines) == 1
        assert "took a summarize job" in lines[0]


class TestMaxFilesRefusal:
    """MAX_FILES + 2 unknown files: only first MAX_FILES processed, hidden untouched."""

    def test_unknown_files_sorted_first_max_files(self, tmp_path: Path) -> None:
        """Pass on MAX_FILES + 2 non-hidden unknown file names processes only sorted first MAX_FILES."""
        folder = tmp_path / "outbox"
        folder.mkdir()
        inbox = tmp_path / "inbox"
        inbox.mkdir()
        # Write MAX_FILES + 2 unknown names (not matching JOB_ID pattern)
        for i in range(module.MAX_FILES + 2):
            (folder / f"unknown{i}.json").write_text("{}")
        # Write a hidden file that should be untouched
        (folder / ".hidden.json").write_text("{}")
        lines = _collect(folder, inbox, 0)
        # Should have MAX_FILES refusal lines
        assert len(lines) == module.MAX_FILES
        for line in lines:
            assert line == "refused a job: unknown file name"
        # Hidden file still exists
        assert (folder / ".hidden.json").exists()
        # The two extra unknown files are also removed (refused removal)
        # Actually the first MAX_FILES are removed, but the extra ones
        # beyond MAX_FILES should remain untouched since the pass ends
        # after processing MAX_FILES
        remaining = sorted(f.name for f in folder.iterdir() if not f.name.startswith("."))
        assert len(remaining) == 2
        # Hidden file untouched
        assert (folder / ".hidden.json").exists()


class TestMultipleKinds:
    """Different job kinds produce correct kind in the log line."""

    def test_dkind_in_log(self, tmp_path: Path) -> None:
        """A draft job says 'took a draft job'."""
        folder = tmp_path / "outbox"
        folder.mkdir()
        inbox = tmp_path / "inbox"
        inbox.mkdir()
        _write_job(folder, 1, kind="draft")
        lines = _collect(folder, inbox, 0)
        assert lines[0] == f"{_make_id(1)}: took a draft job"

    def test_triage_kind_in_log(self, tmp_path: Path) -> None:
        """A triage job says 'took a triage job'."""
        folder = tmp_path / "outbox"
        folder.mkdir()
        inbox = tmp_path / "inbox"
        inbox.mkdir()
        _write_job(folder, 1, kind="triage")
        lines = _collect(folder, inbox, 0)
        assert lines[0] == f"{_make_id(1)}: took a triage job"
