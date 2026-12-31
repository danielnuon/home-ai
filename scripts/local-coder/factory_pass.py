"""One pass of the factory's back end: merge what is approved, then check an install (spec 9.3).

The integrator and the validator are finished programs that nothing starts. A LaunchAgent runs
this file every ten minutes as the Owner. It ships **switched off**: without the Owner's
:data:`SWITCH` file it does nothing at all. Turning it on also needs branch protection on ``main``
and the integrator's token, which are the Owner's steps (P-6 in the v2 spec).

While ``main``'s newest commit is not green, :func:`run` merges nothing. ``rollback``
undoes the factory's own merges when they broke it, and ``main_heal`` repairs the rest.

Queue tasks fw1-fw2 write the bodies; the docstrings and constants are the contract (pinned in
``test_factory_contracts.py``). This file is a protected path.
"""

import contextlib
import datetime
import functools
import json
import re
import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

SWITCH = "factory.enabled"
"""The file in the queue folder that turns the pass on; its content is not read."""
REPO = "danielnuon/home-ai"
"""The repository the integrator merges in."""
PATTERNS = "config/factory/protected_paths.txt"
"""The protected list, relative to the queue's checkout of ``main``."""

Git = Callable[[Sequence[str]], str]
"""Runs ``git`` with the given arguments in the checkout and returns stripped output; raises
``OSError`` when git fails."""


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
    """  # noqa: DOC502
    if not re.fullmatch(r"[0-9a-f]{40}", installed):
        return None

    try:
        with open(queue / "validation.json") as fh:
            data = json.load(fh)
        if isinstance(data, dict) and data.get("installed") == installed:
            return None
    except (OSError, json.JSONDecodeError, ValueError, RecursionError):
        pass  # missing, unreadable, or malformed → due

    git(["fetch", "-q", "origin", "+refs/heads/main:refs/remotes/origin/main"])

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
    switch_path = queue / SWITCH
    if not switch_path.is_file() or switch_path.is_symlink():
        return ["factory: off"]

    lines: list[str] = []

    # Step 2: check main_green and integrate
    green_ok = False
    with contextlib.suppress(Exception):
        green_ok = main_green()

    if not green_ok:
        lines.append("integrate: skipped, main is not green")
    else:
        try:
            code = integrate(
                [
                    "--repo",
                    REPO,
                    "--status",
                    str(queue / "status.json"),
                    "--ledger",
                    str(queue / "ledger.json"),
                    "--patterns",
                    str(checkout / PATTERNS),
                ]
            )
            if code == 0:
                lines.append("integrate: ok")
            else:
                lines.append("integrate: failed")
        except Exception:  # noqa: BLE001
            lines.append("integrate: failed")

    # Step 3: validate if due
    try:
        sha = due_validation(queue, installed, git)
        if sha is not None:
            code = validate(["--queue", str(queue), "--main-sha", sha])
            lines.append("validate: ok" if code == 0 else "validate: failed")
    except Exception:  # noqa: BLE001
        lines.append("validate: failed")

    return lines


def _say(lines: Sequence[str]) -> None:
    """Log each line after the time, because the log is one file for every pass."""
    for line in lines:
        print(datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds"), line)  # noqa: T201


def _main() -> int:
    """One pass on the queue folder and the checkout given as the two arguments."""
    import ci_report
    import github_client
    import integrator
    import main_heal
    import rollback
    import validator

    queue, checkout = (Path(argument) for argument in sys.argv[1:3])

    @functools.cache
    def github() -> github_client.GitHub:
        """Made on first use: a pass that is switched off never reads the keychain."""
        token = github_client.token_from_keychain()
        return github_client.GitHub(REPO, token, github_client.urllib_transport)

    def main_green() -> bool:
        """Ask GitHub, because the checkout may be behind ``main``."""
        return github().check_state(github().main_sha()) == "success"

    def check_state(sha: str) -> str:
        """The state of the ``ci`` check on a branch's commit."""
        return github().check_state(sha)

    def failed_jobs(sha: str) -> list[str]:
        """The CI jobs that failed on a branch's commit."""
        return github().failed_jobs(sha)

    def history() -> list[tuple[str, str, str]]:
        """The newest commits of ``main`` with their CI state."""
        return github()._main_history()

    def rerun(sha: str) -> None:
        """Run the failed CI jobs of a commit again."""
        github().rerun_failed(sha)

    def git(args: Sequence[str]) -> str:
        """Run git in the checkout; an error never holds what git said."""
        command = ["git", "-C", str(checkout), *args]
        # A git that hangs raises TimeoutExpired: then the check failed, not the install.
        done = subprocess.run(command, capture_output=True, text=True, timeout=60, check=False)
        if done.returncode != 0:
            raise OSError("git failed")
        return done.stdout.strip()

    lines = run(
        queue=queue,
        checkout=checkout,
        installed=validator._commit(),
        git=git,
        main_green=main_green,
        integrate=lambda argv: integrator.main([*argv, "--watch-main"]),
        validate=validator.main,
    )
    _say(lines)
    _say(ci_report.report(queue, main_green, check_state, failed_jobs))
    # Before main_heal, which then sees that an undo is under way and starts no fix.
    _say(rollback.run(queue, github, datetime.datetime.now(datetime.UTC)))
    tools = main_heal.Tools(history=history, failed_jobs=failed_jobs, rerun=rerun)
    _say(main_heal.watch(queue, tools, datetime.datetime.now(datetime.UTC)))
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
