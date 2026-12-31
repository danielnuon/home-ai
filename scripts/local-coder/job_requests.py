"""Collects the draft, triage and summary jobs the Owner starts in Brain (spec v2 sections 8.1, 9).

Brain can't write the queue's folder, so it leaves one JSON file per job in :data:`JOB_OUTBOX`
(``src/control_center/backends/job_outbox.py``). This runs as the Owner inside the queue
supervisor. Brain is reachable from the network and the queue is not, so every file is outside
input: it is checked whole, and the job spec is written here from the checked values only.

Brain never picks the persona, the class or the queue settings. A job started here is always
``internal``, runs as :data:`PERSONA`, reads public and internal notes through ``aivault`` and
can only add a note to ``drafts/``; ``aiplatform.jobs`` and ``aivault`` check all of that again.
So the worst a forged file can do is spend model time and leave a draft, and :data:`MAX_WAITING`
bounds that. Standard library only.

The docstrings and constants are the contract (pinned
in ``test_factory_contracts.py``). This file is a protected path.
"""

import contextlib
import json
import os
import re
import unicodedata
from pathlib import Path

import outbox

JOB_OUTBOX = "/var/aiplatform/job-requests"
"""Made by install.sh as ``owner:aiportal 770``: Brain adds files, the queue removes them."""
JOB_ID = r"job-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}"
"""A job id, matched with ``re.fullmatch``; the file is ``<id>.json``."""
KINDS = ("draft", "triage", "summarize")
PERSONA = "po-1-atlas"
"""Runs every job started in Brain; its grants include reading notes and writing drafts."""
INPUT_LINE = r"(public|internal):(areas|projects|notes|drafts|captures)/[^\\]+\.md"
"""One input, matched with ``re.fullmatch``; ``aiplatform.jobs`` checks the path itself."""
MAX_BYTES = 65_536
MAX_TITLE = 120
MAX_INSTRUCTIONS = 4_000
MAX_INPUTS = 20
MAX_INPUT_CHARS = 1_024
MAX_FILES = 20
"""The most files handled in one pass; the rest wait for the next."""
MAX_WAITING = 20
"""Brain's jobs waiting or running at once; more stay in the outbox until one ends."""


_KEYS = frozenset({"version", "kind", "title", "instructions", "inputs"})


def _good_text(value: object, most: int, *, newlines: bool = False) -> bool:
    """Whether ``value`` is a string that isn't blank, fits in ``most`` and has plain characters.

    Args:
        value: The value from the file.
        most: The most characters.
        newlines: Whether a newline is allowed.

    Returns:
        False when any check fails.
    """
    if not isinstance(value, str) or not value.strip() or len(value) > most:
        return False
    kinds = map(unicodedata.category, value.replace("\n", "") if newlines else value)
    return not any(kind[0] == "C" or kind in ("Zl", "Zp") for kind in kinds)


def _good_inputs(value: object) -> bool:
    """Whether ``value`` is a list of different, well-formed input lines."""
    if not isinstance(value, list) or len(value) > MAX_INPUTS:
        return False
    if not all(_good_text(line, MAX_INPUT_CHARS) for line in value):
        return False
    whole = all(re.fullmatch(INPUT_LINE, line) and line == line.strip() for line in value)
    return whole and len(set(value)) == len(value)


def read_job(path: Path) -> dict[str, object]:
    r"""One waiting job, checked.

    Opens and reads the file with the same checks as ``outbox.read_checked`` (no link followed,
    a regular file with one name, at most :data:`MAX_BYTES`, strict UTF-8, no repeated JSON key).
    It must be an object with exactly these keys:

    - ``version``: the integer 1, not ``True``;
    - ``kind``: one of :data:`KINDS`;
    - ``title``: 1 to :data:`MAX_TITLE` characters and not blank;
    - ``instructions``: 1 to :data:`MAX_INSTRUCTIONS` characters and not blank;
    - ``inputs``: a list of at most :data:`MAX_INPUTS` different strings, each at most
      :data:`MAX_INPUT_CHARS` characters and a full match of :data:`INPUT_LINE`, equal to itself
      stripped. A ``triage`` or ``summarize`` job needs at least one.

    No string may hold a character for which ``unicodedata.category`` starts with ``C``, ``Zl`` or
    ``Zp`` (control, format, surrogate, unassigned, line and paragraph separators), except
    ``\n`` in ``instructions``.

    Args:
        path: The file.

    Returns:
        The object.

    Raises:
        ValueError: Any check failed. The message is a few fixed words and holds nothing from the
            file; a decoding error is raised again ``from None``.
        OSError: The file can't be opened or read.
    """  # noqa: DOC502, DOC503 the reader raises OSError
    text = outbox._read_text(path)
    try:
        job = json.loads(text, object_pairs_hook=outbox._no_repeats)
    except outbox._RepeatedKeyError:
        raise ValueError("repeated key") from None
    except (ValueError, RecursionError):  # Also Python's own limit on the digits of a number.
        raise ValueError("not valid JSON") from None
    if not isinstance(job, dict) or set(job) != _KEYS:
        raise ValueError("wrong fields")
    if type(job["version"]) is not int or job["version"] != 1:
        raise ValueError("wrong version")
    if job["kind"] not in KINDS:
        raise ValueError("unknown kind")
    if not _good_text(job["title"], MAX_TITLE):
        raise ValueError("bad title")
    if not _good_text(job["instructions"], MAX_INSTRUCTIONS, newlines=True):
        raise ValueError("bad instructions")
    if not _good_inputs(job["inputs"]):
        raise ValueError("bad inputs")
    if job["kind"] != "draft" and not job["inputs"]:
        raise ValueError("no inputs")
    return job


def render_job(job_id: str, job: dict[str, object]) -> str:
    r"""The queue spec for a checked job.

    Front matter, one ``key: value`` line each, in this order: ``id``, ``job`` (the kind),
    ``persona``, ``data_class: internal``, ``title`` (in double quotes, with every ``"`` and
    ``\`` replaced by ``'`` and ``/``, and ``#`` by ``No.``), ``kind: job``, ``risk: R0``,
    ``priority: 2``, ``minutes: 20``. Then a blank line, ``# <title>`` with the same title, a
    blank line, ``## Instructions``, the instructions, and with inputs a blank line,
    ``## Inputs`` and one ``- <input>`` line each. One newline ends the file.

    A line of the instructions that starts with ``#`` gets one space in front, so the text can
    neither end its section nor open an Inputs section. ``aiplatform.jobs.__main__.parse_spec``
    must read back the same kind, title and inputs, and ``spec_check.problems`` must be empty.

    Args:
        job_id: A full match of :data:`JOB_ID`.
        job: What :func:`read_job` returned.

    Returns:
        The spec text.
    """
    kind, title, inputs = job["kind"], str(job["title"]), job["inputs"]
    title = title.replace('"', "'").replace("\\", "/").replace("#", "No.")
    lines = [
        "---",
        f"id: {job_id}",
        f"job: {kind}",
        f"persona: {PERSONA}",
        "data_class: internal",
        f'title: "{title}"',
        "kind: job",
        "risk: R0",
        "priority: 2",
        "minutes: 20",
        "---",
        "",
        f"# {title}",
        "",
        "## Instructions",
    ]
    for line in str(job["instructions"]).split("\n"):
        lines.append(f" {line}" if line.startswith("#") else line)
    if isinstance(inputs, list) and inputs:
        lines += ["", "## Inputs", *(f"- {line}" for line in inputs)]
    return "\n".join(lines) + "\n"


def _write_spec(path: Path, text: str) -> None:
    """Write ``text`` to the new file ``path`` and sync it; a file left by a crash is replaced."""
    path.unlink(missing_ok=True)
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as file:
        file.write(text.encode("utf-8"))
        file.flush()
        os.fsync(file.fileno())


def _take(path: Path, inbox: Path, job_id: str, job: dict[str, object]) -> tuple[str, bool]:
    """Move one checked job into the queue's inbox, in the order :func:`collect_jobs` gives.

    Args:
        path: The outbox file.
        inbox: The queue's ``inbox`` folder.
        job_id: The job's id.
        job: What :func:`read_job` returned.

    Returns:
        What happened, and whether the queue has the job now.
    """
    temporary = inbox / f".{job_id}.tmp"
    said = "failed, will try again"
    try:
        _write_spec(temporary, render_job(job_id, job))
        if outbox._removed(path):
            said = "failed, start it again"
            os.replace(temporary, inbox / f"{job_id}.md")
            return f"took a {job['kind']} job", True
    except OSError:
        pass  # The answer says which step failed; the error's text could name a file
    with contextlib.suppress(OSError):
        temporary.unlink()
    return said, False


def collect_jobs(folder: Path, inbox: Path, waiting: int) -> list[str]:
    """Turn the waiting files into queue specs and say what happened, one line each.

    Names that start with a dot are skipped. At most :data:`MAX_FILES` others are handled, in
    sorted order, and the pass ends without a line once ``waiting`` plus the jobs taken in it is
    :data:`MAX_WAITING`: the rest stay for a later pass, so a job the Owner was told had started
    is never dropped (Brain adds no more than 20 files itself). A name must be ``<id>.json`` with
    the id a full match of :data:`JOB_ID`.

    1. Another name: ``"refused a job: unknown file name"``.
    2. :func:`read_job` fails: ``f"{id}: refused ({message})"`` for a ``ValueError`` and
       ``f"{id}: refused (unreadable)"`` for an ``OSError``.
    3. Otherwise the spec is written to ``inbox/.<id>.tmp`` and synced. Then the outbox file is
       removed, and only then the spec is renamed to ``inbox/<id>.md``:
       ``f"{id}: took a {kind} job"``. In this order a file that can't be removed never starts
       its job again on every pass. An ``OSError`` while writing the spec or removing the file
       removes the temporary file, keeps the outbox file and gives
       ``f"{id}: failed, will try again"``. An ``OSError`` in the rename removes the temporary
       file and gives ``f"{id}: failed, start it again"``.

    After 1 and 2 the outbox file is removed too (an empty folder with ``os.rmdir``; a folder that
    isn't empty stays). When that fails, ``"could not remove a file"`` is added and the pass goes
    on. A missing ``folder`` gives ``[]``. No line holds a title, an
    instruction, an input or an unknown file name.

    Args:
        folder: Brain's job outbox.
        inbox: The queue's ``inbox`` folder.
        waiting: Brain's jobs that are pending or running now.

    Returns:
        One line per file handled, for the queue's log.
    """
    try:
        names = [name for name in os.listdir(folder) if not name.startswith(".")]
    except FileNotFoundError:
        return []
    lines: list[str] = []
    for name in sorted(names)[:MAX_FILES]:
        if waiting >= MAX_WAITING:
            break
        path = folder / name
        job_id = name.removesuffix(".json")
        if job_id == name or not re.fullmatch(JOB_ID, job_id):
            lines.append("refused a job: unknown file name")
        else:
            try:
                job = read_job(path)
            except ValueError as exc:
                lines.append(f"{job_id}: refused ({exc})")
            except OSError:
                lines.append(f"{job_id}: refused (unreadable)")
            else:
                said, taken = _take(path, inbox, job_id, job)
                lines.append(f"{job_id}: {said}")
                waiting += taken
                continue
        if not outbox._removed(path):
            lines.append("could not remove a file")
    return lines
