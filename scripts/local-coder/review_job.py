"""The local review step: specs for the reviewer and what its verdict means (spec v2 9.3.1 step 8).

After a code task's branch passes its checks, the queue writes a review task for it. The review
runs as an ordinary queue job (``job: review``) under the Redline persona (``qa-3-redline``) in a
fresh session: it sees the spec, the diff and the check results, never the coder's transcript, and
writes ``review/verdict.md`` in the strict format of ``verdict.py``. The queue then parses it, runs
the probe tests, and either approves the branch for the integrator, sends the task back with the
findings (at most :data:`MAX_REWORK` rounds), or parks it. Pure functions: text in, text or dicts
out. Queue tasks rj1-rj3 write the bodies; the docstrings and constants are the contract (pinned
in ``test_factory_contracts.py``). This file is a protected path.
"""

import re
from collections.abc import Sequence
from typing import Any

REVIEW_PERSONA = "qa-3-redline"
VERDICT_PATH = "review/verdict.md"
"""The one file a review task may write; it is never committed or merged."""
REVIEW_PREFIX = "rv-"
REWORK_SUFFIX = "-rw"
MAX_REWORK = 2
"""Review rounds that send a task back before it parks (spec v2 9.3.1)."""
REVIEW_STEPS = 40
REVIEW_MINUTES = 30
MAX_ID = 64
"""Queue ids are at most 64 characters (``task_queue.ID_RE``)."""


def review_id(task_id: str) -> str:
    """The review task's id: :data:`REVIEW_PREFIX` + ``task_id``, cut to :data:`MAX_ID` chars.

    A cut id that ends in ``-`` loses its trailing dashes.

    Args:
        task_id: The reviewed task's id.

    Returns:
        The review id.
    """
    raw = REVIEW_PREFIX + task_id
    if len(raw) > MAX_ID:
        raw = raw[:MAX_ID]
    while raw.endswith("-"):
        raw = raw[:-1]
    return raw


def review_spec(task_id: str, base: str, title: str, spec_body: str, checks_note: str) -> str:
    """The queue spec of the review task for one code task, as text.

    Front matter, in this order, one key per line: ``id: <review_id(task_id)>``,
    ``job: review``, ``persona: qa-3-redline``, ``priority: 20``, ``steps: 40``,
    ``minutes: 30``, ``data_class: public``, ``depends_on: [<task_id>]``, ``allowed_paths:``
    with the one item ``  - review/verdict.md``, and ``checks:`` with the one item
    ``  - test -s review/verdict.md``. Then the body:

    - ``# Review <task_id>: <title>``
    - ``## Your job``: review the change ``git diff <base>..HEAD`` (run exactly that) against the
      spec below; you did not write it and must not change it. Look for wrong behaviour against
      the spec, missing edge cases, tests that cannot fail, and anything the spec's "Do not"
      forbids. Write probe tests for edge cases the tests leave out.
    - ``## Answer format``: write ``review/verdict.md`` containing one fenced ```` ```json ````
      block with the keys ``verdict`` ("approve" or "changes"), ``findings`` (``file``,
      ``line``, ``severity`` "blocking" or "minor", ``why``) and ``probes`` (``name`` starting
      ``test_``, ``code`` with one test function and its imports). "approve" may carry only minor
      findings.
    - ``## The spec``: ``spec_body`` as given.
    - ``## Check results``: ``checks_note`` as given.

    Args:
        task_id: The code task's id.
        base: The commit the code task was based on (a full or short sha).
        title: The code task's title.
        spec_body: The code task's spec without its front matter.
        checks_note: The queue's note on the checks that passed.

    Returns:
        The spec text, ending with one newline.
    """
    rid = review_id(task_id)
    body = f"""# Review {task_id}: {title}

## Your job

Review the change ``git diff {base}..HEAD`` (run exactly that) against the
spec below; you did not write it and must not change it. Look for wrong behaviour against
the spec, missing edge cases, tests that cannot fail, and anything the spec's "Do not"
forbids. Write probe tests for edge cases the tests leave out.

## Answer format

Write ``review/verdict.md`` containing one fenced ```` ```json ````
block with the keys ``verdict`` ("approve" or "changes"), ``findings`` (``file``,
``line``, ``severity`` "blocking" or "minor", ``why``) and ``probes`` (``name`` starting
``test_``, ``code`` with one test function and its imports). "approve" may carry only minor
findings.

## The spec

{spec_body}

## Check results

{checks_note}
"""
    front = f"""---
id: {rid}
job: review
persona: qa-3-redline
priority: 20
steps: 40
minutes: 30
data_class: public
depends_on: [{task_id}]
allowed_paths:
  - {VERDICT_PATH}
checks:
  - test -s {VERDICT_PATH}
---

"""
    return front + body


def outcome(verdict: Any, probe_failures: int, error: str, rounds: int) -> dict[str, str]:
    """What the queue does after a review.

    ``verdict`` is a ``verdict.Verdict`` or ``None`` when parsing failed, with ``error`` the
    parser's message. Rules, in order:

    1. ``verdict is None``: ``{"action": "retry_review", "note": "verdict unreadable: <error>"}``
       (the review task is retried under the queue's attempt limit).
    2. Not blocking (``verdict.blocks(...)`` is False): ``{"action": "approve", "note":
       "approved with <n> minor findings"}``.
    3. Blocking and ``rounds < MAX_REWORK``: ``{"action": "rework", "note": "<b> blocking
       findings, <p> probe failures"}``.
    4. Otherwise ``{"action": "park", "note": "still blocked after <MAX_REWORK> rounds"}``.

    The function decides blocking itself, by the rule of ``verdict.blocks``: the verdict is
    ``changes``, any finding is ``blocking``, or ``probe_failures > 0``.

    Args:
        verdict: The parsed verdict, or None.
        probe_failures: Probe tests that failed in the sandbox.
        error: The parse error, or "".
        rounds: Rework rounds this task already had.

    Returns:
        ``{"action": ..., "note": ...}``.
    """
    import importlib.util
    from pathlib import Path

    _vpath = Path(__file__).resolve().parent / "verdict.py"
    _vs = importlib.util.spec_from_file_location("verdict", _vpath)
    assert _vs is not None and _vs.loader is not None
    _vm = importlib.util.module_from_spec(_vs)
    _vs.loader.exec_module(_vm)

    # Rule 1: verdict is None
    if verdict is None:
        return {"action": "retry_review", "note": f"verdict unreadable: {error}"}

    # Check if blocking (replicates verdict.blocks logic)
    is_blocking = (
        verdict.verdict == "changes"
        or any(f.severity == "blocking" for f in verdict.findings)
        or probe_failures > 0
    )

    # Rule 2: Not blocking
    if not is_blocking:
        n = len(verdict.findings)
        return {"action": "approve", "note": f"approved with {n} minor findings"}

    # Rule 3: Blocking and rounds < MAX_REWORK
    if rounds < MAX_REWORK:
        b = sum(1 for f in verdict.findings if f.severity == "blocking")
        return {
            "action": "rework",
            "note": f"{b} blocking findings, {probe_failures} probe failures",
        }

    # Rule 4: Otherwise park
    return {"action": "park", "note": f"still blocked after {MAX_REWORK} rounds"}


def _compute_new_id(old_id: str) -> str:
    """Compute the next rework id from the old one, cut to MAX_ID."""
    rw_match = re.search(rf".*{re.escape(REWORK_SUFFIX)}(\d+)$", old_id)
    if rw_match:
        num = int(rw_match.group(1)) + 1
        base = old_id[: -len(REWORK_SUFFIX) - len(rw_match.group(1))]
    else:
        num = 1
        base = old_id
    new_id = f"{base}{REWORK_SUFFIX}{num}"
    if len(new_id) > MAX_ID:
        needed_suffix = len(REWORK_SUFFIX) + len(str(num))
        base = base[: MAX_ID - needed_suffix]
        new_id = f"{base}{REWORK_SUFFIX}{num}"
    return new_id


def _build_new_front(old_id: str, new_id: str, front: str) -> str:
    """Build the new front matter with updated id and replaces."""
    lines = front.split("\n")
    new_lines = []
    skip = False
    for line in lines:
        if line.startswith("replaces:"):
            # Skip this line and any block-list entries following it
            skip = True
            continue
        if skip and line.startswith("  - "):
            # Skip block-list entries belonging to the old replaces key
            continue
        else:
            skip = False
            new_lines.append(line)
    final_lines = []
    for line in new_lines:
        if line.startswith("id:"):
            final_lines.append(f"id: {new_id}")
            final_lines.append(f"replaces: [{old_id}]")
        else:
            final_lines.append(line)
    return "\n".join(final_lines)


def _append_body(spec_text: str, new_spec: str) -> str:
    """Append the original body to the new front matter."""
    body_match = re.search(r"^---\n.*?\n---\n(.*)$", spec_text, re.DOTALL)
    body = body_match.group(1) if body_match else ""
    return new_spec + body.rstrip("\n") + "\n"


def rework_spec(spec_text: str, findings: Sequence[Any], probe_failures: Sequence[str]) -> str:
    """The original spec with a findings section appended, for the next coding round.

    The front matter is unchanged except ``id``, which gains :data:`REWORK_SUFFIX` and the next
    round number (``abc`` -> ``abc-rw1``, ``abc-rw1`` -> ``abc-rw2``), cut to :data:`MAX_ID`
    by shortening the part before the suffix, and a ``replaces: [<old id>]`` line added after
    ``id`` (replacing an existing ``replaces`` line). Appended to the body: ``## Review findings
    to fix``, one bullet per finding ``- <file>:<line> (<severity>): <why>`` in the given order,
    then, if any, ``## Probe tests that failed`` with one bullet per name.

    Args:
        spec_text: The code task's whole spec.
        findings: ``verdict.Finding`` values.
        probe_failures: Names of the failed probe tests.

    Returns:
        The new spec text, ending with one newline.

    Raises:
        ValueError: If ``spec_text`` has no front matter or no ``id``.
    """
    match = re.match(r"^---\n(.*?)\n---\n", spec_text, re.DOTALL)
    if not match:
        raise ValueError("spec_text has no front matter")

    front = match.group(1)
    id_match = re.search(r"^id:\s*(.+)$", front, re.MULTILINE)
    if not id_match:
        raise ValueError("spec_text has no id")

    old_id = id_match.group(1).strip()
    new_id = _compute_new_id(old_id)
    new_front = _build_new_front(old_id, new_id, front)
    new_spec = f"---\n{new_front}\n---\n"
    new_spec = _append_body(spec_text, new_spec)

    if findings:
        new_spec += "## Review findings to fix\n"
        for f in findings:
            new_spec += f"- {f.file}:{f.line} ({f.severity}): {f.why}\n"

    if probe_failures:
        new_spec += "## Probe tests that failed\n"
        for name in probe_failures:
            new_spec += f"- {name}\n"

    return new_spec
