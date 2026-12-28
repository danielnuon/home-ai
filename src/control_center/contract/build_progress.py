"""Where the system build stands, for Today's temporary System build widget (decision 249).

The kept v1 platform base, then the lean pivot plan's phases 0 to 3 (decision 251,
``spec/pivot-plan.md``), with each one's state, the slice in focus and what is next.
Claude threads keep `control_center/data/build_progress.json` current with each merge that moves
a phase, so it ships with the release that changes it. Retire it with the widget once the system
is built.
"""

from datetime import datetime
from typing import Literal

from pydantic import Field

from control_center.contract.base import ContractModel

PhaseState = Literal["done", "building", "waiting", "optional"]


class BuildMilestone(ContractModel):
    """One acceptance milestone independent of the queue.

    First counts in full too. Later is outside both required totals.
    """

    id: str = Field(min_length=1)
    group: str = Field(min_length=1)
    scope: Literal["first", "full", "later"]
    title: str = Field(min_length=1)
    state: Literal["done", "building", "verify", "waiting", "unplanned"]
    detail: str = Field(min_length=1)
    evidence: str = Field(min_length=1)
    # Merge-only items must opt into done; all other automatic promotions stop at verify.
    tasks: list[str] = Field(default_factory=list, exclude=True)
    """Public tasks required by trusted release metadata."""
    finish: Literal["done", "verify"] = Field(default="verify", exclude=True)
    """Automatic promotions stop at verify; merge-only items opt into done."""
    activity: str = ""
    """A short count summary."""


class BuildRoadmap(ContractModel):
    """A versioned list of milestones for the release plan.

    This is a dated release snapshot.
    """

    version: Literal[1]
    milestones: list[BuildMilestone] = Field(min_length=1)
    reported: datetime | None = None
    """Timestamp of the validated report behind the live counts; absent for the baseline plan."""


class BuildPhase(ContractModel):
    """One phase of the build plan."""

    id: str
    name: str
    about: str
    """What the phase builds, in plain words (from the pivot plan)."""
    state: PhaseState
    slices_done: int | None
    """Slices merged, where the phase is planned in slices; None for phases built whole."""
    slices_total: int | None
    note: str


class BuildFocus(ContractModel):
    """The phase and slice the build is on now."""

    phase: str
    slice: str
    title: str
    note: str


class BuildProgress(ContractModel):
    """The build plan's phases, the focus and what comes next."""

    updated: str
    """The date the file was last brought up to date, YYYY-MM-DD."""
    focus: BuildFocus
    next: list[str]
    phases: list[BuildPhase]
    roadmap: BuildRoadmap | None = None
    """A dated release snapshot of acceptance milestones."""
