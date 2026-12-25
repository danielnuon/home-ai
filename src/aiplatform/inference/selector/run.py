"""Run a selection from candidates to a report (spec 8.2, 8.6, 8.8, 8.9).

A run only reports. It never writes ``models.lock``: a new plan is the Owner's
decision.
"""

from __future__ import annotations

import contextlib
import json
import os
import tempfile
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from aiplatform.inference.families import Family
from aiplatform.inference.selector.bench import Bench, Card
from aiplatform.inference.selector.candidates import (
    Candidate,
    SourcePolicy,
    admission_problems,
)
from aiplatform.inference.selector.plan import (
    SelectorSettings,
    record,
    select,
)
from aiplatform.inference.selector.store import save_cards


@dataclass(frozen=True)
class RunInput:
    """Inputs for a selection run.

    Attributes:
        candidates: The candidates to consider.
        policy: The source policy for admission checks.
        vendor_files: Vendor files keyed by candidate name.
        families: The families to measure.
        settings: The selector settings.
    """

    candidates: tuple[Candidate, ...]
    policy: SourcePolicy
    vendor_files: Mapping[str, dict[str, str]]
    families: tuple[Family, ...]
    settings: SelectorSettings


def _dt_to_iso(dt: datetime) -> str:
    """Convert a datetime to an ISO-8601 string."""
    return dt.isoformat()


def run_selection(
    given: RunInput,
    bench: Bench,
    folder: Path,
    now: Callable[[], datetime],
    stop: Callable[[], bool],
) -> dict[str, Any]:
    """Run selection from candidates to a report.

    Args:
        given: The run inputs.
        bench: The benchmark to measure candidates.
        folder: The folder to write results into.
        now: A callable returning the current time.
        stop: A callable returning True when the run should stop.

    Returns:
        The report dictionary.

    Raises:
        ValueError: If candidate names are not unique.
        Exception: Exceptions from the bench propagate after cards are saved.
    """
    started = now()
    measured_ts = _dt_to_iso(started)

    # Check unique candidate names
    names = [c.name for c in given.candidates]
    seen: set[str] = set()
    for name in names:
        if name in seen:
            raise ValueError(f"duplicate candidate name: {name}")
        seen.add(name)

    refused: dict[str, list[str]] = {}
    cards: list[Card] = []
    measured: list[list[Any]] = []

    # Evaluate each candidate in order
    for candidate in given.candidates:
        name = candidate.name

        # Check if vendor files exist for this candidate
        if name not in given.vendor_files:
            refused[name] = ["no vendor files to compare with"]
            continue

        # Check admission problems
        problems = admission_problems(candidate, given.policy, given.vendor_files[name])
        if problems:
            refused[name] = problems
            continue

        # Admitted: measure on each family
        for family in given.families:
            if stop():
                # Save cards so far before stopping
                save_cards(folder / "cards.json", cards, measured_ts)
                # Build incomplete report
                report = {
                    "complete": False,
                    "finished": _dt_to_iso(now()),
                    "measured": measured,
                    "plan": None,
                    "refused": refused,
                    "started": _dt_to_iso(started),
                    "version": 1,
                }
                _write_report(folder / "selection.json", report)
                return report

            try:
                card = bench.measure(candidate, family)
            except Exception:
                # Exception from the bench propagates after the cards so far
                # were saved
                save_cards(folder / "cards.json", cards, measured_ts)
                raise

            if card is not None:
                cards.append(card)
                measured.append([candidate.name, family.value, card.score])

    # Run completed successfully
    finished = now()

    # Build plan
    catalog = {c.name: c for c in given.candidates}
    plan = record(select(cards, catalog, given.settings))

    report = {
        "complete": True,
        "finished": _dt_to_iso(finished),
        "measured": measured,
        "plan": plan,
        "refused": refused,
        "started": _dt_to_iso(started),
        "version": 1,
    }

    # Save cards so far
    save_cards(folder / "cards.json", cards, measured_ts)

    # Write report atomically
    _write_report(folder / "selection.json", report)

    return report


def _write_report(path: Path, report: dict[str, Any]) -> None:
    """Atomically write a report to *path* with sorted keys."""
    parent = path.parent
    parent.mkdir(parents=True, exist_ok=True)

    content = json.dumps(report, sort_keys=True)

    fd, tmp_path = tempfile.mkstemp(dir=str(parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
        os.replace(tmp_path, str(path))
    except Exception:
        with contextlib.suppress(OSError):
            os.unlink(tmp_path)
        raise
