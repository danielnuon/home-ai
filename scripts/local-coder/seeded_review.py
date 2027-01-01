"""Known bugs for the local reviewer: which to give it, how to hide them, and what it caught.

``local_review.py`` compares the local reviewer with the frontier reviews, which shows what it
says about real work but only when a frontier review found something. This module measures it
where the right answer is known. On a night when a reviewer model is loaded, the queue gives it
:data:`PER_NIGHT` changes that each hold one real past bug from :data:`SEEDS_DIR`, in the same
sandbox and with the same prompt as any other review (spec v2 9.3.2). The results are kept in
their own file and are never mixed with the frontier comparison.

Rules that keep the number honest:

- The reviewer must not be able to look the answer up. The change is built on a tree without
  :data:`SEEDS_DIR` and without the tests that catch the bug, and the two commits have no
  history. The task's id, title and text do not say that a bug was planted.
- The change adds the whole file, not the few lines that broke it. A three-line diff would point
  at the bug, and any complaint about it would look like a catch.
- A catch needs a blocking finding at the bug: the right file, within :data:`NEAR` lines of a
  changed line. Blocking for another reason, approving, and an unreadable verdict are misses. A
  run that failed for a reason outside the reviewer is not a result at all.
- Every change here holds a bug, so this says nothing about false alarms. The frontier
  comparison counts those.
- Results count per model. A new reviewer starts from nothing.

Pure functions, apart from :func:`load_seeds`, :func:`build` and :func:`main`. Queue tasks se1 to
se4 write the bodies; the docstrings, signatures and constants are the contract (pinned in
``test_factory_contracts.py``).
"""

import datetime
import difflib
import json
import re
import sys
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import diffcheck
import review_job
import seed_schedule

SEEDS_DIR = "docs/quality/seeded-defects"
RESULTS_FILE = "seeded-reviews.jsonl"
"""One JSON object per line, in the queue folder; the last valid line for a day and seed counts."""
RESULT_KEYS = ("version", "day", "seed", "model", "verdict", "caught", "sha", "time")
RECORD_VERSION = 1
PER_NIGHT = 3
"""What ``seed_schedule.select_seeds`` picks for one day."""
NEAR = 3
"""Lines a finding may be away from a changed line and still name the bug."""
TASK_PREFIX = "daily-"
"""Of the made-up task a seeded review is about. The reviewer sees it, so it names no seed."""


@dataclass(frozen=True)
class Seed:
    """One known bug.

    Attributes:
        id: The name of its folder in :data:`SEEDS_DIR`.
        path: The file the bug is in, relative to the repository.
        hide: The test files that catch it, relative to the repository.
        diff: The patch that puts the bug back into today's file.
    """

    id: str
    path: str
    hide: tuple[str, ...]
    diff: str


@dataclass(frozen=True)
class Change:
    """The two commits a seeded review compares.

    Attributes:
        base: A commit without the file, the tests that catch the bug, or :data:`SEEDS_DIR`.
        head: The same tree plus the file with the bug in it; its only parent is ``base``.
        lines: Where the bug is, from :func:`defect_lines`.
    """

    base: str
    head: str
    lines: tuple[int, ...]


def _checked_path(value: object, start: str = "") -> str:
    """A Python file's path in the repository; a ValueError when it is anything else."""
    if not isinstance(value, str) or not value.startswith(start) or not value.endswith(".py"):
        raise ValueError(f"not the path of a {start}*.py file")
    if any(part in ("", ".", "..") for part in value.split("/")):
        raise ValueError("a path with an empty, . or .. part")
    return value


def parse_seed(meta: str, diff: str) -> Seed:
    """One seed from the text of its ``meta.json`` and ``defect.diff``.

    ``meta`` is a JSON object with the strings ``id``, ``path`` and ``test`` (a pytest id;
    the part before ``::`` is a test file) and, optionally, ``also_caught_by``, a list of more
    test files. Other keys are ignored. ``hide`` is the test's file, then ``also_caught_by`` in
    order, without repeats.

    Args:
        meta: The text of ``meta.json``.
        diff: The text of ``defect.diff``.

    Returns:
        The seed.

    Raises:
        ValueError: ``meta`` is not such an object; ``id`` is not a lowercase letter or digit
            followed by up to 63 of those or ``-``; ``path`` does not end in ``.py``; a file in
            ``hide`` does not start with ``tests/`` or end with ``.py``; a path is absolute or
            has an empty, ``.`` or ``..`` part; or ``diff`` does not change exactly the file
            ``path`` (``diffcheck.parse_diff``).
    """
    data = json.loads(meta)
    if not isinstance(data, dict):
        raise ValueError("meta.json is not an object")
    name, test, more = data.get("id"), data.get("test"), data.get("also_caught_by", [])
    if not isinstance(name, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", name):
        raise ValueError("bad id")
    if not isinstance(test, str) or not isinstance(more, list):
        raise ValueError("bad test or also_caught_by")
    path = _checked_path(data.get("path"))
    hide = [_checked_path(file, "tests/") for file in (test.partition("::")[0], *more)]
    files = diffcheck.parse_diff(diff)
    if [file.path for file in files] != [path] or files[0].created or files[0].deleted:
        raise ValueError("the diff does not change exactly the file in path")
    return Seed(name, path, tuple(dict.fromkeys(hide)), diff)


def load_seeds(root: Path) -> list[Seed]:
    """Every seed in ``root / SEEDS_DIR``, by folder name.

    Args:
        root: The repository.

    Returns:
        One seed per folder; other entries are ignored.

    Raises:
        ValueError: A folder's seed does not parse, or its ``id`` is not the folder's name. The
            message starts with the folder's name.
        OSError: The folder or a file in it cannot be read.
    """
    seeds = []
    for folder in sorted(entry for entry in (root / SEEDS_DIR).iterdir() if entry.is_dir()):
        try:
            meta = (folder / "meta.json").read_text(encoding="utf-8")
            seed = parse_seed(meta, (folder / "defect.diff").read_text(encoding="utf-8"))
        except ValueError as error:
            raise ValueError(f"{folder.name}: {error}") from error
        if seed.id != folder.name:
            raise ValueError(f"{folder.name}: its id is {seed.id}")
        seeds.append(seed)
    return seeds


def defect_lines(good: str, bad: str) -> tuple[int, ...]:
    """The 1-based lines of ``bad`` where it differs from ``good``, in order.

    Compared line by line with ``difflib.SequenceMatcher(None, ..., autojunk=False)``. Added and
    changed lines count. Where lines were only removed, the line before and the line after the
    gap count, as far as they exist.

    Args:
        good: The file as it should be.
        bad: The file with the bug.

    Returns:
        The line numbers, without repeats.

    Raises:
        ValueError: The two texts have the same lines.
    """
    before, after = (
        text.removesuffix("\n").split("\n") if text else [] for text in (good, bad)
    )  # Not splitlines: a form feed starts no new line for an editor, Git or a reviewer.
    found: set[int] = set()
    matcher = difflib.SequenceMatcher(None, before, after, autojunk=False)
    for tag, _i1, _i2, start, end in matcher.get_opcodes():
        if tag == "delete":
            found.update(line for line in (start, start + 1) if 1 <= line <= len(after))
        elif tag != "equal":
            found.update(range(start + 1, end + 1))
    if before == after:
        raise ValueError("the two texts have the same lines")
    return tuple(sorted(found))


def task_id(day: datetime.date, number: int) -> str:
    """The made-up task id of a night's change, such as ``daily-20260102-1``.

    Args:
        day: The night's date.
        number: 1 to :data:`PER_NIGHT`.

    Returns:
        :data:`TASK_PREFIX`, the date as ``YYYYMMDD``, ``-`` and the number.

    Raises:
        ValueError: ``number`` is out of range or a bool.
    """
    if isinstance(number, bool) or not 1 <= number <= PER_NIGHT:
        raise ValueError(f"number is not 1 to {PER_NIGHT}")
    return f"{TASK_PREFIX}{day:%Y%m%d}-{number}"


def review_text(task: str, base: str, path: str) -> str:
    """The spec of a seeded review, from ``review_job.review_spec`` like any other.

    The title is ``Add <path>``. The task text is ``Write <path>. The docstrings and comments in
    the file are its specification: the code must do everything they say.`` The checks note is
    ``The checks passed.``

    Args:
        task: The made-up task id, from :func:`task_id`.
        base: The commit the change starts from.
        path: The file.

    Returns:
        The spec text.
    """
    body = (
        f"Write {path}. The docstrings and comments in the file are its specification: "
        "the code must do everything they say."
    )
    return review_job.review_spec(task, base, f"Add {path}", body, "The checks passed.")


def due(
    seeds: Collection[str], day: datetime.date, known: Collection[str], room: int
) -> list[tuple[str, str]]:
    """The seeded reviews still to make for ``day``.

    ``seed_schedule.select_seeds`` picks the night's seeds; they are numbered from 1 in the order
    it gives them. One whose ``review_job.review_id(task_id(day, number))`` is in ``known`` was
    made already, whatever became of it.

    Args:
        seeds: The seed ids.
        day: The night's date.
        known: The ids of every queue task.
        room: How many reviews may still be opened.

    Returns:
        ``(made-up task id, seed id)`` pairs, at most ``room``; none when ``room`` is below 1
        or there are fewer than :data:`PER_NIGHT` seeds.
    """
    if room < 1:
        return []
    try:
        selected = seed_schedule.select_seeds(seeds, day)
    except ValueError:
        return []
    result: list[tuple[str, str]] = []
    for number, seed in enumerate(selected, start=1):
        if len(result) >= room:
            break
        rid = review_job.review_id(task_id(day, number))
        if rid not in known:
            result.append((task_id(day, number), seed))
    return result


def caught(record: Mapping[str, Any], path: str, lines: Collection[int]) -> bool:
    """Whether a review found the bug.

    Args:
        record: The review's record, from ``local_review.read_review``.
        path: The file with the bug.
        lines: Where the bug is, from :func:`defect_lines`.

    Returns:
        True when the record's ``blocks`` is True and one of its findings is ``"blocking"``, is
        about ``path``, and is at most :data:`NEAR` lines from one of ``lines``.
    """
    if record.get("blocks") is not True:
        return False
    for finding in record.get("findings", []):
        if (
            finding.get("severity") == "blocking"
            and finding.get("file") == path
            and any(abs(finding.get("line", 0) - line_num) <= NEAR for line_num in lines)
        ):
            return True
    return False


def result_line(
    day: str, seed: str, record: Mapping[str, Any], path: str, lines: Collection[int]
) -> str:
    """One line for :data:`RESULTS_FILE`.

    A JSON object with :data:`RESULT_KEYS` in that order: :data:`RECORD_VERSION`, ``day``,
    ``seed``, then ``model`` and ``verdict`` from the record, :func:`caught`, and ``sha`` and
    ``time`` from the record. No finding's text is kept.

    Args:
        day: The night's date as ``YYYY-MM-DD``.
        seed: The seed's id.
        record: The review's record.
        path: The file with the bug.
        lines: Where the bug is.

    Returns:
        The line, ending with a newline.
    """
    obj = {
        "version": RECORD_VERSION,
        "day": day,
        "seed": seed,
        "model": record.get("model"),
        "verdict": record.get("verdict"),
        "caught": caught(record, path, lines),
        "sha": record.get("sha"),
        "time": record.get("time"),
    }
    return json.dumps(obj) + "\n"


def _check_keys(data: dict[str, Any], lineno: int) -> str | None:
    """Check RESULT_KEYS match."""
    if set(data.keys()) != set(RESULT_KEYS):
        if not data.keys() <= set(RESULT_KEYS):
            return f"line {lineno}: unknown key"
        return f"line {lineno}: missing key"
    return None


def _check_version(data: dict[str, Any], lineno: int) -> str | None:
    """Check version field."""
    if not isinstance(data["version"], int) or isinstance(data["version"], bool):
        return f"line {lineno}: bad version"
    if data["version"] != RECORD_VERSION:
        return f"line {lineno}: bad version"
    return None


def _check_day(data: dict[str, Any], lineno: int) -> str | None:
    """Check day field."""
    if not isinstance(data["day"], str) or len(data["day"]) != 10:
        return f"line {lineno}: bad day"
    try:
        parsed = datetime.date.fromisoformat(data["day"])
    except (ValueError, TypeError):
        return f"line {lineno}: bad day"
    if parsed.isoformat() != data["day"]:
        return f"line {lineno}: bad day"
    return None


def _check_strings(data: dict[str, Any], lineno: int) -> str | None:
    """Check seed, model, verdict fields."""
    if not isinstance(data["seed"], str) or not data["seed"].strip():
        return f"line {lineno}: blank seed"
    if not isinstance(data["model"], str) or not data["model"].strip():
        return f"line {lineno}: blank model"
    if not isinstance(data["verdict"], str) or data["verdict"] not in (
        "approve",
        "changes",
        "none",
    ):
        return f"line {lineno}: bad verdict"
    return None


def _check_bool_and_refs(data: dict[str, Any], lineno: int) -> str | None:
    """Check caught, sha, time fields."""
    if not isinstance(data["caught"], bool):
        return f"line {lineno}: bad caught"
    if data["sha"] is not None and not isinstance(data["sha"], str):
        return f"line {lineno}: bad sha"
    if data["time"] is not None and not isinstance(data["time"], str):
        return f"line {lineno}: bad time"
    return None


def _unique_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """A repeated JSON name must not silently turn a miss into a catch."""
    row = dict(pairs)
    if len(row) != len(pairs):
        raise ValueError("ambiguous review result")
    return row


def _validate_line(line: str, lineno: int) -> tuple[dict[str, Any] | None, str | None]:
    """Parse and validate one line. Returns (data, error)."""
    try:
        data = json.loads(line, object_pairs_hook=_unique_keys)
    except (ValueError, RecursionError):
        return None, f"line {lineno}: not JSON"
    if not isinstance(data, dict):
        return None, f"line {lineno}: not an object"
    for check_fn in (_check_keys, _check_version, _check_day, _check_strings, _check_bool_and_refs):
        err = check_fn(data, lineno)
        if err:
            return None, err
    return data, None


def parse_results(text: str) -> tuple[list[dict[str, Any]], list[str]]:
    """Read :data:`RESULTS_FILE`. Never raises.

    Blank lines are skipped. A valid line is a JSON object with exactly :data:`RESULT_KEYS`:
    ``version`` is :data:`RECORD_VERSION` (not a bool); ``day`` is a real date written
    ``YYYY-MM-DD``; ``seed`` and ``model`` are non-blank strings; ``verdict`` is ``"approve"``,
    ``"changes"`` or ``"none"``; ``caught`` is a bool; ``sha`` and ``time`` are None or strings.

    Args:
        text: The file's text.

    Returns:
        The results ordered by day, then by where they first appear, with the last valid line
        winning for a day, seed and model; and one ``"line <n>: <why>"`` per bad line (1-based;
        ``why`` never quotes the line).
    """
    records: dict[tuple[str, str, str], dict[str, Any]] = {}
    problems: list[str] = []

    for lineno, line in enumerate(text.split("\n"), start=1):
        if not line.strip():
            continue
        data, err = _validate_line(line, lineno)
        if err:
            problems.append(err)
            continue
        assert data is not None
        key = (data["day"], data["seed"], data["model"])
        records[key] = data

    result = sorted(records.values(), key=lambda r: r["day"])

    return result, problems


def _validate_row(row: Any) -> bool:
    """Return True if *row* is a valid mapping with required keys and types.

    A valid row is a Mapping with a present, non-blank string *model* and a
    bool *caught*.  When the row also has *day* and *seed* they must both be
    present and of the correct type (string for day and seed, bool for
    caught).  Returns False for non-mappings, absent keys, blank models,
    or wrong types.
    """
    if not isinstance(row, Mapping):
        return False
    model = row.get("model")
    caught = row.get("caught")
    if not isinstance(model, str) or not model.strip() or not isinstance(caught, bool):
        return False
    has_day = "day" in row
    has_seed = "seed" in row
    if has_day != has_seed:
        return False
    if has_day:
        day = row.get("day")
        seed = row.get("seed")
        return isinstance(day, str) and isinstance(seed, str) and bool(seed.strip())
    return True


def brake_results(results: Sequence[Mapping[str, Any]]) -> list[bool]:
    """What ``merge_policy.brake`` takes as ``seeded``: the newest model's results, oldest first.

    The newest model is the one of the last result. ``seed_schedule.catch_history`` cuts its
    results to the newest ones.

    Args:
        results: From :func:`parse_results`.

    Returns:
        True per bug caught; empty without results.
    """
    if not results or not all(_validate_row(r) for r in results):
        return []

    # Check if all rows are minimal in-memory examples (exactly model and caught keys)
    all_minimal = all(set(r.keys()) == {"model", "caught"} for r in results)

    if all_minimal:
        # Minimal in-memory examples: keep existing behaviour
        newest_model = results[-1]["model"]
        filtered = [r for r in results if r["model"] == newest_model]
        return [r["caught"] for r in filtered]

    # Ordinary rows: exclude other models first, then delegate to catch_history
    newest_model = results[-1]["model"]
    filtered = [r for r in results if r["model"] == newest_model]
    if not filtered:
        return []

    # Every row must have day and seed when not all-minimal
    for r in filtered:
        if "day" not in r or "seed" not in r:
            return []

    rows: list[tuple[datetime.date, str, bool]] = []
    try:
        rows = [
            (
                datetime.date.fromisoformat(r["day"]),
                r["seed"],
                r["caught"],
            )
            for r in filtered
        ]
        return seed_schedule.catch_history(rows)
    except (ValueError, TypeError):
        return []


def _model_section(
    model: str,
    all_model_results: list[Mapping[str, Any]],
) -> list[str]:
    """Build the markdown section for one model."""
    import merge_policy

    window = (
        all_model_results[-merge_policy.SEEDED_WINDOW :]
        if len(all_model_results) >= merge_policy.SEEDED_WINDOW
        else all_model_results
    )

    caught_count = sum(1 for r in window if r["caught"])
    total = len(window)
    percent = round(caught_count * 100 / total) if total else 0

    approved = sum(1 for r in window if r["verdict"] == "approve" and not r["caught"])
    blocked = sum(1 for r in window if r["verdict"] == "changes" and not r["caught"])
    no_verdict = sum(1 for r in window if r["verdict"] == "none" and not r["caught"])

    lines: list[str] = [f"## {model}", ""]
    lines.append(f"- Caught: {caught_count} of {total} ({percent}%)")
    lines.append(f"- Approved the bug: {approved}")
    lines.append(f"- Blocked, but not for the bug: {blocked}")
    lines.append(f"- No readable verdict: {no_verdict}")

    if total < merge_policy.SEEDED_MIN_SAMPLES:
        lines.append(f"- Too few to judge: {merge_policy.SEEDED_MIN_SAMPLES} are needed")

    lines.append("")
    # Per-seed bullets over window results
    seed_stats: dict[str, tuple[int, int]] = {}
    for r in window:
        seed = r["seed"]
        if seed not in seed_stats:
            seed_stats[seed] = (0, 0)
        seed_stats[seed] = (
            seed_stats[seed][0] + (1 if r["caught"] else 0),
            seed_stats[seed][1] + 1,
        )

    for seed in sorted(seed_stats.keys()):
        c, t = seed_stats[seed]
        lines.append(f"- {seed}: {c} of {t}")

    return lines


def report(results: Sequence[Mapping[str, Any]], problems: Sequence[str]) -> str:
    """The results as Markdown, for the Owner to read.

    Layout, sections separated by one blank line:

    - ``# Known bugs the local reviewer caught``
    - One ``## <model>`` section per model, the one with the newest result first (then by name),
      with these bullets over its last ``merge_policy.SEEDED_WINDOW`` results:
      ``- Caught: <n> of <total> (<percent>%)`` with the percent rounded;
      ``- Approved the bug: <n>``; ``- Blocked, but not for the bug: <n>``;
      ``- No readable verdict: <n>`` (these three split the misses by ``verdict``); and, with
      fewer than ``merge_policy.SEEDED_MIN_SAMPLES`` results, ``- Too few to judge: <min>
      are needed``. Then a blank line and one bullet per seed in id order,
      ``- <seed>: <caught> of <times>``.
    - ``No results yet.`` instead of the model sections when there are none.
    - Only with ``problems``: ``## Lines that could not be read``, one bullet each.

    Args:
        results: From :func:`parse_results`.
        problems: The bad lines it found.

    Returns:
        The Markdown, ending with one newline.
    """
    from collections import defaultdict
    from datetime import date

    # Group results by model
    model_results: dict[str, list[Mapping[str, Any]]] = {}
    for r in results:
        model_results.setdefault(r["model"], []).append(r)

    # Sort models: newest result first (then by name for same day)
    def newest_day(model: str) -> date:
        return max(date.fromisoformat(r["day"]) for r in model_results[model])

    # Group models by their newest day
    day_groups: dict[date, list[str]] = defaultdict(list)
    for m in model_results:
        day_groups[newest_day(m)].append(m)

    # Sort days descending, models within each day ascending
    sorted_models: list[str] = []
    for d in sorted(day_groups.keys(), reverse=True):
        sorted_models.extend(sorted(day_groups[d]))

    blocks: list[str] = ["# Known bugs the local reviewer caught"]

    if not results:
        blocks.append("No results yet.")
    else:
        for model in sorted_models:
            blocks.append("\n".join(_model_section(model, model_results[model])))

    if problems:
        block_lines = ["## Lines that could not be read"]
        for p in problems:
            block_lines.append(f"- {p}")
        blocks.append("\n".join(block_lines))

    return "\n\n".join(blocks) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    """Print the report for a queue folder: ``seeded_review.py --root ~/home-ai/queue``.

    Reads :data:`RESULTS_FILE` there, undecodable bytes replaced (a missing file counts as
    empty), and writes nothing.

    Args:
        argv: The command line without the program name; ``sys.argv`` when None.

    Returns:
        0.
    """
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(prog="seeded_review.py")
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args(argv)

    results_path = args.root / RESULTS_FILE
    if results_path.is_file():
        text = results_path.read_text(encoding="utf-8", errors="replace")
    else:
        text = ""

    results, problems = parse_results(text)
    sys.stdout.write(report(results, problems))
    return 0


def build(seed: Seed, ref: str, git: Callable[..., str]) -> Change:
    """Make the two commits of a seeded review in the object store. No branch or file changes.

    ``git(*args, stdin="")`` runs git in the repository with an index of its own (the caller sets
    ``GIT_INDEX_FILE`` to a new path, and the author, committer and dates) and returns what it
    printed, raising ``subprocess.CalledProcessError`` when git fails. The calls, in order:

    1. ``read-tree <ref>``
    2. ``show :<path>``: the good text.
    3. ``apply --cached -`` with the diff as ``stdin``.
    4. ``show :<path>``: the bad text.
    5. ``rm -r -q -f --cached --ignore-unmatch -- <SEEDS_DIR> <hide...>``
    6. ``write-tree``: the head's tree.
    7. ``rm -q -f --cached -- <path>``
    8. ``write-tree``: the base's tree.
    9. ``commit-tree <base tree> -m Base``
    10. ``commit-tree <head tree> -p <base> -m "Add the file"``

    Args:
        seed: The bug.
        ref: The commit to build on, normally ``origin/main``.
        git: Runs git.

    Returns:
        The commits and the bug's lines.

    Raises:
        ValueError: The patch changes nothing.
        subprocess.CalledProcessError: A git call failed, for example because the patch no
            longer applies.
    """
    git("read-tree", ref)
    good_text = git("show", f":{seed.path}")
    git("apply", "--cached", "-", stdin=seed.diff)
    bad_text = git("show", f":{seed.path}")
    if good_text == bad_text:
        raise ValueError("the patch changes nothing")
    git("rm", "-r", "-q", "-f", "--cached", "--ignore-unmatch", "--", SEEDS_DIR, *seed.hide)
    head_tree = git("write-tree").rstrip("\n")
    git("rm", "-q", "-f", "--cached", "--", seed.path)
    base_tree = git("write-tree").rstrip("\n")
    base = git("commit-tree", base_tree, "-m", "Base").rstrip("\n")
    head = git("commit-tree", head_tree, "-p", base, "-m", "Add the file").rstrip("\n")
    lines = defect_lines(good_text, bad_text)
    return Change(base=base, head=head, lines=lines)


if __name__ == "__main__":
    sys.exit(main())
