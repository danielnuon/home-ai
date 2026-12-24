"""One pass of the factory's back end: merge what is approved, then check an install (spec 9.3).

The integrator and the validator are finished programs that nothing starts. A LaunchAgent runs
this file every ten minutes as the Owner. It ships **switched off**: without the Owner's
:data:`SWITCH` file it does nothing at all. Turning it on also needs branch protection on ``main``
and the integrator's token, which are the Owner's steps (P-6 in the v2 spec).

``main_watch.response`` still needs a reader of ``main``'s CI history, so :func:`run` refuses to
merge while ``main``'s newest commit is not green.

Queue tasks fw1-fw2 write the bodies; the docstrings and constants are the contract (pinned in
``test_factory_contracts.py``). This file is a protected path.
"""

import json
import re
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import NoReturn

SWITCH = "factory.enabled"
"""The file in the queue folder that turns the pass on; its content is not read."""
REPO = "danielnuon/home-ai"
"""The repository the integrator merges in."""
PATTERNS = "config/factory/protected_paths.txt"
"""The protected list, relative to the queue's checkout of ``main``."""

Git = Callable[[Sequence[str]], str]
"""Runs ``git`` with the given arguments in the checkout and returns stripped output; raises
``OSError`` when git fails."""


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


def due_validation(queue: Path, installed: str, git: Git) -> str | None:
    """The ``main`` commit to validate the installed release against, or None when not due.

    Due when ``installed`` is a 40-digit lowercase hex commit id and differs from the
    ``installed`` field of ``queue/validation.json``. A missing, unreadable or malformed file
    counts as different. When due, ``git(["fetch", "-q", "origin",
    "+refs/heads/main:refs/remotes/origin/main"])`` runs first, because a stale ``origin/main``
    would record a mismatch that is never checked again; its ``OSError`` propagates, so the next
    pass tries again. The answer is ``installed`` itself when
    ``git(["merge-base", "--is-ancestor", installed, "origin/main"])`` succeeds, because ``main``
    may have moved on since the install; otherwise it is ``git(["rev-parse", "origin/main"])``,
    which makes the validator report the mismatch.

    Args:
        queue: The queue folder.
        installed: The installed release's commit, ``""`` when unknown.
        git: Runs git.

    Returns:
        The full commit id for the validator's ``--main-sha``, or None.

    Raises:
        OSError: The fetch or ``rev-parse`` failed.
    """
    if not re.fullmatch(r"[0-9a-f]{40}", installed):
        return None

    try:
        with open(queue / "validation.json") as fh:
            data = json.load(fh)
        if not isinstance(data, dict):
            pass  # malformed → due
        elif "installed" not in data:
            pass  # missing field → due
        elif data["installed"] != installed:
            pass  # differs → due
        else:
            return None  # same → not due
    except (OSError, json.JSONDecodeError, ValueError):
        pass  # missing, unreadable, or malformed → due

    try:
        git(["fetch", "-q", "origin", "+refs/heads/main:refs/remotes/origin/main"])
    except OSError:
        raise

    try:
        git(["merge-base", "--is-ancestor", installed, "origin/main"])
    except OSError:
        return git(["rev-parse", "origin/main"])

    return installed


def run(  # noqa: PLR0913,PLR0917 each collaborator is injected so tests need no network
    queue: Path,
    checkout: Path,
    installed: str,
    git: Git,
    main_green: Callable[[], bool],
    integrate: Callable[[Sequence[str]], int],
    validate: Callable[[Sequence[str]], int],
) -> list[str]:
    """One pass; returns the lines to log.

    1. No regular file ``queue / SWITCH`` (a symbolic link doesn't count): return
       ``["factory: off"]`` and call nothing else.
    2. ``main_green()`` false, or raising ``Exception``: the line is
       ``"integrate: skipped, main is not green"`` and ``integrate`` is not called. Otherwise
       call ``integrate(["--repo", REPO, "--status", str(queue / "status.json"), "--ledger",
       str(queue / "ledger.json"), "--patterns", str(checkout / PATTERNS)])``. The line is
       ``"integrate: ok"`` for 0 and ``"integrate: failed"`` for any other code or an
       ``Exception``. ``--allow-r1`` is never passed.
    3. Whatever happened in 2, :func:`due_validation`. When it gives a commit, call
       ``validate(["--queue", str(queue), "--main-sha", sha])``; the line is ``"validate: ok"``
       for 0, else ``"validate: failed"``. An ``Exception`` from either is
       ``"validate: failed"``. Not due adds no line.

    No line holds an exception's text, because it may name a token or a private path.

    Args:
        queue: The queue folder.
        checkout: The queue's own checkout of ``main``.
        installed: The installed release's commit, ``""`` when unknown.
        git: Runs git in ``checkout``.
        main_green: Whether the newest ``main`` commit passed CI.
        integrate: ``integrator.main``.
        validate: ``validator.main``.

    Returns:
        The log lines.
    """
    _ = queue, checkout, installed, git, main_green, integrate, validate
    _not_written("fw2-run")
