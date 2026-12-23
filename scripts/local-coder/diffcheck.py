"""Deterministic diff guards for the dev factory (spec v2 9.3.3, decisions 259 and 262).

The factory merges local work without Claude, so the checks that stop it grading its own homework
must not depend on a model: a branch may not weaken existing tests, may not touch a protected path
outside R2, and a test spec's tests must fail before the code exists (the red check). Pure
functions over text: no git, no files, no clock. The queue's verify step and the integrator call
them. Queue tasks dc1-dc4 write the bodies; the docstrings and constants are the contract (pinned
in ``test_factory_contracts.py``). This file is itself a protected path.
"""

import codecs
import dataclasses
import fnmatch
import re
from collections.abc import Iterable
from typing import Any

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


def _git_path(header: str) -> str:
    """Decode Git's quoted byte escapes and drop the delimiter after paths with spaces."""
    name = header.partition("\t")[0]
    if name.startswith('"') and name.endswith('"'):
        return codecs.escape_decode(name[1:-1].encode())[0].decode(errors="surrogateescape")
    return name


def _metadata_path(header: str) -> str:
    """A mode-only or binary change has just the two identical paths with a/ and b/ prefixes."""
    # Git can leave spaces unquoted, even a literal " b/" in the middle of a name.
    pair = header.removeprefix("diff --git ")
    return _git_path(pair[len(pair) // 2 + 1 :]).removeprefix("b/")


def _file_header(current: dict[str, Any], line: str) -> None:
    """Record header metadata only outside a hunk."""
    if line.startswith("deleted file mode "):
        current["deleted"] = True
    elif line.startswith("new file mode "):
        current["created"] = True
    elif line.startswith(("rename to ", "copy to ")):
        current["path"] = _git_path(line.partition(" to ")[2])
    elif line.startswith("--- "):
        old_path = _git_path(line[4:])
        if old_path == "/dev/null":
            current["created"] = True
        else:
            current["path"] = old_path.removeprefix("a/")
    elif line.startswith("+++ "):
        new_path = _git_path(line[4:])
        if new_path == "/dev/null":
            current["deleted"] = True
        else:
            current["path"] = new_path.removeprefix("b/")


def parse_diff(diff: str) -> list[FileDiff]:  # noqa: C901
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
    current: dict[str, Any] | None = None
    in_hunk = False
    line_counter = 0

    for line in diff.split("\n"):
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
                "path": _metadata_path(line),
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

        if m := hunk_re.match(line):
            line_counter = int(m.group(1))
            in_hunk = True
        else:
            _file_header(current, line)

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
    marker_re = re.compile("|".join(map(re.escape, WEAKENING_MARKERS)))
    for fd in files:
        if is_test_file(fd.path):
            if fd.deleted:
                results.append(f"deletes test file {fd.path}")
            if not fd.created:
                results.extend(_test_changes(fd))
        for number, line in fd.added:
            if marker := marker_re.search(line):
                results.append(f"adds {marker[0]} in {fd.path}:{number}")
    return results


def _test_changes(fd: FileDiff) -> list[str]:
    """Keep removals in diff order, including same-named methods on different classes."""
    definition = re.compile(r"(?:async\s+)?def\s+(test_\w+)\s*\(")
    added = [line.strip() for _, line in fd.added]
    defined = {m[1] for line in added if (m := definition.match(line))}
    results = []
    assertions = ("assert ", "self.assert")
    lost = 0
    for raw in fd.removed:
        line = raw.strip()
        if (match := definition.match(line)) and match[1] not in defined:
            results.append(f"removes test {match[1]} in {fd.path}")
        if line.startswith(assertions):
            lost += 1
    lost -= sum(line.startswith(assertions) for line in added)
    if lost > 0:
        results.append(f"removes {lost} assertions in {fd.path}")
    return results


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
        if line.startswith("/") or ".." in line or "\\" in line or line in ("*", "**"):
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
    pat_list = tuple(p.lower() for p in patterns)
    hits: set[str] = set()
    for path in paths:
        lowered = path.lower()
        for pat in pat_list:
            if _matches(lowered, pat):
                hits.add(path)
                break
    return sorted(hits)


def _matches(path: str, pat: str) -> bool:
    """Match the normalized path literally as well as by glob."""
    if pat.endswith("/"):
        return path.startswith(pat)
    return path == pat or fnmatch.fnmatchcase(path, pat)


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
    counts = _summary_counts(output)
    if counts is None:
        return False, "no pytest summary"
    if exit_code != 1:
        return False, f"exit {exit_code}, want 1"

    if counts["error"]:
        return False, f"{counts['error']} errors"
    if counts["passed"]:
        return False, f"{counts['passed']} passed on the base"
    if not counts["failed"]:
        return False, "nothing failed"
    return True, f"{counts['failed']} failed on the base"


def _summary_counts(output: str) -> dict[str, int] | None:
    """Read only the final pytest summary and reject unreadable counts."""
    for line in reversed(output.splitlines()):
        if line.startswith("=") and line.endswith("=") and " in " in line:
            break
    else:
        return None
    counts = {"failed": 0, "passed": 0, "error": 0}
    for count, kind in re.findall(r"\b(\d+) (failed|passed|errors?)\b", line):
        # Reject a broken summary before Python's integer conversion limit.
        if len(count) > 18:
            return None
        counts[kind.removesuffix("s")] += int(count)
    return counts
