r"""Jobs started in Brain (jb2): collect_jobs retry boundaries on filesystem errors.

Tests that collect_jobs has safe retry boundaries when writing the staged spec,
removing the outbox file, or renaming the spec to its final name.
"""

import importlib.util
import json
import os
import sys
from pathlib import Path
from types import ModuleType

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))


def _load(name: str) -> ModuleType:
    """Load a queue script by path (the folder is not a package)."""
    spec = importlib.util.spec_from_file_location(f"jb2_{name}", LOCAL_CODER / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


jobs = _load("job_requests")

JOB_ID = "job-20260102-030405-a1b2c3"

GOOD_JOB: dict[str, object] = {
    "version": 1,
    "kind": "summarize",
    "title": "Sum up the roof notes",
    "instructions": "Two short paragraphs.\nPlain words.",
    "inputs": ["internal:notes/roof.md", "public:projects/site.md"],
}


def _write_job(folder: Path, job: dict[str, object]) -> Path:
    """Write a job JSON file into the outbox folder."""
    path = folder / f"{JOB_ID}.json"
    path.write_bytes(json.dumps(job).encode())
    return path


def test_collect_jobs_success(tmp_path: Path) -> None:
    """A good summarize job is collected and the inbox spec appears."""
    folder = tmp_path / "outbox"
    folder.mkdir()
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    _write_job(folder, GOOD_JOB)
    lines = jobs.collect_jobs(folder, inbox, 0)
    assert lines == [f"{JOB_ID}: took a summarize job"]
    assert (inbox / f"{JOB_ID}.md").exists()
    assert not (folder / f"{JOB_ID}.json").exists()


def test_collect_jobs_oserror_fsync(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """OSError on os.fsync keeps the outbox file and gives retry log."""
    folder = tmp_path / "outbox"
    folder.mkdir()
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    job_path = _write_job(folder, GOOD_JOB)

    with monkeypatch.context() as mp:
        call_count = [0]

        def _fail_fsync(fd: int) -> None:
            call_count[0] += 1
            raise OSError("simulated fsync failure")

        mp.setattr("os.fsync", _fail_fsync)
        lines = jobs.collect_jobs(folder, inbox, 0)

    assert call_count[0] >= 1
    assert lines == [f"{JOB_ID}: failed, will try again"]
    assert job_path.exists()
    assert not any(p.name.startswith(".") for p in inbox.iterdir())


def test_collect_jobs_oserror_unlink(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """OSError on os.unlink for the outbox file keeps it and gives retry log."""
    folder = tmp_path / "outbox"
    folder.mkdir()
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    job_path = _write_job(folder, GOOD_JOB)
    original_unlink = os.unlink

    with monkeypatch.context() as mp:
        call_count = [0]

        def _fail_unlink(path: os.PathLike[str] | str) -> None:
            call_count[0] += 1
            if Path(path).name == f"{JOB_ID}.json":
                raise OSError("simulated unlink failure")
            original_unlink(path)

        mp.setattr("os.unlink", _fail_unlink)
        lines = jobs.collect_jobs(folder, inbox, 0)

    assert call_count[0] >= 1
    assert lines == [f"{JOB_ID}: failed, will try again"]
    assert job_path.exists()
    assert not any(p.name.startswith(".") for p in inbox.iterdir())


def test_collect_jobs_oserror_rename(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """OSError on os.rename for the final rename gives start-again log."""
    folder = tmp_path / "outbox"
    folder.mkdir()
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    job_path = _write_job(folder, GOOD_JOB)
    original_rename = os.rename

    with monkeypatch.context() as mp:
        call_count = [0]

        def _fail_rename(
            src: os.PathLike[str] | str,
            dst: os.PathLike[str] | str,
            *args: object,
            **kwargs: object,
        ) -> None:
            call_count[0] += 1
            if Path(dst).name == f"{JOB_ID}.md":
                raise OSError("simulated rename failure")
            original_rename(src, dst, *args, **kwargs)

        mp.setattr("os.rename", _fail_rename)
        lines = jobs.collect_jobs(folder, inbox, 0)

    assert call_count[0] >= 1
    assert lines == [f"{JOB_ID}: failed, start it again"]
    assert not (inbox / f"{JOB_ID}.md").exists()
    assert not job_path.exists()
    assert not any(p.name.startswith(".") for p in inbox.iterdir())


def test_collect_jobs_rename_failure_then_success(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """After rename failure, a subsequent unpatched pass succeeds on retained input."""
    folder = tmp_path / "outbox"
    folder.mkdir()
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    job_path = _write_job(folder, GOOD_JOB)
    original_rename = os.rename

    with monkeypatch.context() as mp:
        call_count = [0]

        def _fail_rename(
            src: os.PathLike[str] | str,
            dst: os.PathLike[str] | str,
            *args: object,
            **kwargs: object,
        ) -> None:
            call_count[0] += 1
            if Path(dst).name == f"{JOB_ID}.md":
                raise OSError("simulated rename failure")
            original_rename(src, dst, *args, **kwargs)

        mp.setattr("os.rename", _fail_rename)
        lines = jobs.collect_jobs(folder, inbox, 0)

    assert call_count[0] >= 1
    assert lines == [f"{JOB_ID}: failed, start it again"]
    assert not (inbox / f"{JOB_ID}.md").exists()
    assert not job_path.exists()

    # Re-create the job for the second pass (rename failure removes the outbox file)
    _write_job(folder, GOOD_JOB)
    lines2 = jobs.collect_jobs(folder, inbox, 0)
    assert lines2 == [f"{JOB_ID}: took a summarize job"]
    assert (inbox / f"{JOB_ID}.md").exists()
    assert not job_path.exists()
