"""Starting a draft, triage or summary job from Brain (spec v2 sections 8.1 and 9).

Brain may not write the queue's folder, so a started job is one small file in :data:`JOB_OUTBOX`
that the queue checks and turns into a job (``scripts/local-coder/job_requests.py``). Brain sends
only the kind, a title, instructions and which notes to read. The queue picks the persona and the
class. The result is a new note in ``drafts/``, listed on the Quick notes page.

The docstrings and constants are the contract (pinned in
``test_pivot_contracts.py``). The file's shape and limits must match the queue's side.
"""

import json
import os
import re
import secrets
import threading
import unicodedata
from datetime import UTC as _UTC
from datetime import datetime
from pathlib import Path

from control_center.backends.errors import ConflictError, RefusedError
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


_MAX_INSTRUCTIONS = 4_000
_MAX_PATH_CHARS = 1_024
_MAX_FILE_BYTES = 65_536
_NOTE = r"(public|internal):(areas|projects|notes|drafts|captures)/[^\\]+\.md"
"""The queue's ``job_requests.INPUT_LINE``."""


def _refused_char(char: str) -> bool:
    """Whether the queue refuses ``char``: control, format and separator characters."""
    kind = unicodedata.category(char)
    return kind[0] == "C" or kind in ("Zl", "Zp")


def _clean(text: str, line_break: str = "\n") -> str:
    """``text`` as the queue takes it, with every line break replaced by ``line_break``."""
    text = re.sub("\r\n|[\r\x85\u2028\u2029]", "\n", text).replace("\t", " ")
    kept = "".join(char for char in text if char == "\n" or not _refused_char(char))
    return kept.replace("\n", line_break).strip()


def _input(cls: str, rel: str) -> str:
    """The input line for one note.

    Args:
        cls: The note's class.
        rel: Its path in that class's folder.

    Returns:
        The line.

    Raises:
        RefusedError: The queue would refuse it; the message doesn't repeat the path.
    """
    line = f"{cls}:{rel}"
    odd = any(map(_refused_char, line)) or {"", ".", ".."} & set(rel.split("/"))
    if odd or len(line) > _MAX_PATH_CHARS or not re.fullmatch(_NOTE, line):
        raise RefusedError("One of these notes can't be used for a job.")
    return line


class JobOutbox:
    """Writes one file per started job for the queue to pick up."""

    def __init__(self, folder: Path = JOB_OUTBOX) -> None:
        """Write into ``folder``, which must exist.

        Args:
            folder: The job outbox folder.
        """
        self._files = Outbox(folder)
        self._folder = folder
        self._lock = threading.Lock()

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
        """
        title, instructions = _clean(request.title, " "), _clean(request.instructions)
        if request.kind == "triage":
            listed = "\n".join(
                f"- {_clean(slug, ' ')}: {_clean(name, ' ')}" for slug, name in areas
            )
            title, instructions = TRIAGE_TITLE, TRIAGE_INSTRUCTIONS.format(areas=listed)
        if not title:
            raise RefusedError("Give the job a title.")
        if not instructions:
            raise RefusedError("Say what the job should do.")
        if len(instructions) > _MAX_INSTRUCTIONS:
            raise RefusedError("The instructions are too long.")
        inputs = list(dict.fromkeys(_input(note.cls, note.rel) for note in request.notes))
        if request.kind != "draft" and not inputs:
            raise RefusedError("Pick at least one note.")
        job = {
            "version": 1,
            "kind": request.kind,
            "title": title,
            "instructions": instructions,
            "inputs": inputs,
        }
        text = json.dumps(job, ensure_ascii=False, separators=(",", ":"))
        if len(text.encode("utf-8")) > _MAX_FILE_BYTES:
            raise RefusedError("That is too much for one job. Pick fewer notes.")
        job_id = f"job-{datetime.now(_UTC):%Y%m%d-%H%M%S}-{secrets.token_hex(3)}"
        with self._lock:  # Two starts at once must not both see room for one more
            try:
                waiting = sum(not name.startswith(".") for name in os.listdir(self._folder))
            except OSError:
                raise ConflictError(
                    "Brain couldn't reach the queue's folder. Try again in a minute."
                ) from None
            if waiting >= MAX_WAITING:
                raise ConflictError("Too many jobs are waiting. Try again when one has started.")
            self._files._drop(job_id, "json", text)
        return JobStarted(id=job_id)
