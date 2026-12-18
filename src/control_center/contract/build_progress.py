"""Where the system build stands, for Today's temporary System build widget (decision 249).

The kept v1 platform base, then the lean pivot plan's phases 0 to 3 (decision 251,
``spec/pivot-plan.md``), with each one's state, the slice in focus and what is next.
Claude threads keep `control_center/data/build_progress.json` current with each merge that moves
a phase, so it ships with the release that changes it. Retire it with the widget once the system
is built.
"""

from typing import Literal

from control_center.contract.base import ContractModel

PhaseState = Literal["done", "building", "waiting", "optional"]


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
