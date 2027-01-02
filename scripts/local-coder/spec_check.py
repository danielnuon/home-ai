"""Check a queue task spec before it spends an attempt (spec v2 §9.3 ``spec_lint``).

Pure: text in, problems out. The queue calls :func:`problems` when a spec arrives and blocks a
spec with any hard problem at once, with the reasons as its note, instead of letting it fail
twice in the sandbox. :func:`warnings` are logged and never block. The planner path calls the
same functions on the specs it writes. File-system facts come in as callables, so this module
reads nothing itself.
"""

import re
from collections.abc import Callable, Mapping, Sequence
from typing import Any

import prompt_budget
import split_work
import verification
import work_plan

YAML_ESCAPES = '0abtnvfre "/\\N_LPxuU\t'
"""Characters YAML allows after a backslash in a double-quoted string (run.py uses PyYAML)."""
MAX_READ_LINES = 600
"""More lines than this in "Read only these" is likely to overflow the agent's context."""
CONTEXT_TOKENS = 32_768
"""Half the installed limit (65,536): a request above this waits for the worker's one long slot."""
NEW_WORDS = ("create", "new ")
"""A path that does not exist yet must be named on a line with one of these words."""


def _front(text: str) -> tuple[list[str], str] | None:
    """The front matter lines and the body, or None when there is no front matter."""
    if not text.startswith("---\n"):
        return None
    end = text.find("\n---", 4)
    if end < 0:
        return None
    return text[4:end].splitlines(), text[end + 4 :]


def _list(lines: list[str], key: str) -> list[str]:
    """The block list under ``key:`` (``  - item`` lines), each item unquoted."""
    out: list[str] = []
    inside = False
    for line in lines:
        if re.match(rf"^{re.escape(key)}:\s*$", line):
            inside = True
            continue
        if inside:
            item = re.match(r"^\s+-\s+(.*)$", line)
            if not item:
                break
            value = item.group(1).strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
                value = value[1:-1]
            out.append(value)
    return out


def _keys(lines: list[str]) -> dict[str, str]:
    """The top-level ``key: value`` pairs (value stripped; empty for a block list)."""
    pairs = (re.match(r"^(\w+):(.*)$", line) for line in lines)
    return {m.group(1): m.group(2).strip() for m in pairs if m}


def _code_job(lines: list[str]) -> bool:
    """A coding task (``job:`` absent or ``code``), which edits files and runs checks."""
    return _keys(lines).get("job", "code") in ("", "code")


def _bad_escapes(lines: list[str]) -> list[str]:
    """Front matter lines with a double-quoted string that PyYAML would refuse."""
    bad = []
    for number, line in enumerate(lines, start=2):
        if re.match(r"^\s*(-\s+|\w+:\s*)'", line):
            continue  # single-quoted in YAML: backslashes and inner double quotes are plain text
        quoted = " ".join(re.findall(r'(?<![\w\'])"((?:[^"\\]|\\.)*)"', line))
        escape = next((m.group(1) for m in re.finditer(r"\\(.)", quoted)
                       if m.group(1) not in YAML_ESCAPES), None)  # fmt: skip
        if escape is not None:
            bad.append(f"line {number}: \\{escape} is not a YAML escape; "
                       "use single quotes around the whole item")  # fmt: skip
    return bad


def _over_budget(text: str) -> list[str]:
    """The problem to report when a coding spec's own text is too long for the model."""
    if prompt_budget.within_budget(text, [], CONTEXT_TOKENS, lambda t: (len(t) + 3) // 4):
        return []
    return ["over the prompt budget: shorten the spec or split the task"]


def problems(text: str, exists: Callable[[str], bool]) -> list[str]:
    """Hard problems that would make the task fail however well the agent works.

    Checked: front matter between ``---`` lines; an ``id``; double-quoted strings PyYAML would
    refuse; a code job (``job:`` absent or ``code``) must have ``data_class: public``;
    a code job's text must fit the prompt budget (``prompt_budget.within_budget`` of
    :data:`CONTEXT_TOKENS`, four characters a token, as the worker counts); the files it names
    are not charged, because ``agent.yaml`` cuts what each command prints to 4,000 characters;
    and, for a code job (``job:`` absent or ``code``), every allowed path that does not
    exist (``exists(path)`` false) must be under ``tests/`` or named in the body on a line with
    a word from :data:`NEW_WORDS`.

    Args:
        text: The whole spec.
        exists: Whether a repo-relative path exists on the base branch.

    Returns:
        One plain sentence per problem; empty when the spec is fine.
    """
    front = _front(text)
    if front is None:
        return ["no front matter: the spec must start with a --- block"]
    lines, body = front
    found = _bad_escapes(lines)
    if not _keys(lines).get("id"):
        found.append("no id in the front matter")
    if _code_job(lines):
        found += _over_budget(text)
        dc = _keys(lines).get("data_class")
        if dc is None:
            found.append(
                "a code job must be data_class: public "
                "(its branch is pushed to a public repository)"
            )
        else:
            # Strip spaces and one pair of surrounding quotes
            dc = dc.strip()
            if len(dc) >= 2 and dc[0] == dc[-1] and dc[0] in ("'", '"'):
                dc = dc[1:-1].strip()
            if dc != "public":
                found.append(
                    "a code job must be data_class: public "
                    "(its branch is pushed to a public repository)"
                )
        paths = _list(lines, "allowed_paths")
        lowered = body.lower().splitlines()
        for path in paths:
            if exists(path) or path.startswith("tests/"):
                continue
            name = path.rstrip("/").rsplit("/", 1)[-1].lower()
            if not any(name in line and any(w in line for w in NEW_WORDS) for line in lowered):
                found.append(f"{path} does not exist; fix the path or say in the body to create it")
    return found


def read_lines(text: str, line_count: Callable[[str], int | None]) -> int:
    """Lines the "Read only these" commands print, as far as they can be told.

    ``sed -n A,Bp FILE`` counts ``B - A + 1``; ``cat FILE`` counts ``line_count(FILE)`` (0 when
    it returns None). Other commands (``grep``) count 0: their output can't be told ahead.

    Args:
        text: The whole spec.
        line_count: The number of lines in a repo-relative file, or None if it is missing.

    Returns:
        The estimated number of lines.
    """
    section = re.search(r"^## Read only these\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    if not section:
        return 0
    total = 0
    for command in re.findall(r"`([^`]+)`", section.group(1)):
        ranged = re.match(r"sed -n '?(\d+),(\d+)p'? ", command)
        if ranged:
            total += max(0, int(ranged.group(2)) - int(ranged.group(1)) + 1)
        elif command.startswith("cat "):
            total += sum(line_count(p) or 0 for p in command.split()[1:])
    return total


def warnings(text: str, line_count: Callable[[str], int | None]) -> list[str]:
    """Likely trouble that does not block the spec.

    A code job with no allowed paths or no checks, and reads over :data:`MAX_READ_LINES` lines.

    Args:
        text: The whole spec.
        line_count: As for :func:`read_lines`.

    Returns:
        One plain sentence per warning.
    """
    found = []
    front = _front(text)
    if front is not None and _code_job(front[0]):
        if not _list(front[0], "allowed_paths"):
            found.append("no allowed_paths: the agent could change nothing")
        if not _list(front[0], "checks"):
            found.append("no checks: nothing would show the work is right")
    lines = read_lines(text, line_count)
    if lines > MAX_READ_LINES:
        found.append(
            f"the reads print about {lines} lines; give narrower line ranges or split the spec"
        )
    return found


def _generated_step(text: str, task_id: str, role: str, path: str, test: str) -> tuple[str, ...]:
    """Validate a generated factory task spec and return its depends_on list.

    Checks front matter fields (id, data_class, risk, allowed_paths, kind) and role-specific
    constraints. Raises ValueError on any violation.

    Args:
        text: The full spec text.
        task_id: The expected id value.
        role: One of interface, code, tests, plain, docs.
        path: The expected allowed_paths entry.
        test: The expected test file path.

    Returns:
        The depends_on entries as a tuple.

    Raises:
        ValueError: When the spec fails any validation check.
    """
    if role not in ("interface", "code", "tests", "plain", "docs"):
        raise ValueError("invalid generated split")
    front = _front(text)
    if front is None:
        raise ValueError("invalid generated split")
    lines = front[0]
    _validate_common(lines, task_id, path)
    kind = _keys(lines).get("kind")
    _validate_kind(role, kind)
    if role == "code":
        _validate_code(lines, test)
    elif role == "tests":
        _validate_tests(lines, path)
    return tuple(_list(lines, "depends_on"))


def _validate_common(lines: list[str], task_id: str, path: str) -> None:
    """Validate shared front matter fields."""
    keys = _keys(lines)
    if keys.get("id") != task_id:
        raise ValueError("invalid generated split")
    dc = keys.get("data_class")
    if dc is None:
        raise ValueError("invalid generated split")
    dc = dc.strip()
    if len(dc) >= 2 and dc[0] == dc[-1] and dc[0] in ("'", '"'):
        dc = dc[1:-1].strip()
    if dc != "public":
        raise ValueError("invalid generated split")
    if keys.get("risk") != "R1":
        raise ValueError("invalid generated split")
    if _list(lines, "allowed_paths") != [path]:
        raise ValueError("invalid generated split")


def _validate_kind(role: str, kind: str | None) -> None:
    """Validate the kind field for the given role."""
    expected: dict[str, str] = {
        "interface": "feature",
        "code": "feature",
        "tests": "tests",
        "plain": "tests",
        "docs": "docs",
    }
    if kind != expected[role]:
        raise ValueError("invalid generated split")


def _validate_code(lines: list[str], test: str) -> None:
    """Validate the code role fields."""
    if _list(lines, "tests") != [test]:
        raise ValueError("invalid generated split")
    checks = _list(lines, "checks")
    if f"python -m pytest -q {test}" not in checks:
        raise ValueError("invalid generated split")


def _validate_tests(lines: list[str], path: str) -> None:
    """Validate the tests role fields."""
    keys = _keys(lines)
    if keys.get("persona") != "test-author":
        raise ValueError("invalid generated split")
    if keys.get("red") != "true":
        raise ValueError("invalid generated split")
    checks = _list(lines, "checks")
    if f"python -m pytest -q {path} --collect-only" not in checks:
        raise ValueError("invalid generated split")


def _planned_steps(
    item: str, slices: Sequence[Mapping[str, Any]]
) -> list[tuple[str, str, str, str, str]]:
    """Derive the expected file and order for each role in a factory plan."""
    stems = split_work.stems(item, slices)
    rows: list[tuple[str, str, str, str, str]] = []
    for stem, one in zip(stems, slices, strict=True):
        kind = one["kind"]
        if kind == "code":
            rows += [
                (stem + "i", stem, "interface", one["file"], ""),
                (stem + "t", stem, "tests", one["test_file"], ""),
                (stem + "c", stem, "code", one["file"], one["test_file"]),
            ]
        elif kind == "tests":
            rows.append((stem, stem, "plain", one["file"], ""))
        elif kind == "docs":
            rows.append((stem, stem, "docs", one["file"], ""))
        else:
            raise ValueError("invalid generated split")
    rows.append((item + "-note", item, "docs", work_plan.CHANGES + item + ".md", ""))
    return rows


def _check_generated_split(
    item: str, slices: Sequence[Mapping[str, Any]], specs: Sequence[tuple[str, str]]
) -> None:
    """Validate the canonical output of work_plan.slice_specs for code plans.

    Checks that generated identifiers, dependency chains, and role inventories
    match the expected structure. Raises ValueError on any mismatch.

    Args:
        item: The work item id.
        slices: The parsed slice definitions.
        specs: The generated (task_id, spec_text) pairs from slice_specs.

    Raises:
        ValueError: When the generated split does not match expectations.
    """
    if not any(s.get("kind") == "code" for s in slices):
        return
    expected = _planned_steps(item, slices)
    if len(expected) != len(specs):
        raise ValueError("invalid generated split")
    seen: set[str] = set()
    for task_id, _text in specs:
        if task_id in seen:
            raise ValueError("invalid generated split")
        seen.add(task_id)
    _validate_deps(expected, specs)
    _validate_roles(expected, specs)


def _validate_deps(
    expected: list[tuple[str, str, str, str, str]], specs: Sequence[tuple[str, str]]
) -> None:
    """Check dependency chain: empty first, then previous id."""
    for i, (exp_task_id, _stem, role, path, test) in enumerate(expected):
        actual_task_id, text = specs[i]
        if actual_task_id != exp_task_id:
            raise ValueError("invalid generated split")
        deps = _generated_step(text, task_id=exp_task_id, role=role, path=path, test=test)
        if i == 0:
            if deps != ():
                raise ValueError("invalid generated split")
        elif deps != (expected[i - 1][0],):
            raise ValueError("invalid generated split")


def _validate_roles(
    expected: list[tuple[str, str, str, str, str]], specs: Sequence[tuple[str, str]]
) -> None:
    """Check interface, tests, code role inventories via split_errors."""
    rows: list[tuple[str, str, str, tuple[str, ...]]] = []
    for _i, (_exp_task_id, stem, role, _path, _test) in enumerate(expected):
        if role in ("interface", "tests", "code"):
            _, text = specs[_i]
            deps = _generated_step(text, task_id=_exp_task_id, role=role, path=_path, test=_test)
            rows.append((stem, role, _exp_task_id, deps))
    errors = verification.split_errors(rows)
    if errors:
        raise ValueError("invalid generated split")
