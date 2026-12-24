"""Changed-line mutation testing for the dev factory's verify step (spec v2 9.3.1 step 7, 9.3.3).

The factory runs without Claude (decision 259), so the tests a local agent writes must show they
can fail. This module makes small, deterministic mutants of the lines a branch changed and runs
the slice's tests against each one. A mutant the tests still pass on "survived"; the gate needs at
least :data:`DEFAULT_MIN_SCORE` of mutants killed. Pure stdlib: ``ast`` makes the mutants, so a
mutated file is the whole module re-printed by ``ast.unparse`` (comments are lost; behaviour is
what counts). Runs inside the no-network sandbox. Queue tasks mu1-mu4 write the bodies; this
file's docstrings and constants are the contract (pinned in ``test_factory_contracts.py``).
"""

import ast
import codecs
import dataclasses
import os
import re
import stat
import subprocess
import tempfile
from collections.abc import Iterator, Sequence
from itertools import islice
from pathlib import Path

KINDS = ("compare", "bool", "arith", "const", "return")
"""Mutant kinds, in the order :func:`mutants` emits them for one node position."""
COMPARE_SWAPS = {
    "Eq": "NotEq",
    "NotEq": "Eq",
    "Lt": "GtE",
    "LtE": "Gt",
    "Gt": "LtE",
    "GtE": "Lt",
    "Is": "IsNot",
    "IsNot": "Is",
    "In": "NotIn",
    "NotIn": "In",
}
"""``ast`` comparison operator class name -> the class it becomes."""
ARITH_SWAPS = {"Add": "Sub", "Sub": "Add", "Mult": "Div", "Div": "Mult", "FloorDiv": "Mult"}
"""``ast`` binary operator class name -> the class it becomes. Others are not mutated."""
BOOL_SWAPS = {"And": "Or", "Or": "And"}
"""``ast`` boolean operator class name -> the class it becomes."""
DEFAULT_MIN_SCORE = 0.8
"""Killed share the gate needs (spec v2 9.3.1 step 7)."""
MAX_MUTANTS = 200
"""At most this many mutants per run, the first ones in (path, line, col, kind) order."""
MUTANT_TIMEOUT_S = 120
"""Seconds one mutant's test run may take; a timeout counts as killed and is reported."""


@dataclasses.dataclass(frozen=True)
class Mutant:
    """One mutant: where, what kind, the operator or value before and after, and the new source.

    ``path`` is repo-relative with ``/`` separators; ``line`` and ``col`` are the mutated node's
    ``lineno`` and ``col_offset``; ``before`` and ``after`` are short readable forms (``"Lt"`` and
    ``"GtE"``, ``"3"`` and ``"4"``, ``"return x"`` and ``"return None"``); ``source`` is the
    whole mutated module as ``ast.unparse`` prints it.
    """

    path: str
    line: int
    col: int
    kind: str
    before: str
    after: str
    source: str


@dataclasses.dataclass(frozen=True)
class Report:
    """The result of one run: counts, the survivors, and the score.

    ``total`` is the number of mutants run, ``killed`` includes ``timed_out``, and
    ``survived`` lists the mutants the tests passed on, in run order.
    """

    total: int
    killed: int
    timed_out: int
    survived: tuple[Mutant, ...]


def _process_hunk_line(
    line: str, current_path: str, result: dict[str, set[int]], current_start: int
) -> int:
    """Process a single hunk line and return the updated line counter."""
    if line.startswith(r"\ No newline at end of file"):
        return current_start
    if line.startswith("+"):
        result[current_path].add(current_start)
        return current_start + 1
    if line.startswith("-"):
        return current_start
    if line.startswith(" "):
        return current_start + 1
    return current_start


def changed_lines(diff: str) -> dict[str, set[int]]:
    r"""The new-file line numbers each ``.py`` file gained in a unified diff (``git diff`` output).

    Only files whose new path ends in ``.py`` and does not start with ``tests/`` count. The path
    comes from the ``+++ b/<path>`` header; a file whose new side is ``/dev/null`` (deleted) is
    left out. Line numbers come from each ``@@ -a,b +c,d @@`` hunk header: the counter starts at
    ``c``; a ``+`` line is recorded and advances it, a context line (leading space) advances it,
    a ``-`` line does not, and ``\ No newline at end of file`` is ignored. A file with no added
    lines is left out. Text before the first ``diff --git`` is ignored.

    Args:
        diff: The unified diff text.

    Returns:
        Path -> set of added line numbers.
    """
    result: dict[str, set[int]] = {}
    current_path: str | None = None
    current_start = 0
    started = False
    previous = ""
    in_hunk = False
    for line in diff.split("\n"):
        if line.startswith("diff --git "):
            started = True
            current_path = None
            in_hunk = False
        elif not started:
            pass
        elif not in_hunk and previous.startswith("--- ") and line.startswith("+++ "):
            current_path = _python_path(line[4:])
            if current_path is not None:
                result.setdefault(current_path, set())
        elif m := re.match(r"@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", line):
            current_start = int(m.group(1))
            in_hunk = True
        elif in_hunk and current_path is not None:
            current_start = _process_hunk_line(line, current_path, result, current_start)
        previous = line

    return {p: lines for p, lines in result.items() if lines}


def _python_path(header: str) -> str | None:
    """Read a Git destination including byte-escaped names and paths containing spaces."""
    path = header.partition("\t")[0]
    if path.startswith('"') and path.endswith('"'):
        path = codecs.escape_decode(path[1:-1].encode())[0].decode(errors="surrogateescape")
    path = path.removeprefix("b/")
    if path.startswith("tests/") or not path.endswith(".py"):
        return None
    if set(path.split("/")) & {"", ".", "..", ".git"}:
        raise ValueError("unsafe diff path")
    return path


def _validate_source_path(repo: Path, rel_path: str) -> Path:
    """Resolve and validate a repo-relative source path.

    Requires a nonempty relative path with no parent component (no ``..`` or ``/``),
    no symlink anywhere in the path from the first component under *repo* through the
    file itself, a regular file (``stat.S_ISREG``), and exactly one hard link
    (``st_nlink == 1``).  Uses ``lstat`` for every component.

    Args:
        repo: The repository root.
        rel_path: A repo-relative path string.

    Returns:
        The resolved, existing source path.

    Raises:
        FileNotFoundError: If the file does not exist.
        ValueError: If the name is unsuitable (empty, contains ``..`` or ``/``,
            is a symlink, is not a regular file, or has ``st_nlink != 1``).
    """
    if not rel_path:
        raise ValueError("relative path must not be empty")
    if rel_path.startswith("/"):
        raise ValueError("relative path must not be absolute")
    if ".." in rel_path.split("/"):
        raise ValueError("relative path must not contain parent components")
    parts = rel_path.split("/")
    current = repo
    for part in parts:
        candidate = current / part
        st = candidate.lstat()
        if stat.S_ISLNK(st.st_mode):
            raise ValueError("path component must not be a symlink")
        current = candidate
    if not stat.S_ISREG(current.stat().st_mode):
        raise ValueError("path must be a regular file")
    if current.stat().st_nlink != 1:
        raise ValueError("file must have exactly one hard link")
    return current


def score(killed: int, total: int) -> float:
    """Killed share rounded to 3 places; 1.0 when ``total`` is 0 (nothing to mutate).

    Args:
        killed: Mutants killed, timeouts included.
        total: Mutants run.

    Returns:
        The score in [0.0, 1.0].

    Raises:
        ValueError: If either count is negative or ``killed > total``.
    """
    if killed < 0 or total < 0:
        raise ValueError("killed and total must be non-negative")
    if killed > total:
        raise ValueError("killed must not exceed total")
    if total == 0:
        return 1.0
    return round(killed / total, 3)


def mutants(path: str, source: str, lines: set[int]) -> list[Mutant]:
    """Every mutant of ``source`` on the given lines, sorted by (line, col, kind order), capped.

    Walk the parsed module. For each node whose ``lineno`` is in ``lines``:

    - ``ast.Compare``: one mutant per operator found in :data:`COMPARE_SWAPS` (kind
      ``compare``), replacing only that operator.
    - ``ast.BoolOp`` with ``And`` or ``Or``: one mutant swapping it (kind ``bool``).
    - ``ast.BinOp`` whose operator is in :data:`ARITH_SWAPS`: one mutant (kind ``arith``).
    - ``ast.Constant`` (kind ``const``): ``True`` <-> ``False``; an ``int`` (not ``bool``) ``n``
      -> ``n + 1``; a non-empty ``str`` -> ``""``; an empty ``str`` -> ``"x"``. Other constants
      and docstrings (a string that is the first statement of a module, class or function body)
      are not mutated. Nor is the message of a raised error: a string, or the literal text of an
      f-string, passed directly to the call in a ``raise`` statement. Everything else in the
      ``raise`` is.
    - ``ast.Return`` with a value that is not the constant ``None``: ``return None`` (kind
      ``return``; ``before`` is ``"return " + ast.unparse(value)``, ``after`` ``"return None"``).

    Each mutant is made on a fresh parse of ``source`` (never on a shared tree) and printed with
    ``ast.unparse``. Source that does not parse gives ``[]``. At most :data:`MAX_MUTANTS` are
    returned, the first in sort order.

    Args:
        path: The file's repo-relative path, copied into each mutant.
        source: The file's current text.
        lines: Line numbers to mutate (from :func:`changed_lines`).

    Returns:
        The mutants.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []

    skip = _docstrings(tree) | _error_text(tree)
    sites = []
    # Several nested nodes can begin at the same column. The traversal index
    # identifies exactly one node on a fresh parse, including inside f-strings.
    for index, node in enumerate(ast.walk(tree)):
        if getattr(node, "lineno", None) in lines and node not in skip:
            if not isinstance(node, (ast.expr, ast.stmt)):
                continue
            for kind, before, after, position in _edits(node):
                sites.append(
                    _Site(node.lineno, node.col_offset, kind, before, after, index, position)
                )
    sites.sort(key=lambda site: (site.line, site.col, KINDS.index(site.kind)))
    return [site.build(path, source) for site in sites[:MAX_MUTANTS]]


@dataclasses.dataclass(frozen=True)
class _Site:
    """One change to an AST node, with an operator index for chained comparisons."""

    line: int
    col: int
    kind: str
    before: str
    after: str
    index: int
    position: int

    def build(self, path: str, source: str) -> Mutant:
        """Apply this change alone to a new module.

        Args:
            path: Relative source path.
            source: The unchanged original text.

        Returns:
            One independently mutated module.
        """
        tree = ast.parse(source)
        node = next(islice(ast.walk(tree), self.index, None))
        if isinstance(node, ast.Compare):
            node.ops[self.position] = getattr(ast, self.after)()
        elif isinstance(node, (ast.BinOp, ast.BoolOp)):
            node.op = getattr(ast, self.after)()
        elif isinstance(node, ast.Constant):
            node.value = ast.literal_eval(self.after)
        else:
            assert isinstance(node, ast.Return)
            node.value = ast.Constant(value=None)
        return Mutant(
            path, self.line, self.col, self.kind, self.before, self.after, ast.unparse(tree)
        )


def _docstrings(tree: ast.Module) -> set[ast.AST]:
    """Identify only literal leading docstrings, once per module."""
    docs: set[ast.AST] = set()
    for parent in ast.walk(tree):
        if not isinstance(
            parent, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
        ):
            continue
        if parent.body and isinstance(parent.body[0], ast.Expr):
            first = parent.body[0].value
            if isinstance(first, ast.Constant) and isinstance(first.value, str):
                docs.add(first)
    return docs


def _error_text(tree: ast.Module) -> set[ast.AST]:
    """Find the message text passed directly to a raised call."""
    text: set[ast.AST] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Raise) or not isinstance(node.exc, ast.Call):
            continue
        for arg in node.exc.args:
            parts = arg.values if isinstance(arg, ast.JoinedStr) else [arg]
            text |= {p for p in parts if isinstance(p, ast.Constant) and isinstance(p.value, str)}
    return text


def _literal_edits(value: object) -> Iterator[tuple[str, str, str, int]]:
    """Map booleans before integers since bool is a subclass of int."""
    if isinstance(value, bool):
        yield "const", repr(value), repr(not value), 0
    elif isinstance(value, int):
        yield "const", repr(value), repr(value + 1), 0
    elif isinstance(value, str):
        yield "const", repr(value), "''" if value else "'x'", 0


def _edits(node: ast.AST) -> Iterator[tuple[str, str, str, int]]:
    """Yield kind, original, replacement and position in operator order."""
    if isinstance(node, ast.Compare):
        for i, op in enumerate(node.ops):
            name = type(op).__name__
            if name in COMPARE_SWAPS:
                yield "compare", name, COMPARE_SWAPS[name], i
    elif isinstance(node, (ast.BoolOp, ast.BinOp)):
        name = type(node.op).__name__
        kind, swaps = (
            ("bool", BOOL_SWAPS) if isinstance(node, ast.BoolOp) else ("arith", ARITH_SWAPS)
        )
        if name in swaps:
            yield kind, name, swaps[name], 0
    elif isinstance(node, ast.Constant):
        yield from _literal_edits(node.value)
    elif (
        isinstance(node, ast.Return)
        and node.value is not None
        and not (isinstance(node.value, ast.Constant) and node.value.value is None)
    ):
        yield "return", "return " + ast.unparse(node.value), "return None", 0


def _run_one(
    mutant: Mutant,
    path: Path,
    *,
    repo: Path,
    test_cmd: Sequence[str],
    timeout_s: int,
) -> tuple[int, int]:
    """Run one mutant and return (killed, timed_out)."""
    path = _validate_source_path(repo, mutant.path)
    original = path.read_bytes()
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    with tempfile.TemporaryDirectory() as pycache_dir:
        env["PYTHONPYCACHEPREFIX"] = pycache_dir
        try:
            path.write_bytes(mutant.source.encode())
            result = subprocess.run(
                list(test_cmd),
                cwd=repo,
                env=env,
                capture_output=True,
                timeout=timeout_s,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return 1, 1
        else:
            killed = result.returncode != 0
            return int(killed), 0
        finally:
            path = _validate_source_path(repo, mutant.path)
            path.write_bytes(original)


def run(repo: Path, todo: Sequence[Mutant], test_cmd: Sequence[str], timeout_s: int) -> Report:
    """Run ``test_cmd`` once per mutant with the mutant written in place; always restore files.

    For each mutant in order: remember the file's original bytes, write ``mutant.source``, run
    ``test_cmd`` with ``cwd=repo``, ``env`` = the current environment plus
    ``PYTHONDONTWRITEBYTECODE=1``, output captured, and ``timeout=timeout_s``. A non-zero exit
    kills the mutant; ``subprocess.TimeoutExpired`` kills it and counts in ``timed_out``; exit 0
    means it survived. The original bytes are written back in a ``finally`` block, so an
    exception leaves the repository as it was. A mutant whose file does not exist raises.

    Args:
        repo: The repository root.
        todo: The mutants to run.
        test_cmd: The test command as an argument list (never a shell string).
        timeout_s: Seconds per mutant.

    Returns:
        The report.

    Raises:
        FileNotFoundError: If a mutant's file is missing.
    """
    total = 0
    killed = 0
    timed_out = 0
    survived: list[Mutant] = []

    # Preflight every todo entry before any write, subprocess, or temp cache.
    checked: list[tuple[Mutant, Path]] = []
    for mutant in todo:
        checked_path = _validate_source_path(repo, mutant.path)
        checked.append((mutant, checked_path))

    for mutant, path in checked:
        m_killed, m_timed_out = _run_one(
            mutant, path, repo=repo, test_cmd=test_cmd, timeout_s=timeout_s
        )
        killed += m_killed
        timed_out += m_timed_out
        if m_killed == 0:
            survived.append(mutant)
        total += 1

    return Report(total=total, killed=killed, timed_out=timed_out, survived=tuple(survived))


def main(argv: Sequence[str] | None = None) -> int:
    """Command line: mutate the lines a diff added, run the tests, write a JSON report.

    ``mutate.py --repo DIR --diff FILE --tests "pytest -q -x tests/x.py" [--min 0.8]
    [--timeout 120] --out FILE``. ``--tests`` is split with ``shlex.split``. Mutants come from
    :func:`changed_lines` of the diff and :func:`mutants` of each file's current text under
    ``--repo``, in sorted path order, capped at :data:`MAX_MUTANTS` overall. The report written
    to ``--out`` is ``{"total", "killed", "timed_out", "score", "min", "passed", "survived":
    [{"path", "line", "kind", "before", "after"}]}`` (``json.dumps(..., indent=2)``).

    Args:
        argv: Arguments without the program name; ``None`` reads ``sys.argv[1:]``.

    Returns:
        0 when ``score >= min``, else 1.
    """
    import argparse
    import json
    import shlex

    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True)
    parser.add_argument("--diff", required=True)
    parser.add_argument("--tests", required=True)
    parser.add_argument("--min", type=float, default=DEFAULT_MIN_SCORE)
    parser.add_argument("--timeout", type=int, default=MUTANT_TIMEOUT_S)
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)

    repo = Path(args.repo)
    diff = Path(args.diff).read_text()
    test_cmd = shlex.split(args.tests)

    _validate_args(test_cmd, args.timeout, args.min)

    lines = changed_lines(diff)
    all_mutants: list[Mutant] = []
    for path in sorted(lines):
        checked_path = _validate_source_path(repo, path)
        source = checked_path.read_text()
        all_mutants.extend(mutants(path, source, lines[path]))
    all_mutants = all_mutants[:MAX_MUTANTS]

    if all_mutants:
        _run_baseline(repo, test_cmd, args.timeout)
        report = run(repo, all_mutants, test_cmd, args.timeout)
    else:
        report = Report(total=0, killed=0, timed_out=0, survived=())

    score_val = score(report.killed, report.total)
    passed = score_val >= args.min

    report_dict = {
        "total": report.total,
        "killed": report.killed,
        "timed_out": report.timed_out,
        "score": score_val,
        "min": args.min,
        "passed": passed,
        "survived": [
            {"path": m.path, "line": m.line, "kind": m.kind, "before": m.before, "after": m.after}
            for m in report.survived
        ],
    }

    Path(args.out).write_text(json.dumps(report_dict, indent=2))

    return 0 if passed else 1


def _validate_args(test_cmd: Sequence[str], timeout_s: int, min_score: float) -> None:
    """Validate preconditions for a mutation run.

    Raises ``ValueError`` when *test_cmd* is empty, *timeout_s* is not positive,
    or *min_score* is outside ``[0, 1]`` (NaN included).
    """
    import math

    if not test_cmd:
        raise ValueError("test command must not be empty")
    if timeout_s <= 0:
        raise ValueError("timeout must be positive")
    if not (0 <= min_score <= 1) or math.isnan(min_score):
        raise ValueError("min must be between 0 and 1 inclusive")


def _run_baseline(repo: Path, test_cmd: Sequence[str], timeout_s: int) -> None:
    """Run the original test command once as a baseline check.

    Raises ``ValueError`` with a fixed message when the baseline fails or times out.
    """
    import os

    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    with tempfile.TemporaryDirectory() as pycache_dir:
        env["PYTHONPYCACHEPREFIX"] = pycache_dir
        try:
            result = subprocess.run(
                list(test_cmd),
                cwd=repo,
                env=env,
                capture_output=True,
                timeout=timeout_s,
                check=False,
            )
        except subprocess.TimeoutExpired:
            raise ValueError("baseline test timed out") from None
        if result.returncode != 0:
            raise ValueError("baseline test failed")


if __name__ == "__main__":
    raise SystemExit(main())
