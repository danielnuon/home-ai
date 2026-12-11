"""Where the system build stands (decision 249), for Today's temporary System build widget."""

import json
from functools import cache
from importlib.resources import files

from fastapi import APIRouter

from control_center.contract.build_progress import BuildProgress

router = APIRouter()


@cache
def load_build_progress() -> BuildProgress:
    """The build progress file shipped with this release, checked against the contract."""
    text = files("control_center").joinpath("data", "build_progress.json").read_text("utf-8")
    return BuildProgress.model_validate(json.loads(text))


@router.get("/build-progress")
def build_progress() -> BuildProgress:
    """The build plan's phases with each one's state, the slice in focus and what is next."""
    return load_build_progress()
