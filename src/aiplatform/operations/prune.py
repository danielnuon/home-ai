"""Pruning and retention (spec 12.6, 13.7).

``plan`` lists what the rules would remove or compress, with sizes, and changes nothing; ``apply``
acts only on the entries of a plan, and re-checks each one first (still under its root, not a
link, still old enough), so a file that changed after the plan was made is left alone. Brain
shows the plan before the Owner prunes by hand; the weekly job and the 75% trigger plan and apply
in one step.

Built now: temporary and scratch files older than 7 days, service logs compressed after 7 days
and deleted after 30. Container images and caches (``docker system prune``) go through the
Docker API proxy, which refuses prune calls today, and snapshot refs arrive with Phase 11 (R-52).
"""

import gzip
import shutil
import time
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

DAY = 86400.0


@dataclass(frozen=True)
class Rule:
    """Files under ``root`` matching ``pattern`` and older than ``days`` get ``action``."""

    name: str
    root: Path
    pattern: str
    days: int
    action: str  # "delete" or "compress"


@dataclass(frozen=True)
class Entry:
    """One file a plan would change."""

    path: Path
    action: str
    bytes: int
    rule: str


def default_rules(data_root: Path, log_root: Path = Path("/var/log/aiplatform")) -> list[Rule]:
    """12.6 and 13.7 as rules over this Mac's folders."""
    return [
        Rule("Scratch older than 7 days", data_root / "work" / ".scratch", "**/*", 7, "delete"),
        Rule("Temporary files older than 7 days", data_root / "tmp", "**/*", 7, "delete"),
        Rule("Service logs older than 30 days", log_root, "*.log*", 30, "delete"),
        Rule("Service logs older than 7 days", log_root, "*.log", 7, "compress"),
    ]


def _old_files(rule: Rule, now: float) -> Iterable[Path]:
    if not rule.root.is_dir():
        return
    for path in sorted(rule.root.glob(rule.pattern)):
        if path.is_symlink() or not path.is_file():
            continue
        if now - path.stat().st_mtime >= rule.days * DAY:
            yield path


def plan(rules: list[Rule], now: float | None = None) -> list[Entry]:
    """What the rules would do now. Deletion wins over compression for the same file."""
    now = time.time() if now is None else now
    chosen: dict[Path, Entry] = {}
    for rule in rules:
        for path in _old_files(rule, now):
            if path in chosen and chosen[path].action == "delete":
                continue
            if rule.action == "compress" and path.suffix == ".gz":
                continue
            chosen[path] = Entry(path, rule.action, path.stat().st_size, rule.name)
    return sorted(chosen.values(), key=lambda e: str(e.path))


def _still_valid(entry: Entry, rules: list[Rule], now: float) -> bool:
    if entry.path.is_symlink() or not entry.path.is_file():
        return False
    for rule in rules:
        if rule.name != entry.rule:
            continue
        try:
            entry.path.resolve().relative_to(rule.root.resolve())
        except ValueError:
            return False
        return now - entry.path.stat().st_mtime >= rule.days * DAY
    return False


def apply(entries: list[Entry], rules: list[Rule], now: float | None = None) -> tuple[int, int]:
    """Carry out a plan's entries that still hold.

    Args:
        entries: The plan.
        rules: The rules the plan was made with; each entry is re-checked against its rule.
        now: Seconds since the epoch; the current time by default.

    Returns:
        Files changed, and bytes freed.
    """
    now = time.time() if now is None else now
    changed = freed = 0
    for entry in entries:
        if not _still_valid(entry, rules, now):
            continue
        size = entry.path.stat().st_size
        if entry.action == "delete":
            entry.path.unlink()
            freed += size
        else:
            target = entry.path.with_name(entry.path.name + ".gz")
            with entry.path.open("rb") as source, gzip.open(target, "wb") as sink:
                shutil.copyfileobj(source, sink)
            shutil.copystat(entry.path, target)
            entry.path.unlink()
            freed += max(0, size - target.stat().st_size)
        changed += 1
    return changed, freed


def describe_bytes(count: int) -> str:
    """A size as the Backups page shows it."""
    size = float(count)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"
