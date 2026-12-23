"""Starting a draft, triage or summary job from Brain (spec v2 sections 8.1 and 9).

Brain may not write the queue's folder, so a started job is one small file in :data:`JOB_OUTBOX`
that the queue checks and turns into a job (``scripts/local-coder/job_requests.py``). Brain sends
only the kind, a title, instructions and which notes to read. The queue picks the persona and the
class. The result is a new note in ``drafts/``, listed on the Quick notes page.

Queue task jb5 writes the bodies; the docstrings and constants are the contract (pinned in
``test_pivot_contracts.py``). The file's shape and limits must match the queue's side.
"""

from pathlib import Path
from typing import NoReturn

from control_center.backends.outbox import Outbox
from control_center.contract.vault import JobStart, JobStarted

JOB_OUTBOX = Path("/var/aiplatform/job-requests")
"""Made by install.sh as ``owner:aiportal 770``: Brain adds files, the queue removes them."""
MAX_WAITING = 20
"""Files the queue hasn't taken yet; Brain refuses to add more."""
TRIAGE_TITLE = "Where this note goes"
TRIAGE_INSTRUCTIONS = (
    "For each input, suggest where it goes. Name one area from the list, say whether it is a "
    "note, a task or a project, give a due date only if the text states one, and name one next "
    "action. If nothing fits, say so.\n\nAreas:\n{areas}"
)
"""What a triage job is told; ``{areas}`` is one ``- slug: Name`` line per internal area."""


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


class JobOutbox:
    """Writes one file per started job for the queue to pick up."""

    def __init__(self, folder: Path = JOB_OUTBOX) -> None:
        """Write into ``folder``, which must exist.

        Args:
            folder: The job outbox folder.
        """
        self._files = Outbox(folder)
        self._folder = folder

    def start(self, request: JobStart, areas: list[tuple[str, str]]) -> JobStarted:
        r"""Leave one job for the queue.

        For a ``triage`` job the title and instructions of the request are not used:
        :data:`TRIAGE_TITLE` and :data:`TRIAGE_INSTRUCTIONS` are, filled with ``areas``. Otherwise
        both must be non-blank after cleaning. Cleaning: every line break (``\r\n``, a lone
        ``\r``, U+0085, U+2028, U+2029) becomes ``\n``, or one space in a title; a tab becomes
        one space; any other character the queue refuses (see ``job_requests.read_job``) is
        removed; then the text is stripped.

        The id is ``job-`` + the UTC time as ``YYYYMMDD-HHMMSS`` + ``-`` + 6 random hex digits.
        The file ``<id>.json`` holds compact JSON with ``version`` 1, ``kind``, ``title``,
        ``instructions`` and ``inputs`` (``<class>:<rel>`` each, repeats left out), written as
        ``Outbox`` writes its files.

        Args:
            request: What the Owner asked for.
            areas: Slug and name of each internal area.

        Returns:
            The job's id.

        Raises:
            RefusedError: Blank title or instructions, instructions over 4,000
                characters once the areas are filled in, a triage or summary without notes, or a
                note path the queue would refuse.
            ConflictError: :data:`MAX_WAITING` files are already waiting, or the folder can't be
                read or written.
        """  # noqa: DOC502 the queue task writing the body raises it
        _ = request, areas
        _not_written("jb5-brain-job-outbox")
