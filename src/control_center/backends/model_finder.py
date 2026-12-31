"""FileFinder: read the last test run of other models from a report file.

Turns the selector's report file into a ModelFinder result. It only reads.
"""

import json
import math
import os
from datetime import datetime
from pathlib import Path
from typing import Any

from aiplatform.inference.families import Family
from aiplatform.inference.lock import ModelsLock
from control_center.backends.local_queue import read_export
from control_center.contract.finder import (
    FinderRefusal,
    FinderRow,
    ModelFinder,
)


class FileFinder:
    """Read the last test run report and present it as a ModelFinder."""

    def __init__(self, path: Path, lock: ModelsLock) -> None:
        """Initialize the file finder.

        Args:
            path: The report file path.
            lock: The models lock for current assignments.
        """
        self._path = path
        self._lock = lock

    def latest(self) -> ModelFinder:
        """Return the last test run result from the report file.

        Returns:
            A ModelFinder with the parsed report data.
        """
        try:
            raw = read_export(self._path)
        except ValueError:
            return self._unavailable("The last test run can't be read.")
        except OSError:
            if os.path.exists(self._path):
                return self._unavailable("The last test run can't be read.")
            return self._unavailable("No other models have been tested yet.")

        try:
            report = json.loads(raw)
        except (ValueError, TypeError, KeyError, AttributeError):
            return self._unavailable("The last test run can't be read.")

        try:
            return self._parse(report)
        except (ValueError, TypeError, KeyError, AttributeError):
            return self._unavailable("The last test run can't be read.")

    def _unavailable(self, problem: str) -> ModelFinder:
        """Return an unavailable ModelFinder with the given problem."""
        return ModelFinder(
            available=False,
            problem=problem,
            started=None,
            finished=None,
            complete=False,
            tested=0,
            rows=[],
            refused=[],
        )

    def _parse(self, report: dict[str, Any]) -> ModelFinder:
        """Parse the report dict into a ModelFinder.

        Args:
            report: The parsed JSON report.

        Returns:
            A ModelFinder with the report data.
        """
        self._check_version(report)
        started = datetime.fromisoformat(report["started"])
        finished = datetime.fromisoformat(report["finished"])
        complete = report["complete"]
        measured = report["measured"]
        plan = report.get("plan")
        refused_raw = report.get("refused", {})

        tested_models = self._count_tested(measured)
        refused = self._build_refused(refused_raw)
        found_data = self._build_found_data(plan)
        measured_data = self._build_measured_data(measured)
        rows = self._build_rows(complete, measured_data, found_data)

        return ModelFinder(
            available=True,
            problem="",
            started=started.isoformat(),
            finished=finished.isoformat(),
            complete=complete,
            tested=len(tested_models),
            rows=rows,
            refused=refused,
        )

    def _check_version(self, report: dict[str, Any]) -> None:
        """Check the report version is 1."""
        if report.get("version") != 1:
            raise ValueError("unsupported version")

    def _count_tested(self, measured: list[Any]) -> set[str]:
        """Count the number of different tested models.

        Args:
            measured: The measured list from the report.

        Returns:
            A set of model names.
        """
        tested: set[str] = set()
        for row in measured:
            tested.add(row[0])
        return tested

    def _build_refused(self, refused_raw: dict[str, Any]) -> list[FinderRefusal]:
        """Build sorted refused list from raw data.

        Args:
            refused_raw: The raw refused dict from the report.

        Returns:
            A sorted list of FinderRefusal.
        """
        refused_clean: dict[str, list[str]] = {}
        for model, reasons in refused_raw.items():
            clean_name = _clean_name(model)
            if clean_name not in refused_clean:
                if len(refused_clean) >= 200:
                    break
                clean_reasons = self._clean_reasons(reasons)
                if clean_reasons:
                    refused_clean[clean_name] = clean_reasons

        return [
            FinderRefusal(name=name, reasons=refused_clean[name])
            for name in sorted(refused_clean.keys())
        ]

    def _clean_reasons(self, reasons: list[Any]) -> list[str]:
        """Clean and limit a list of refusal reasons.

        Args:
            reasons: The raw reasons list.

        Returns:
            Cleaned reasons, at most 20.
        """
        clean_reasons: list[str] = []
        for r in reasons:
            if len(clean_reasons) >= 20:
                break
            clean_reasons.append(_clean_name(r))
        return clean_reasons

    def _build_found_data(self, plan: dict[str, Any] | None) -> dict[str, Any]:
        """Build found data from the plan.

        Args:
            plan: The plan dict from the report.

        Returns:
            A dict of family -> found info.
        """
        found_data: dict[str, Any] = {}
        if plan is not None and plan.get("status") != "no_plan":
            for family, entry in plan.get("families", {}).items():
                score = entry.get("score")
                tps = entry.get("decode_tps")
                _validate_score(score)
                _validate_speed(tps)
                found_data[family] = {
                    "model": entry.get("model", ""),
                    "score": score,
                    "tps": tps,
                }
        return found_data

    def _build_measured_data(self, measured: list[Any]) -> dict[tuple[str, str], Any]:
        """Build measured data lookup keyed by (family, model).

        Args:
            measured: The measured list from the report.

        Returns:
            A dict of (family, model) -> measured info.
        """
        measured_data: dict[tuple[str, str], Any] = {}
        for row in measured:
            model = row[0]
            family = row[1]
            score = row[2]
            _validate_score(score)
            measured_data[(family, model)] = {
                "model": model,
                "score": score,
            }
        return measured_data

    def _build_rows(
        self,
        complete: bool,
        measured_data: dict[tuple[str, str], Any],
        found_data: dict[str, Any],
    ) -> list[FinderRow]:
        """Build rows for each family excluding EMBED.

        Args:
            complete: Whether the run is complete.
            measured_data: The measured data lookup keyed by (family, model).
            found_data: The found data lookup.

        Returns:
            A list of FinderRow.
        """
        families_order = [f for f in Family if f != Family.EMBED]

        rows: list[FinderRow] = []
        for family in families_order:
            family_name = family.value
            # Skip families in neither lock.assignments nor the plan
            in_lock = family in self._lock.assignments
            in_plan = family_name in found_data
            if not in_lock and not in_plan:
                continue

            current_assignment = self._lock.assignments.get(family)
            current_model = current_assignment.model if current_assignment else ""

            current_score, current_tps = self._get_current(
                family_name, measured_data, current_model
            )

            # Get current_tps from lock assignment
            if current_assignment:
                tps_val = current_assignment.decode_tps
                current_tps = tps_val if tps_val != 0 else None

            found_model, found_score, found_tps = self._get_found(family_name, found_data)

            better = self._is_better(
                complete,
                found_model,
                current_model,
                current_score,
                found_score,
            )

            rows.append(
                FinderRow(
                    family=family_name,
                    current=current_model,
                    current_score=current_score,
                    current_tps=current_tps,
                    found=found_model,
                    found_score=found_score,
                    found_tps=found_tps,
                    better=better,
                )
            )

        return rows

    def _get_current(
        self,
        family_name: str,
        measured_data: dict[tuple[str, str], Any],
        current_model: str,
    ) -> tuple[float | None, float | None]:
        """Get current model info from measured data.

        Args:
            family_name: The family name.
            measured_data: The measured data lookup keyed by (family, model).
            current_model: The current model name for this family.

        Returns:
            A tuple of (current_score, current_tps).
        """
        current_score: float | None = None
        current_tps: float | None = None
        if current_model and (family_name, current_model) in measured_data:
            m = measured_data[(family_name, current_model)]
            current_score = m["score"]
        # current_tps comes from the lock's decode_tps, not from measured data
        return current_score, current_tps

    def _get_found(
        self,
        family_name: str,
        found_data: dict[str, Any],
    ) -> tuple[str, float | None, float | None]:
        """Get found model info from plan data.

        Args:
            family_name: The family name.
            found_data: The found data lookup.

        Returns:
            A tuple of (found_model, found_score, found_tps).
        """
        found_model: str = ""
        found_score: float | None = None
        found_tps: float | None = None
        if family_name in found_data:
            fd = found_data[family_name]
            found_model = _clean_name(fd["model"])
            found_score = fd["score"]
            found_tps = fd["tps"]
        return found_model, found_score, found_tps

    def _is_better(
        self,
        complete: bool,
        found_model: str,
        current_model: str,
        current_score: float | None,
        found_score: float | None,
    ) -> bool:
        """Check if found model is better than current.

        Args:
            complete: Whether the run is complete.
            found_model: The found model name.
            current_model: The current model name.
            current_score: The current model's score.
            found_score: The found model's score.

        Returns:
            True if found is better than current.
        """
        if (
            complete
            and found_model not in ("", current_model)
            and current_score is not None
            and found_score is not None
        ):
            return found_score > current_score
        return False


def _clean_name(value: str) -> str:
    """Keep only printable characters, at most 200.

    Args:
        value: The string to clean.

    Returns:
        The cleaned string.
    """
    return "".join(c for c in str(value or "") if c.isprintable())[:200]


def _validate_score(score: float) -> None:
    """Validate a score is a finite number from 0 to 1, not a bool.

    Args:
        score: The score to validate.

    Raises:
        ValueError: If the score is invalid.
    """
    if isinstance(score, bool):
        raise ValueError("score is a bool")
    if not isinstance(score, (int, float)):
        raise ValueError("score is not a number")
    if not math.isfinite(score):
        raise ValueError("score is not finite")
    if score < 0 or score > 1:
        raise ValueError("score out of range")


def _validate_speed(speed: float) -> None:
    """Validate a speed is a finite number >= 0, not a bool.

    Args:
        speed: The speed to validate.

    Raises:
        ValueError: If the speed is invalid.
    """
    if isinstance(speed, bool):
        raise ValueError("speed is a bool")
    if not isinstance(speed, (int, float)):
        raise ValueError("speed is not a number")
    if not math.isfinite(speed):
        raise ValueError("speed is not finite")
    if speed < 0:
        raise ValueError("speed is negative")
