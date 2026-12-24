"""The planner's repo map: signatures and first docstring lines, never bodies (spec v2 §9.3.3).

The factory's planner sees the structure of the packages a request touches without reading
whole files, so its prompt stays within budget. Pure over the text it is given, except
:func:`repo_map`, which reads ``.py`` files under a root folder. Queue tasks rm1 and rm2 write the
bodies; the contract is pinned in ``tests/aiplatform/test_factory_contracts.py``.
"""

import ast
from collections.abc import Sequence
from pathlib import Path
from typing import NoReturn

MAP_CAP_TOKENS = 6000
"""Default size cap of one map, in tokens."""
CHARS_PER_TOKEN = 4
"""Characters counted as one token when applying the cap."""
TRUNCATED = "… (map cut at the token cap)"
"""Last line of a map that hit the cap."""


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


def signatures(source: str) -> list[str]:
    """One line per public top-level function and class, and per public method of those classes.

    Parses ``source`` with ``ast``. A name starting with ``_`` is skipped (``__init__`` too). A
    function line is ``"def name(a, b, *, c)"`` (``async def`` for async ones) from the
    parameter names only, no annotations or defaults, ``*args`` and ``**kwargs`` written with
    their stars, and ``self``/``cls`` left out; a method line is indented four spaces; a class
    line is ``"class Name"``. When the node has a docstring, ``"  # "`` and its first line
    (stripped) are appended. Lines come in source order.

    Args:
        source: One Python file's text.

    Returns:
        The lines.

    Raises:
        SyntaxError: ``source`` doesn't parse.
    """  # noqa: DOC502 the queue task writing the body raises it
    tree = ast.parse(source)
    result: list[str] = []
    for node in tree.body:
        _visit_top_level(node, result)
    return result


def _visit_top_level(node: ast.AST, result: list[str]) -> None:
    """Process a top-level AST node and append its signature line(s)."""
    if isinstance(node, ast.ClassDef):
        _visit_class(node, result)
    elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        _visit_function(node, result, indent="")


def _visit_function(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    result: list[str],
    indent: str,
) -> None:
    """Process a function node and append its signature line."""
    if node.name.startswith("_"):
        return
    is_async = isinstance(node, ast.AsyncFunctionDef)
    params = _format_params(node.args)
    prefix = "async def" if is_async else "def"
    line = f"{indent}{prefix} {node.name}({params})"
    if _has_docstring(node):
        first_line = _first_docstring_line(node)
        line += f"  # {first_line}"
    result.append(line)


def _visit_class(node: ast.ClassDef, result: list[str]) -> None:
    """Process a class node and append its signature line and method lines."""
    if node.name.startswith("_"):
        return
    line = f"class {node.name}"
    if _has_docstring(node):
        first_line = _first_docstring_line(node)
        line += f"  # {first_line}"
    result.append(line)
    for item in node.body:
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
            _visit_method(item, result)


def _visit_method(node: ast.FunctionDef | ast.AsyncFunctionDef, result: list[str]) -> None:
    """Process a method node and append its signature line."""
    if node.name.startswith("_"):
        return
    is_async = isinstance(node, ast.AsyncFunctionDef)
    drop_self = True
    params = _format_params(node.args, drop_self=drop_self)
    prefix = "async def" if is_async else "def"
    line = f"    {prefix} {node.name}({params})"
    if _has_docstring(node):
        first_line = _first_docstring_line(node)
        line += f"  # {first_line}"
    result.append(line)


def _is_classmethod(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    """Check if a function has a @classmethod decorator."""
    return any(isinstance(dec, ast.Name) and dec.id == "classmethod" for dec in node.decorator_list)


def _has_docstring(
    node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef,
) -> bool:
    """Check if a node has a docstring as its first statement."""
    if not node.body:
        return False
    first = node.body[0]
    return (
        isinstance(first, ast.Expr)
        and isinstance(first.value, ast.Constant)
        and isinstance(first.value.value, str)
    )


def _first_docstring_line(
    node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef,
) -> str:
    """Return the first line of a node's docstring, stripped."""
    first = node.body[0]
    assert isinstance(first, ast.Expr)
    assert isinstance(first.value, ast.Constant)
    doc = first.value.value
    assert isinstance(doc, str)
    return doc.splitlines()[0].strip()


def _format_params(args: ast.arguments, drop_self: bool = False) -> str:
    """Format parameter names from an ast.arguments node."""
    parts: list[str] = []

    for i, arg in enumerate(args.args):
        if drop_self and i == 0:
            continue
        parts.append(arg.arg)

    # *args
    if args.vararg:
        parts.append(f"*{args.vararg.arg}")

    # keyword-only args
    if args.kwonlyargs:
        if not args.vararg:
            parts.append("*")
        for arg in args.kwonlyargs:
            parts.append(arg.arg)

    # **kwargs
    if args.kwarg:
        parts.append(f"**{args.kwarg.arg}")

    return ", ".join(parts)


def repo_map(root: Path, packages: Sequence[str], cap_tokens: int = MAP_CAP_TOKENS) -> str:
    """The map of ``packages`` (folders relative to ``root``), cut to ``cap_tokens``.

    For every ``*.py`` file under each package folder (recursive, sorted by relative path, each
    file once, ``__pycache__`` skipped), writes a header line ``"## <relative path>"`` then its
    :func:`signatures`; a file that doesn't parse gets the single line ``"(does not parse)"``
    instead; a file with no lines is left out entirely. Blocks are joined by one blank line.
    When the text exceeds ``cap_tokens * CHARS_PER_TOKEN`` characters, it keeps whole lines
    from the start while the kept text plus a final :data:`TRUNCATED` line fits, then adds that
    line. The result ends with one newline (``""`` when nothing was found).

    Args:
        root: The repository root.
        packages: Package folders relative to ``root``, such as ``"src/aiplatform/jobs"``.
        cap_tokens: The size cap in tokens.

    Returns:
        The map text.

    Raises:
        ValueError: ``cap_tokens`` under 1, or a package that is absolute, contains ``..`` or
            is not a folder under ``root``.
    """  # noqa: DOC502 the queue task writing the body raises it
    _ = root, packages, cap_tokens
    _not_written("rm2-repo-map")
