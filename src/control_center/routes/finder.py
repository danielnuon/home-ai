"""The Models page's "Better models" part: what the last test run found (spec 8.6)."""

from fastapi import APIRouter

from control_center.contract.finder import ModelFinder
from control_center.routes import BackendsDep

router = APIRouter()


@router.get("/model-finder")
def model_finder(backends: BackendsDep) -> ModelFinder:
    """The last run's result; a missing report is an answer, not an error."""
    return backends.finder.latest()
