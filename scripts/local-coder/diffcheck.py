"""Deterministic diff guards for the dev factory (spec v2 9.3.3, decisions 259 and 262).

The factory merges local work without Claude, so the checks that stop it grading its own homework
must not depend on a model: a branch may not weaken existing tests, may not touch a protected path
outside R2, and a test spec's tests must fail before the code exists (the red check). Pure
functions over text: no git, no files, no clock. The queue's verify step and the integrator call
them. Queue tasks dc1-dc4 write the bodies; the docstrings and constants are the contract (pinned
in ``test_factory_contracts.py``). This file is itself a protected path.
"""

import dataclasses
import fnmatch
import re
from collections.abc import Iterable
from typing import NoReturn

WEAKENING_MARKERS = (
    "pytest.mark.skip",
    "pytest.skip(",
    "pytest.mark.xfail",
    "pytest.xfail(",
    "unittest.skip",
    "pragma: no cover",
)
"""An added line containing any of these, in any file, weakens the tests."""
TEST_FILE_PREFIXES = ("tests/",)
"""A path under one of these, or whose file name starts with ``test_``, is a test file."""


@dataclasses.dataclass(frozen=True)
class FileDiff:
    """One file in a unified diff.

    ``path`` is the new path (the old path for a deletion), without the ``a/`` or ``b/`` prefix.
    ``created`` when the old side is ``/dev/null``; ``deleted`` when the new side is.
    ``added`` holds (new line number, text without the leading ``+``) for each added line;
    ``removed`` holds the text of each removed line without the leading ``-``.
    """

    path: str
    created: bool
    deleted: bool
    added: tuple[tuple[int, str], ...]
    removed: tuple[str, ...]


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


def parse_diff(diff: str) -> list[FileDiff]:  # noqa: C901,PLR0912
    r"""Split ``git diff`` output into one :class:`FileDiff` per file, in diff order.

    A file starts at each ``diff --git`` line. Its paths come from the ``--- a/<p>`` and
    ``+++ b/<p>`` headers (``/dev/null`` marks creation or deletion). Line numbering follows
    each ``@@ -a,b +c,d @@`` header as in ``mutate.changed_lines``. ``\ No newline at end of
    file`` lines are ignored. A file with headers but no hunks (a mode change or a binary file)
    is included with empty ``added`` and ``removed``. Text before the first ``diff --git`` is
    ignored.

    Args:
        diff: The unified diff text.

    Returns:
        The files.
    """
    hunk_re = re.compile(r"@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")
    files: list[FileDiff] = []
    current: dict | None = None
    in_hunk = False
    line_counter = 0

    for line in diff.splitlines():
        if line.startswith("diff --git "):
            if current is not None:
                files.append(
                    FileDiff(
                        path=current["path"],
                        created=current["created"],
                        deleted=current["deleted"],
                        added=tuple(current["added"]),
                        removed=tuple(current["removed"]),
                    )
                )
            current = {
                "path": "",
                "created": False,
                "deleted": False,
                "added": [],
                "removed": [],
            }
            in_hunk = False
            continue

        if current is None:
            continue

        if in_hunk:
            # Inside a hunk every line is content, even one that looks like a header.
            if line.startswith("+"):
                current["added"].append((line_counter, line[1:]))
                line_counter += 1
                continue
            if line.startswith("-"):
                current["removed"].append(line[1:])
                continue
            if line.startswith(" "):
                line_counter += 1
                continue
            if line.startswith("\\ No newline at end of file"):
                continue
            in_hunk = False

        if line.startswith("--- "):
            old_path = line[4:]
            if old_path == "/dev/null":
                current["created"] = True
            else:
                current["path"] = old_path.removeprefix("a/")
        elif line.startswith("+++ "):
            new_path = line[4:]
            if new_path == "/dev/null":
                current["deleted"] = True
            else:
                current["path"] = new_path.removeprefix("b/")
        elif m := hunk_re.match(line):
            line_counter = int(m.group(1))
            in_hunk = True

    if current is not None:
        files.append(
            FileDiff(
                path=current["path"],
                created=current["created"],
                deleted=current["deleted"],
                added=tuple(current["added"]),
                removed=tuple(current["removed"]),
            )
        )

    return files


def is_test_file(path: str) -> bool:
    """Whether ``path`` is a test file.

    True when it is under a :data:`TEST_FILE_PREFIXES` folder, or its last path part starts
    with ``test_`` and ends with ``.py``.

    Args:
        path: A repo-relative path with ``/`` separators.

    Returns:
        Whether it is a test file.
    """
    if any(path.startswith(prefix) for prefix in TEST_FILE_PREFIXES):
        return True
    parts = path.rsplit("/", 1)
    name = parts[-1]
    return name.startswith("test_") and name.endswith(".py")


def weakened_tests(files: Iterable[FileDiff]) -> list[str]:
    """Every way the diff weakens existing tests, as short sentences, in diff order.

    - A deleted test file: ``"deletes test file <path>"``.
    - In a test file that was not created by this diff, a removed line that defines a test
      (stripped text matches ``def test_<name>(`` or ``async def test_<name>(``) whose name is
      not defined again on an added line of the same file: ``"removes test <name> in <path>"``.
    - In a test file that was not created by this diff, each removed line whose stripped text
      starts with ``assert `` or ``self.assert`` when the file gains fewer such lines than it
      loses: one ``"removes <n> assertions in <path>"`` with ``n`` = lost minus gained.
    - In any file, created or not, each added line containing a :data:`WEAKENING_MARKERS` entry:
      ``"adds <marker> in <path>:<line>"`` (the first marker found on the line).

    Args:
        files: Parsed files from :func:`parse_diff`.

    Returns:
        The problems; empty when the diff weakens nothing.
    """
    results: list[str] = []
    for fd in files:
        _check_file(fd, results)
    return results


def _is_test_file(path: str) -> bool:
    """Whether a path is a test file."""
    return path.startswith(TEST_FILE_PREFIXES) or path.split("/")[-1].startswith("test_")


def _check_file(fd: FileDiff, results: list[str]) -> None:
    """Check a single file diff for weakening."""
    is_test = _is_test_file(fd.path)

    # 1. Deleted test file
    if fd.deleted and is_test:
        results.append(f"deletes test file {fd.path}")

    # 2 & 3. Removed test definitions and assertion counts
    if not fd.created and is_test:
        _check_test_changes(fd, results)

    # 4. Weakening markers in added lines (any file)
    _check_markers(fd, results)


def _check_test_changes(fd: FileDiff, results: list[str]) -> None:
    """Check test file for removed tests and assertion count changes."""
    removed_test_names: set[str] = set()
    for line in fd.removed:
        stripped = line.strip()
        m = re.match(r"(?:async\s+)?def\s+(test_\w+)\(", stripped)
        if m:
            removed_test_names.add(m.group(1))

    added_test_names: set[str] = set()
    for _, line in fd.added:
        stripped = line.strip()
        m = re.match(r"(?:async\s+)?def\s+(test_\w+)\(", stripped)
        if m:
            added_test_names.add(m.group(1))

    for name in removed_test_names:
        if name not in added_test_names:
            results.append(f"removes test {name} in {fd.path}")

    removed_asserts = sum(
        1
        for line in fd.removed
        if line.strip().startswith("assert ") or line.strip().startswith("self.assert")
    )
    added_asserts = sum(
        1
        for _, line in fd.added
        if line.strip().startswith("assert ") or line.strip().startswith("self.assert")
    )
    if removed_asserts > added_asserts:
        n = removed_asserts - added_asserts
        results.append(f"removes {n} assertions in {fd.path}")


def _check_markers(fd: FileDiff, results: list[str]) -> None:
    """Check added lines for weakening markers."""
    for line_num, line in fd.added:
        for marker in WEAKENING_MARKERS:
            if marker in line:
                results.append(f"adds {marker} in {fd.path}:{line_num}")
                break


def load_patterns(text: str) -> list[str]:
    """Read a protected-path list: one pattern per line, ``#`` comments and blank lines skipped.

    Each line is stripped. A pattern that starts with ``/``, contains ``..`` or a backslash, or
    is ``*`` or ``**`` on its own is refused, because it would protect nothing or everything by
    mistake.

    Args:
        text: The file's text.

    Returns:
        The patterns, in file order, without duplicates.

    Raises:
        ValueError: On a refused pattern, naming its line number.
    """
    seen: set[str] = set()
    result: list[str] = []
    for lineno, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("/") or ".." in line or "\\" in line:
            raise ValueError(f"line {lineno}: refused pattern {line!r}")
        if line in ("*", "**"):
            raise ValueError(f"line {lineno}: refused pattern {line!r}")
        if line not in seen:
            seen.add(line)
            result.append(line)
    return result


def protected_hits(paths: Iterable[str], patterns: Iterable[str]) -> list[str]:
    """The paths that a protected pattern covers, sorted and without duplicates.

    A pattern ending in ``/`` covers every path that starts with it. Any other pattern covers a
    path that equals it or matches it with ``fnmatch.fnmatchcase``. Matching is case-insensitive
    (both sides lowered first), because the Mac's disk is.

    Args:
        paths: Repo-relative paths the diff touches.
        patterns: From :func:`load_patterns`.

    Returns:
        The covered paths.
    """
    pat_list = list(patterns)
    hits: set[str] = set()
    for path in paths:
        for pat in pat_list:
            if _matches(path, pat):
                hits.add(path)
                break
    return sorted(hits)


def _matches(path: str, pat: str) -> bool:
    """Check if a path matches a pattern (case-insensitive)."""
    if pat.endswith("/"):
        return path.lower().startswith(pat.lower())
    return fnmatch.fnmatchcase(path.lower(), pat.lower())


def red_ok(exit_code: int, output: str) -> tuple[bool, str]:
    """Whether a test spec's new tests failed the right way on the base (the red check).

    Read the last line of ``output`` that starts and ends with ``=`` and contains `` in ``
    (pytest's summary, such as ``== 3 failed, 1 passed, 1 error in 0.12s ==``) and count
    ``failed``, ``passed`` and ``error``/``errors``. Passes only when ``exit_code == 1``,
    failed > 0, passed == 0 and errors == 0. Reasons, in this order of checks: ``"no pytest
    summary"``, ``"exit <code>, want 1"``, ``"<n> errors"``, ``"<n> passed on the base"``,
    ``"nothing failed"``; on success ``"<n> failed on the base"``.

    Args:
        exit_code: pytest's exit code running only the new tests on the base.
        output: pytest's combined output.

    Returns:
        (passed, reason).
    """
    summary_line = _last_summary_line(output)
    if summary_line is None:
        return (False, "no pytest summary")
    counts = _parse_summary(summary_line)
    if exit_code != 1:
        return (False, f"exit {exit_code}, want 1")
    if counts["errors"] > 0:
        return (False, f"{counts['errors']} errors")
    if counts["passed"] > 0:
        return (False, f"{counts['passed']} passed on the base")
    if counts["failed"] == 0:
        return (False, "nothing failed")
    return (True, f"{counts['failed']} failed on the base")


def _last_summary_line(output: str) -> str | None:
    """Return the last line that starts/ends with = and contains ' in '."""
    result = None
    for line in output.splitlines():
        stripped = line.strip()
        if stripped.startswith("=") and stripped.endswith("=") and " in " in stripped:
            result = stripped
    return result


def _parse_summary(line: str) -> dict[str, int]:
    """Count failed, passed, errors from a pytest summary line."""
    counts: dict[str, int] = {"failed": 0, "passed": 0, "errors": 0}
    for match in re.finditer(r"(\d+) (failed|passed|errors?)", line):
        count = int(match.group(1))
        kind = match.group(2)
        if kind == "failed":
            counts["failed"] = count
        elif kind == "passed":
            counts["passed"] = count
        elif kind in ("error", "errors"):
            counts["errors"] = count
    return counts
