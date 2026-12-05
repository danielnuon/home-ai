"""Release versions and their notes: calendar versions, `vYYYY.M.N` (decision 228).

`v2026.12.3` is the third release in December 2026. CI's release workflow tags a commit on
`main` only after every check passed on it, so a version means "this passed CI"; the update
watcher offers versions, never a bare commit. The tag is a label for people: the passkey still
approves the full commit id (`descriptor.py`), which a tag cannot change.

The notes come from each merged pull request's "Release note:" line, grouped by its labels.
Standard library only: CI runs this module without installing the project.
"""

import re
from collections.abc import Iterable, Mapping
from datetime import date
from typing import Any

TAG = re.compile(r"^v(\d{4})\.(1[0-2]|[1-9])\.([1-9]\d*)$")
"""A release tag: `v`, the year, the month without a leading zero, and the release number."""

NOTE = re.compile(r"^\W*release note\W*:\**\s*(.*?)\s*$", re.IGNORECASE)
"""The "Release note:" line of a pull request body, bold or not."""

GROUPS: tuple[tuple[str, str], ...] = (
    ("security", "Security"),
    ("feature", "New"),
    ("fix", "Fixes"),
)
"""Labels that group notes, in the order shown; anything else goes under "Other changes"."""

FLAGS: tuple[tuple[str, str], ...] = (
    ("desk", "Needs the desk: part of this release is installed from the desk, not from Brain."),
    ("migration", "Includes a database change."),
)
"""Labels that put a warning at the top of the notes."""

MERGED = re.compile(r"^Merge pull request #(\d+) from |\(#(\d+)\)$")
"""A first-parent subject on `main` that names its pull request: a merge commit or a squash."""

HIDDEN = "internal"
"""A pull request with this label (CI, docs, tests) is left out of the notes."""


def parse(tag: str) -> tuple[int, int, int] | None:
    """The (year, month, number) of a release tag, or None if `tag` is not one.

    Args:
        tag: A git tag name, such as `v2026.12.3`.

    Returns:
        The three numbers, or None.
    """
    match = TAG.match(tag)
    if not match:
        return None
    return int(match.group(1)), int(match.group(2)), int(match.group(3))


def newest(tags: Iterable[str]) -> str | None:
    """The highest release tag among `tags`, ignoring anything that is not one.

    Args:
        tags: Tag names.

    Returns:
        The newest release tag, or None if there is none.
    """
    versions = [(key, tag) for tag in tags if (key := parse(tag)) is not None]
    return max(versions)[1] if versions else None


def next_version(tags: Iterable[str], today: date) -> str:
    """The tag for a release made `today`, after the release tags in `tags`.

    The number restarts at 1 each month. A month that already has releases continues from its
    highest number. If the newest tag is from a later month than `today` (a clock set wrong),
    numbering continues in that month, so versions never go backwards.

    Args:
        tags: Existing tag names; ones that are not release tags are ignored.
        today: The release date.

    Returns:
        The new tag, such as `v2026.12.4`.
    """
    latest = newest(tags)
    year, month = today.year, today.month
    if latest is None:
        return f"v{year}.{month}.1"
    last = parse(latest)
    assert last is not None  # newest() only returns release tags
    if (last[0], last[1]) >= (year, month):
        return f"v{last[0]}.{last[1]}.{last[2] + 1}"
    return f"v{year}.{month}.1"


def display(tag: str) -> str:
    """A release tag as people read it: `v2026.12.3` becomes `2026.12.3`.

    Args:
        tag: A release tag.

    Returns:
        The version without its `v`.
    """
    return tag[1:] if parse(tag) else tag


def pr_numbers(subjects: Iterable[str]) -> list[int]:
    """The pull requests named by first-parent commit subjects, oldest first, without repeats.

    Args:
        subjects: Commit subjects, newest first, as `git log --first-parent` prints them.

    Returns:
        Pull request numbers, oldest first.
    """
    numbers: list[int] = []
    for subject in reversed(list(subjects)):
        match = MERGED.search(subject.strip())
        if match:
            number = int(match.group(1) or match.group(2))
            if number not in numbers:
                numbers.append(number)
    return numbers


def note_of(pr: Mapping[str, Any]) -> str:
    """A pull request's release note: its "Release note:" line, or else its title.

    Args:
        pr: A pull request with `title` and `body`, as GitHub's API returns it.

    Returns:
        One line of plain text.
    """
    for line in str(pr.get("body") or "").splitlines():
        match = NOTE.match(line)
        if match and match.group(1) and not match.group(1).startswith("<!--"):
            return match.group(1)
    return str(pr.get("title") or "").strip()


def labels_of(pr: Mapping[str, Any]) -> set[str]:
    """The names of a pull request's labels.

    Args:
        pr: A pull request; `labels` is a list of names or of objects with a `name`.

    Returns:
        The label names.
    """
    names: set[str] = set()
    for label in pr.get("labels") or []:
        name = label.get("name") if isinstance(label, Mapping) else label
        if isinstance(name, str):
            names.add(name)
    return names


def release_notes(prs: Iterable[Mapping[str, Any]]) -> str:
    """The notes for a release: warnings first, then each group's notes, as Markdown.

    Args:
        prs: The pull requests merged since the previous release, each with `number`, `title`,
            `body` and `labels`.

    Returns:
        The notes. A release whose changes are all internal says so in one line.
    """
    shown: list[tuple[set[str], str]] = []
    warnings: list[str] = []
    for pr in prs:
        labels = labels_of(pr)
        for flag, text in FLAGS:
            if flag in labels and text not in warnings:
                warnings.append(text)
        if HIDDEN in labels:
            continue
        number = pr.get("number")
        suffix = f" (#{number})" if isinstance(number, int) else ""
        shown.append((labels, f"- {note_of(pr)}{suffix}"))
    lines = [f"**{text}**" for text in warnings]
    used: set[int] = set()
    for label, heading in [*GROUPS, ("", "Other changes")]:
        group = [
            line
            for index, (labels, line) in enumerate(shown)
            if index not in used and (label in labels or not label)
        ]
        used.update(i for i, (labels, _) in enumerate(shown) if not label or label in labels)
        if group:
            lines += ["", f"### {heading}", *group]
    if not shown:
        lines += ["", "Behind-the-scenes changes only (checks, tests or docs)."]
    return "\n".join(lines).strip() + "\n"
