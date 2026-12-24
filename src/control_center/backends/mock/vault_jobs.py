"""Starting a note job on mock data: the request is kept in memory and nothing runs."""

from control_center.backends.errors import RefusedError
from control_center.contract.vault import JobStart, JobStarted


class MockVaultJobs:
    """Keeps what was asked, for development and tests."""

    def __init__(self) -> None:
        """Start with no jobs."""
        self.started: list[tuple[JobStart, list[tuple[str, str]]]] = []

    def start(self, request: JobStart, areas: list[tuple[str, str]]) -> JobStarted:
        """Keep the request and answer an id like the real outbox's."""
        if request.kind != "draft" and not request.notes:
            raise RefusedError("Pick at least one note.")
        if request.kind != "triage" and not (
            request.title.strip() and request.instructions.strip()
        ):
            raise RefusedError("Give it a title and say what you want.")
        self.started.append((request, areas))
        return JobStarted(id=f"job-20261217-080000-{len(self.started):06x}")
