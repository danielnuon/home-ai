"""Verify Brain requests round trip through the queue reader (jb5).

Tests that JobOutbox.start writes files the queue's read_job accepts, for draft, triage and
summarize kinds, with deduplicated inputs, triage title/instructions substitution, and proper
id generation.
"""

import importlib.util
import re
import sys
from pathlib import Path

import pytest

from control_center.backends.errors import RefusedError
from control_center.backends.job_outbox import TRIAGE_INSTRUCTIONS, TRIAGE_TITLE, JobOutbox
from control_center.contract.vault import JobNote, JobStart

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))

spec = importlib.util.spec_from_file_location("jb5_job_requests", LOCAL_CODER / "job_requests.py")
assert spec is not None and spec.loader is not None
jobs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(jobs)

JOB_ID_PATTERN = jobs.JOB_ID


@pytest.fixture
def outbox(tmp_path: Path) -> JobOutbox:
    """A JobOutbox writing into a temporary folder."""
    return JobOutbox(tmp_path)


def _note(cls: str, rel: str) -> JobNote:
    """Create a JobNote."""
    return JobNote(cls=cls, rel=rel)


class TestDraftRoundTrip:
    """Draft jobs: may have no notes, inputs must match notes exactly."""

    def test_draft_no_notes(self, outbox: JobOutbox, tmp_path: Path) -> None:
        """A draft with no notes produces a job with empty inputs."""
        request = JobStart(kind="draft", title="Draft title", instructions="Draft instructions")
        areas: list[tuple[str, str]] = [("general", "General")]
        job_id = outbox.start(request, areas)

        assert re.fullmatch(JOB_ID_PATTERN, job_id)

        json_files = list(tmp_path.glob("*.json"))
        assert len(json_files) == 1

        job = jobs.read_job(json_files[0])

        assert job["version"] == 1
        assert job["kind"] == "draft"
        assert job["title"] == "Draft title"
        assert job["instructions"] == "Draft instructions"
        assert job["inputs"] == []

    def test_draft_with_notes(self, outbox: JobOutbox, tmp_path: Path) -> None:
        """A draft with notes produces inputs matching the notes."""
        notes = [
            _note("internal", "notes/roof.md"),
            _note("public", "projects/site.md"),
        ]
        request = JobStart(
            kind="draft",
            title="Draft title",
            instructions="Draft instructions",
            notes=notes,
        )
        areas: list[tuple[str, str]] = [("general", "General")]
        job_id = outbox.start(request, areas)

        assert re.fullmatch(JOB_ID_PATTERN, job_id)

        json_files = list(tmp_path.glob("*.json"))
        assert len(json_files) == 1

        job = jobs.read_job(json_files[0])

        assert job["version"] == 1
        assert job["kind"] == "draft"
        assert job["title"] == "Draft title"
        assert job["instructions"] == "Draft instructions"
        assert job["inputs"] == ["internal:notes/roof.md", "public:projects/site.md"]


class TestSummarizeRoundTrip:
    """Summarize jobs: must have at least one input."""

    def test_summarize(self, outbox: JobOutbox, tmp_path: Path) -> None:
        """A summarize job with notes produces inputs from the notes."""
        notes = [
            _note("internal", "notes/roof.md"),
            _note("public", "projects/site.md"),
        ]
        request = JobStart(
            kind="summarize",
            title="Sum up the roof notes",
            instructions="Two short paragraphs.\nPlain words.",
            notes=notes,
        )
        areas: list[tuple[str, str]] = [("general", "General")]
        job_id = outbox.start(request, areas)

        assert re.fullmatch(JOB_ID_PATTERN, job_id)

        json_files = list(tmp_path.glob("*.json"))
        assert len(json_files) == 1

        job = jobs.read_job(json_files[0])

        assert job["version"] == 1
        assert job["kind"] == "summarize"
        assert job["title"] == "Sum up the roof notes"
        assert job["instructions"] == "Two short paragraphs.\nPlain words."
        assert job["inputs"] == ["internal:notes/roof.md", "public:projects/site.md"]

    def test_summarize_deduped_inputs(self, outbox: JobOutbox, tmp_path: Path) -> None:
        """Repeated notes are left out of inputs; order is preserved."""
        notes = [
            _note("internal", "notes/roof.md"),
            _note("public", "projects/site.md"),
            _note("internal", "notes/roof.md"),
        ]
        request = JobStart(
            kind="summarize",
            title="Sum",
            instructions="Instructions",
            notes=notes,
        )
        areas: list[tuple[str, str]] = [("general", "General")]
        job_id = outbox.start(request, areas)

        assert re.fullmatch(JOB_ID_PATTERN, job_id)

        json_files = list(tmp_path.glob("*.json"))
        assert len(json_files) == 1

        job = jobs.read_job(json_files[0])

        assert job["inputs"] == ["internal:notes/roof.md", "public:projects/site.md"]


class TestTriageRoundTrip:
    """Triage jobs: must use TRIAGE_TITLE and TRIAGE_INSTRUCTIONS."""

    def test_triage(self, outbox: JobOutbox, tmp_path: Path) -> None:
        """A triage job replaces title and instructions with TRIAGE constants."""
        notes = [
            _note("public", "notes/roof.md"),
            _note("internal", "projects/site.md"),
        ]
        request = JobStart(
            kind="triage",
            title="My title",
            instructions="My instructions",
            notes=notes,
        )
        areas = [("general", "General"), ("support", "Support")]
        job_id = outbox.start(request, areas)

        assert re.fullmatch(JOB_ID_PATTERN, job_id)

        json_files = list(tmp_path.glob("*.json"))
        assert len(json_files) == 1

        job = jobs.read_job(json_files[0])

        assert job["version"] == 1
        assert job["kind"] == "triage"
        assert job["title"] == TRIAGE_TITLE
        expected_instructions = TRIAGE_INSTRUCTIONS.format(
            areas="- general: General\n- support: Support"
        )
        assert job["instructions"] == expected_instructions
        assert job["inputs"] == ["public:notes/roof.md", "internal:projects/site.md"]


class TestIdUniqueness:
    """Each start call produces a unique id."""

    def test_unique_ids(self, outbox: JobOutbox, tmp_path: Path) -> None:
        """Multiple start calls produce unique ids."""
        request1 = JobStart(kind="draft", title="Title 1", instructions="Instructions 1")
        request2 = JobStart(kind="draft", title="Title 2", instructions="Instructions 2")
        areas: list[tuple[str, str]] = [("general", "General")]

        id1 = outbox.start(request1, areas)
        id2 = outbox.start(request2, areas)

        assert id1 != id2
        assert re.fullmatch(JOB_ID_PATTERN, id1)
        assert re.fullmatch(JOB_ID_PATTERN, id2)


class TestValidation:
    """Validation errors from JobOutbox.start."""

    def test_blank_title(self, outbox: JobOutbox) -> None:
        """A blank title raises RefusedError."""
        request = JobStart(kind="draft", title="", instructions="Instructions")
        areas: list[tuple[str, str]] = [("general", "General")]
        with pytest.raises(RefusedError):
            outbox.start(request, areas)

    def test_blank_instructions(self, outbox: JobOutbox) -> None:
        """A blank instructions raises RefusedError."""
        request = JobStart(kind="draft", title="Title", instructions="")
        areas: list[tuple[str, str]] = [("general", "General")]
        with pytest.raises(RefusedError):
            outbox.start(request, areas)

    def test_triage_without_notes(self, outbox: JobOutbox) -> None:
        """A triage without notes raises RefusedError."""
        request = JobStart(kind="triage", title="Title", instructions="Instructions")
        areas: list[tuple[str, str]] = [("general", "General")]
        with pytest.raises(RefusedError):
            outbox.start(request, areas)

    def test_summarize_without_notes(self, outbox: JobOutbox) -> None:
        """A summarize without notes raises RefusedError."""
        request = JobStart(kind="summarize", title="Title", instructions="Instructions")
        areas: list[tuple[str, str]] = [("general", "General")]
        with pytest.raises(RefusedError):
            outbox.start(request, areas)
