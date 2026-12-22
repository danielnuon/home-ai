"""The local planner's repo map and spec generators (spec v2 9.3.1 step 3, decision 259).

The planner persona uses these helpers to build a compact map of the repository's public
interface, then turns requirements and that map into queue specs for the coder. Pure functions
over text and AST: no git, no files, no clock. The queue's planner step calls them. The
protected interface is pinned in ``test_factory_contracts.py``.
"""


def _not_written(task: str) -> None:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.
    """
    raise NotImplementedError(f"written by queue task {task}")


PLANNER_PERSONA = "planner"
"""The planner persona used for plan and requirements specs."""

MAP_CAP_TOKENS = 6000
"""Default token cap for the repo map output."""

TOKEN_CHAR_RATIO = 4
"""Characters per token for the map cap calculation."""


def signatures(path_text: str, path: str) -> list[str]:
    """Every top-level and class-level ``def``/``class`` line with its first docstring line.

    Parses ``path_text`` as Python AST, walks top-level and class-level definitions,
    and returns one string per definition in the form ``"def name(...):  # first doc line"``
    or ``"class Name:  # first doc line"``.  Definitions without a docstring get the
    signature only.

    Args:
        path_text: The full source text of one Python file.
        path: The file path (used only for error messages).

    Returns:
        A list of signature strings, one per top-level or class-level definition.

    Raises:
        SyntaxError: When ``path_text`` is not valid Python.
    """
    _not_written("pl1-signatures")


def repo_map(root: str, packages: list[str], cap_tokens: int = MAP_CAP_TOKENS) -> str:
    """A sorted, token-capped map of the repository's public interface.

    Walks every ``.py`` file under ``root`` that is inside one of the ``packages``,
    collects signatures via :func:`signatures`, sorts them by path then name, and
    truncates the output so it fits within ``cap_tokens`` characters (approximately
    ``cap_tokens * TOKEN_CHAR_RATIO`` bytes).

    Args:
        root: The repository root directory path.
        packages: A list of package directory names under ``root`` to include.
        cap_tokens: Maximum token budget for the map (default :data:`MAP_CAP_TOKENS`).

    Returns:
        The formatted repo map string, ending with one newline.
    """
    _not_written("pl2-repo-map")


def requirements_spec(request_id: str, request_text: str) -> str:
    """Queue spec for a ``job: plan`` task that writes ``requirements.md``.

    Builds a planner task spec under persona ``prd-1-roadmap`` that asks the planner
    to produce ``requirements.md`` from the given request text.  The spec includes
    front matter with the task id, job type, persona, and allowed paths, followed
    by the body with the request text and instructions.

    Args:
        request_id: The work item's request id.
        request_text: The raw request text from the Owner.

    Returns:
        The spec text, ending with one newline.
    """
    _not_written("pl3-requirements-spec")


def plan_spec(request_id: str, requirements_text: str, map_text: str) -> str:
    """Queue spec for a ``job: plan`` task that writes ``plan.md``.

    Builds a planner task spec under persona ``arc-1-blueprint`` that asks the planner
    to produce ``plan.md`` (slices) from the requirements and repo map.  The spec
    includes front matter with the task id, job type, persona, and allowed paths,
    followed by the body with the requirements, map, and instructions.

    Args:
        request_id: The work item's request id.
        requirements_text: The approved requirements text.
        map_text: The repo map text.

    Returns:
        The spec text, ending with one newline.
    """
    _not_written("pl4-plan-spec")


def split_spec(spec_text: str, reason: str) -> str:
    """Split a failed spec into two with ``replaces:``.

    Takes a spec text and a reason for the split, then produces a new spec that
    replaces the original with two sub-specs.  The output includes the original
    front matter with ``replaces:`` set to the original task id, and a body that
    describes the two halves.

    Args:
        spec_text: The original spec text that failed.
        reason: The reason the spec failed and needs splitting.

    Returns:
        The new spec text with two sub-specs, ending with one newline.
    """
    _not_written("pl5-split-spec")
