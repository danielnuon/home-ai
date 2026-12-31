"""A job started in Brain becomes one file that the queue accepts, or is refused in plain words (jb5)."""

import json
import re
from pathlib import Path

import pytest

from control_center.backends import job_outbox
from control_center.backends.errors import ConflictError, RefusedError
from control_center.contract.vault import JobNote, JobStart
from tests.aiplatform.test_jb1_read_job import _load

queue = _load("job_requests")
AREAS = [("home-yard", "Home and yard"), ("work", "Work")]
NOTE = JobNote(cls="internal", rel="notes/roof.md")


def _start(folder: Path, kind: str = "draft", **fields: object) -> dict[str, object]:
    """Start one job and read its file with the queue's own reader."""
    asked = {"title": "Roof", "instructions": "Sum it up.", "notes": [NOTE]} | fields
    started = job_outbox.JobOutbox(folder).start(JobStart(kind=kind, **asked), AREAS)
    assert re.fullmatch(queue.JOB_ID, started.id)
    return queue.read_job(folder / f"{started.id}.json")


@pytest.mark.parametrize("kind", ["draft", "summarize"])
def test_the_queue_accepts_what_was_asked(tmp_path: Path, kind: str) -> None:
    """The file holds the kind, both texts and each note once, in the order picked."""
    other = JobNote(cls="public", rel="projects/site.md")
    assert _start(tmp_path, kind, notes=[NOTE, other, NOTE]) == {
        "version": 1,
        "kind": kind,
        "title": "Roof",
        "instructions": "Sum it up.",
        "inputs": ["internal:notes/roof.md", "public:projects/site.md"],
    }


def test_triage_uses_brains_own_words(tmp_path: Path) -> None:
    """The title and instructions sent are dropped; each area has its line."""
    job = _start(tmp_path, "triage", title="secret", instructions="secret")
    assert job["title"] == job_outbox.TRIAGE_TITLE
    assert "secret" not in json.dumps(job)
    assert str(job["instructions"]).endswith("\n- home-yard: Home and yard\n- work: Work")


def test_an_area_name_stays_on_its_line(tmp_path: Path) -> None:
    """A line break in a name can't add a line of instructions."""
    request = JobStart(kind="triage", notes=[NOTE])
    started = job_outbox.JobOutbox(tmp_path).start(request, [("a", "One\nTwo {areas}")])
    job = queue.read_job(tmp_path / f"{started.id}.json")
    assert job["instructions"].endswith("\n- a: One Two {areas}")


def test_two_jobs_give_two_files(tmp_path: Path) -> None:
    """Also within one second."""
    _start(tmp_path)
    _start(tmp_path)
    assert len(list(tmp_path.iterdir())) == 2


def test_text_is_cleaned_to_what_the_queue_takes(tmp_path: Path) -> None:
    """Every kind of line break is kept as one, or as a space in the title; the rest goes."""
    text = " a\tb\r\nc\rd\u2028e\u2029f\x85g\u200b\x00h\n"
    job = _start(tmp_path, title=text, instructions=text)
    assert job["title"] == "a b c d e f gh"
    assert job["instructions"] == "a b\nc\nd\ne\nf\ngh"


@pytest.mark.parametrize(
    ("kind", "fields"),
    [
        ("draft", {"title": "\u200b \n"}),
        ("draft", {"instructions": "\t\x00"}),
        ("triage", {"notes": []}),
        ("summarize", {"notes": []}),
        *(
            ("draft", {"notes": [JobNote(cls="internal", rel=rel)]})
            for rel in (
                "../secret.md",
                "notes/../secret.md",
                "notes//secret.md",
                "notes/secret.txt",
                "_system/secret.md",
                "notes/secret\nb.md",
                "notes/secret\u200b.md",
                "notes/secret\\b.md",
                f"notes/{'s' * 1010}.md",
            )
        ),
    ],
)
def test_what_the_queue_would_refuse_is_refused_here(
    tmp_path: Path, kind: str, fields: dict[str, object]
) -> None:
    """Nothing is written and the path isn't in the message."""
    with pytest.raises(RefusedError) as refused:
        _start(tmp_path, kind, **fields)
    assert "secret" not in str(refused.value)
    assert list(tmp_path.iterdir()) == []


def test_too_much_text_is_refused(tmp_path: Path) -> None:
    """Areas that make the instructions too long, and paths that make the file too large."""
    long_areas = [(f"a{number}", "x" * 100) for number in range(40)]
    with pytest.raises(RefusedError, match="too long"):
        job_outbox.JobOutbox(tmp_path).start(JobStart(kind="triage", notes=[NOTE]), long_areas)
    wide = [JobNote(cls="internal", rel=f"notes/{n:02}{'😀' * 1000}.md") for n in range(20)]
    with pytest.raises(RefusedError, match="fewer notes"):
        _start(tmp_path, notes=wide)
    assert list(tmp_path.iterdir()) == []


def test_a_full_or_missing_folder_is_a_conflict(tmp_path: Path) -> None:
    """Twenty waiting files are the most; hidden ones don't count."""
    for number in range(19):
        (tmp_path / f"x{number}").write_text("")
    (tmp_path / ".tmp-1").write_text("")
    _start(tmp_path)
    with pytest.raises(ConflictError, match="Too many"):
        _start(tmp_path)
    assert len(list(tmp_path.iterdir())) == 21
    with pytest.raises(ConflictError, match="couldn't reach"):
        _start(tmp_path / "missing")
