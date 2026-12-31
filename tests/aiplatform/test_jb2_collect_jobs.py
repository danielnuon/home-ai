"""The queue takes the jobs Brain left, each once, and says what happened without private text (jb2)."""

import json
import os
from pathlib import Path

import pytest

from tests.aiplatform.test_jb1_read_job import GOOD, _load

jobs = _load("job_requests")
IDS = [f"job-20260102-030405-{number:06x}" for number in range(30)]


@pytest.fixture
def folders(tmp_path: Path) -> tuple[Path, Path]:
    """Brain's outbox and the queue's inbox, both empty."""
    made = tmp_path / "outbox", tmp_path / "inbox"
    for folder in made:
        folder.mkdir()
    return made


def _put(outbox: Path, *ids: str) -> None:
    for job_id in ids:
        (outbox / f"{job_id}.json").write_text(json.dumps(GOOD))


def _names(folder: Path) -> list[str]:
    return sorted(os.listdir(folder))


def _fail(*_args: object, **_kwargs: object) -> None:
    raise OSError("made-up /private/place")


def test_a_good_job_moves_to_the_inbox(folders: tuple[Path, Path]) -> None:
    """The inbox holds the rendered spec, only the Owner can read it, and the outbox is empty."""
    outbox, inbox = folders
    _put(outbox, IDS[0])
    assert jobs.collect_jobs(outbox, inbox, 0) == [f"{IDS[0]}: took a summarize job"]
    spec = inbox / f"{IDS[0]}.md"
    assert spec.read_text() == jobs.render_job(IDS[0], GOOD)
    assert spec.stat().st_mode & 0o777 == 0o600
    assert (_names(outbox), _names(inbox)) == ([], [spec.name])


def test_unknown_names_are_removed_and_not_repeated(folders: tuple[Path, Path]) -> None:
    """A name that isn't a job's is refused; one that starts with a dot is left alone."""
    outbox, inbox = folders
    for name in ("secret.json", "job-1.json", f"{IDS[0]}.txt", IDS[0], f"{IDS[0]}.json.json"):
        (outbox / name).write_text(json.dumps(GOOD))
    (outbox / ".tmp-1").write_text("half")
    assert jobs.collect_jobs(outbox, inbox, 0) == ["refused a job: unknown file name"] * 5
    assert (_names(outbox), _names(inbox)) == ([".tmp-1"], [])


def test_a_bad_file_is_refused_and_removed(
    folders: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The line holds the reader's fixed words; an unreadable file's error is not shown."""
    outbox, inbox = folders
    (outbox / f"{IDS[0]}.json").write_text(json.dumps(GOOD | {"title": ""}))
    (outbox / f"{IDS[1]}.json").symlink_to(inbox)
    assert jobs.collect_jobs(outbox, inbox, 0) == [
        f"{IDS[0]}: refused (bad title)",
        f"{IDS[1]}: refused (unreadable)",
    ]
    monkeypatch.setattr(jobs, "read_job", _fail)
    _put(outbox, IDS[2])
    assert jobs.collect_jobs(outbox, inbox, 0) == [f"{IDS[2]}: refused (unreadable)"]
    assert (_names(outbox), _names(inbox)) == ([], [])


def test_waiting_jobs_hold_back_the_rest(folders: tuple[Path, Path]) -> None:
    """At the limit nothing is touched or said; one below it, one job is taken."""
    outbox, inbox = folders
    _put(outbox, *IDS[:2])
    assert jobs.collect_jobs(outbox, inbox, jobs.MAX_WAITING) == []
    assert len(_names(outbox)) == 2
    assert jobs.collect_jobs(outbox, inbox, 19) == [f"{IDS[0]}: took a summarize job"]
    assert _names(outbox) == [f"{IDS[1]}.json"]
    assert jobs.collect_jobs(outbox, inbox, 0) == [f"{IDS[1]}: took a summarize job"]


def test_at_most_twenty_files_a_pass(folders: tuple[Path, Path]) -> None:
    """Refused files count too, so a full folder can't hold up the queue."""
    outbox, inbox = folders
    for number in range(21):
        (outbox / f"x{number:02}").write_text("")
    assert len(jobs.collect_jobs(outbox, inbox, 0)) == 20
    assert _names(outbox) == ["x20"]


@pytest.mark.parametrize("target", ["fsync", "unlink"])
def test_a_failure_before_the_handover_is_tried_again(
    folders: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch, target: str
) -> None:
    """Neither a spec that wasn't saved nor an outbox file that stays may start a job."""
    outbox, inbox = folders
    _put(outbox, IDS[0])
    with monkeypatch.context() as patch:
        if target == "fsync":
            patch.setattr(jobs.os, "fsync", _fail)
        else:
            patch.setattr(jobs.outbox, "_removed", lambda _: False)
        for _ in range(2):
            lines = jobs.collect_jobs(outbox, inbox, 0)
            assert lines == [f"{IDS[0]}: failed, will try again"]
            assert (_names(outbox), _names(inbox)) == ([f"{IDS[0]}.json"], [])
    assert jobs.collect_jobs(outbox, inbox, 0) == [f"{IDS[0]}: took a summarize job"]


def test_a_failed_rename_is_said_and_never_repeats(
    folders: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The outbox file is already gone then, so the Owner has to start the job again."""
    outbox, inbox = folders
    _put(outbox, IDS[0])
    monkeypatch.setattr(jobs.os, "replace", _fail)
    assert jobs.collect_jobs(outbox, inbox, 0) == [f"{IDS[0]}: failed, start it again"]
    assert (_names(outbox), _names(inbox)) == ([], [])


def test_a_file_left_by_a_crash_is_replaced(folders: tuple[Path, Path], tmp_path: Path) -> None:
    """Also when it is a link: what it points to is not written."""
    outbox, inbox = folders
    other = tmp_path / "other"
    other.write_text("mine")
    (inbox / f".{IDS[0]}.tmp").symlink_to(other)
    _put(outbox, IDS[0])
    assert jobs.collect_jobs(outbox, inbox, 0) == [f"{IDS[0]}: took a summarize job"]
    assert other.read_text() == "mine"
    assert not (inbox / f"{IDS[0]}.md").is_symlink()


def test_folders_named_like_jobs(folders: tuple[Path, Path]) -> None:
    """An empty one goes, a full one stays with a line, and the next job is still taken."""
    outbox, inbox = folders
    for job_id in IDS[:2]:
        (outbox / f"{job_id}.json").mkdir()
    (outbox / f"{IDS[1]}.json" / "x").write_text("")
    _put(outbox, IDS[2])
    lines = jobs.collect_jobs(outbox, inbox, 0)
    assert lines[0].startswith(f"{IDS[0]}: refused (")
    assert lines[1].startswith(f"{IDS[1]}: refused (")
    assert lines[2:] == ["could not remove a file", f"{IDS[2]}: took a summarize job"]
    assert _names(outbox) == [f"{IDS[1]}.json"]


def test_no_outbox_gives_nothing(tmp_path: Path) -> None:
    """Before the folder is installed there is nothing to say."""
    assert jobs.collect_jobs(tmp_path / "missing", tmp_path, 0) == []
