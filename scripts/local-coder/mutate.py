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
import dataclasses
import re
from collections.abc import Sequence
from pathlib import Path
from typing import NoReturn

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


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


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
    for line in diff.splitlines():
        if line.startswith("diff --git "):
            started = True
            current_path = None
        elif not started:
            pass
        elif previous.startswith("--- ") and (m := re.match(r"^\+\+\+ (b/)?(.+)$", line)):
            path = m.group(2).split("\t")[0]
            keep = path.endswith(".py") and not path.startswith("tests/")
            current_path = path if keep and path != "/dev/null" else None
            if current_path is not None:
                result.setdefault(current_path, set())
        elif m := re.match(r"@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", line):
            current_start = int(m.group(1))
        elif current_path is not None:
            current_start = _process_hunk_line(line, current_path, result, current_start)
        previous = line

    return {p: lines for p, lines in result.items() if lines}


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
      are not mutated.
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
    # Collect all sites
    sites = []

    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []

    _collect_sites(tree, lines, sites)

    # Sort by (line, col, kind)
    sites.sort(key=lambda s: s[0])

    # Cap at MAX_MUTANTS
    sites = sites[:MAX_MUTANTS]

    # Build mutants
    result = []
    for _, lineno, col_offset, kind, before, after, apply_fn in sites:
        tree = ast.parse(source)
        apply_fn(tree)
        new_source = ast.unparse(tree)
        result.append(
            Mutant(
                path=path,
                line=lineno,
                col=col_offset,
                kind=kind,
                before=before,
                after=after,
                source=new_source,
            )
        )

    return result


def _make_compare_apply(comp_node, op_idx, new_op_cls):
    """Return an apply function that replaces the i-th compare operator."""

    def apply(tree):
        for n in ast.walk(tree):
            if isinstance(n, ast.Compare) and op_idx < len(n.comparators):
                c = n.comparators[op_idx]
                if c.lineno == comp_node.lineno and c.col_offset == comp_node.col_offset:
                    n.ops[op_idx] = new_op_cls()
                    break
        return tree

    return apply


def _make_bool_apply(node, new_op_cls):
    """Return an apply function that replaces a BoolOp operator."""

    def apply(tree):
        for n in ast.walk(tree):
            if (
                isinstance(n, ast.BoolOp)
                and n.lineno == node.lineno
                and n.col_offset == node.col_offset
            ):
                n.op = new_op_cls()
                break
        return tree

    return apply


def _make_arith_apply(node, new_op_cls):
    """Return an apply function that replaces a BinOp operator."""

    def apply(tree):
        for n in ast.walk(tree):
            if (
                isinstance(n, ast.BinOp)
                and n.lineno == node.lineno
                and n.col_offset == node.col_offset
            ):
                n.op = new_op_cls()
                break
        return tree

    return apply


def _make_const_apply(node, new_value):
    """Return an apply function that replaces a Constant value."""

    def apply(tree):
        for n in ast.walk(tree):
            if (
                isinstance(n, ast.Constant)
                and n.lineno == node.lineno
                and n.col_offset == node.col_offset
            ):
                n.value = new_value
                break
        return tree

    return apply


def _make_return_apply(node):
    """Return an apply function that replaces a Return node's value with None."""

    def apply(tree):
        for n in ast.walk(tree):
            if (
                isinstance(n, ast.Return)
                and n.lineno == node.lineno
                and n.col_offset == node.col_offset
            ):
                n.value = ast.Constant(value=None)
                break
        return tree

    return apply


def _collect_sites(tree, lines, sites):
    """Collect mutation sites from the parsed AST tree."""
    for node in ast.walk(tree):
        if not hasattr(node, "lineno") or node.lineno not in lines:
            continue
        if isinstance(node, ast.Compare):
            _collect_compare_sites(node, lines, sites)
        elif isinstance(node, ast.BoolOp):
            _collect_bool_sites(node, lines, sites)
        elif isinstance(node, ast.BinOp):
            _collect_arith_sites(node, lines, sites)
        elif isinstance(node, ast.Constant):
            _collect_const_sites(node, lines, sites, tree)
        elif isinstance(node, ast.Return):
            _collect_return_sites(node, lines, sites)


def _collect_compare_sites(node, lines, sites):
    """Collect compare mutation sites from a Compare node."""
    for i, op in enumerate(node.ops):
        op_name = type(op).__name__
        if op_name not in COMPARE_SWAPS:
            continue
        new_op_name = COMPARE_SWAPS[op_name]
        new_op_cls = getattr(ast, new_op_name)
        comp = node.comparators[i]
        sort_key = (node.lineno, comp.col_offset, "compare")
        sites.append(
            (
                sort_key,
                node.lineno,
                node.col_offset,
                "compare",
                op_name,
                new_op_name,
                _make_compare_apply(comp, i, new_op_cls),
            )
        )


def _collect_bool_sites(node, lines, sites):
    """Collect bool mutation sites from a BoolOp node."""
    op_name = type(node.op).__name__
    if op_name not in BOOL_SWAPS:
        return
    new_op_name = BOOL_SWAPS[op_name]
    new_op_cls = getattr(ast, new_op_name)
    sites.append(
        (
            (node.lineno, node.col_offset, "bool"),
            node.lineno,
            node.col_offset,
            "bool",
            op_name,
            new_op_name,
            _make_bool_apply(node, new_op_cls),
        )
    )


def _collect_arith_sites(node, lines, sites):
    """Collect arith mutation sites from a BinOp node."""
    op_name = type(node.op).__name__
    if op_name not in ARITH_SWAPS:
        return
    new_op_name = ARITH_SWAPS[op_name]
    new_op_cls = getattr(ast, new_op_name)
    sites.append(
        (
            (node.lineno, node.col_offset, "arith"),
            node.lineno,
            node.col_offset,
            "arith",
            op_name,
            new_op_name,
            _make_arith_apply(node, new_op_cls),
        )
    )


def _is_docstring(node, tree):
    """Check if a Constant node is a docstring (first statement of module/class/function body)."""
    if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
        return False
    for parent_node in ast.walk(tree):
        if not isinstance(
            parent_node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
        ):
            continue
        body = parent_node.body
        if not body:
            continue
        first = body[0]
        if not isinstance(first, ast.Expr):
            continue
        val = first.value
        if not isinstance(val, ast.Constant):
            continue
        if val is node:
            return True
    return False


def _collect_const_sites(node, lines, sites, tree):
    """Collect const mutation sites from a Constant node.

    True <-> False; int (not bool) n -> n+1; non-empty str -> ""; empty str -> "x".
    Docstrings are not mutated.
    """
    if _is_docstring(node, tree):
        return
    value = node.value
    if isinstance(value, bool):
        # True <-> False
        new_value = not value
        new_source = ast.unparse(ast.Constant(value=new_value))
        sites.append(
            (
                (node.lineno, node.col_offset, "const"),
                node.lineno,
                node.col_offset,
                "const",
                ast.unparse(node),
                new_source,
                _make_const_apply(node, new_value),
            )
        )
    elif isinstance(value, int) and not isinstance(value, bool):
        # int n -> n + 1
        new_value = value + 1
        new_source = ast.unparse(ast.Constant(value=new_value))
        sites.append(
            (
                (node.lineno, node.col_offset, "const"),
                node.lineno,
                node.col_offset,
                "const",
                ast.unparse(node),
                new_source,
                _make_const_apply(node, new_value),
            )
        )
    elif isinstance(value, str):
        if value == "":
            # empty str -> "x"
            sites.append(
                (
                    (node.lineno, node.col_offset, "const"),
                    node.lineno,
                    node.col_offset,
                    "const",
                    ast.unparse(node),
                    "'x'",
                    _make_const_apply(node, "x"),
                )
            )
        else:
            # non-empty str -> ""
            sites.append(
                (
                    (node.lineno, node.col_offset, "const"),
                    node.lineno,
                    node.col_offset,
                    "const",
                    ast.unparse(node),
                    "''",
                    _make_const_apply(node, ""),
                )
            )


def _collect_return_sites(node, lines, sites):
    """Collect return mutation sites from a Return node.

    Only if the value is not the constant None.
    """
    if node.value is None:
        return
    # Check if value is a Constant with value None
    if isinstance(node.value, ast.Constant) and node.value.value is None:
        return
    before = "return " + ast.unparse(node.value)
    after = "return None"
    sites.append(
        (
            (node.lineno, node.col_offset, "return"),
            node.lineno,
            node.col_offset,
            "return",
            before,
            after,
            _make_return_apply(node),
        )
    )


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
    _ = (repo, todo, test_cmd, timeout_s)
    _not_written("mu3-run")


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
    _ = argv
    _not_written("mu4-main")


if __name__ == "__main__":
    raise SystemExit(main())
