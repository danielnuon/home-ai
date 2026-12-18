"""The local reviewer's verdict format (spec v2 9.3.1 step 8, decision 259).

The reviewer persona reviews a diff in a fresh session and must answer in this strict JSON shape;
anything else is not a review. Its probe tests are run in the sandbox, and a failing probe is a
blocking finding. Pure functions: no files, no clock, no model. Queue tasks vd1-vd2 write the
bodies; the docstrings and constants are the contract (pinned in ``test_factory_contracts.py``).
This file is itself a protected path.
"""

import dataclasses
from typing import NoReturn

VERDICTS = ("approve", "changes")
SEVERITIES = ("blocking", "minor")
MAX_FINDINGS = 30
MAX_PROBES = 10
MAX_WHY = 500
"""Characters in one finding's ``why``."""
MAX_PROBE_CODE = 4000
"""Characters in one probe's ``code``."""
MAX_TEXT = 60_000
"""Characters in the whole reply; a longer reply is refused unread."""
PROBE_NAME = r"^test_[a-z0-9_]{1,60}$"
PROBE_HEADER = '"""Reviewer probe tests (generated; not committed)."""'
"""First line of :func:`probe_module`'s text."""


class VerdictError(ValueError):
    """The reply is not a valid verdict; the message says why."""


@dataclasses.dataclass(frozen=True)
class Finding:
    """One finding: a repo-relative ``file``, a 1-based ``line``, a severity and why."""

    file: str
    line: int
    severity: str
    why: str


@dataclasses.dataclass(frozen=True)
class Probe:
    """One probe test: its function name and its full source (one ``def`` with its imports)."""

    name: str
    code: str


@dataclasses.dataclass(frozen=True)
class Verdict:
    """A parsed verdict."""

    verdict: str
    findings: tuple[Finding, ...]
    probes: tuple[Probe, ...]


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


def parse_verdict(text: str) -> Verdict:
    """Parse the reviewer's reply strictly.

    Refuse a reply longer than :data:`MAX_TEXT`. The JSON is the body of the last fenced block
    that opens with a line exactly ```` ```json ```` and closes with a line exactly ```` ``` ````;
    with no such block, the whole stripped text. It must decode (``json.loads``) to an object
    with exactly the keys ``verdict``, ``findings`` and ``probes``. ``verdict`` is in
    :data:`VERDICTS`. ``findings`` is a list of at most :data:`MAX_FINDINGS` objects with exactly
    ``file`` (a non-empty string that does not start with ``/``, contains no ``..`` part and no
    backslash), ``line`` (an ``int``, not ``bool``, >= 1), ``severity`` (in :data:`SEVERITIES`)
    and ``why`` (a non-empty string of at most :data:`MAX_WHY` characters). ``probes`` is a list
    of at most :data:`MAX_PROBES` objects with exactly ``name`` (matching :data:`PROBE_NAME`,
    unique within the reply) and ``code`` (a string of at most :data:`MAX_PROBE_CODE`
    characters that contains ``def <name>(``). A verdict of ``approve`` with any ``blocking``
    finding is refused as inconsistent.

    Args:
        text: The reviewer's whole reply.

    Returns:
        The verdict.

    Raises:
        VerdictError: Naming the first problem found.
    """
    _ = text
    _not_written("vd1-parse-verdict")


def probe_module(probes: tuple[Probe, ...]) -> str:
    """The probes as one pytest module, in the given order.

    The text is :data:`PROBE_HEADER` as its first line, a blank line, then each probe's
    ``code`` stripped of surrounding blank lines, separated by two blank lines, ending with
    one newline. With no probes, just the header line and a newline.

    Args:
        probes: The verdict's probes.

    Returns:
        The module text.
    """
    _ = probes
    _not_written("vd2-probe-module")


def blocks(verdict: Verdict, probe_failures: int) -> bool:
    """Whether the review blocks the merge.

    True when the verdict is ``changes``, any finding is ``blocking``, or ``probe_failures > 0``.

    Args:
        verdict: The parsed verdict.
        probe_failures: Probe tests that failed in the sandbox.

    Returns:
        Whether it blocks.
    """
    _ = (verdict, probe_failures)
    _not_written("vd2-probe-module")
