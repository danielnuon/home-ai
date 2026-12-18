"""Areas, notes and Capture (spec v2 8.1): the vault through the ``aivault`` service."""

from fastapi import APIRouter

from control_center.contract.vault import (
    AreaDetail,
    AreasOverview,
    CaptureRequest,
    CaptureResult,
    NoteView,
    VaultClass,
    VaultToday,
)
from control_center.routes import BackendsDep, StepUp

router = APIRouter()


@router.get("/areas")
def areas(backends: BackendsDep) -> AreasOverview:
    """Every area with its rollup counts."""
    return backends.vault.areas()


@router.get("/areas/{slug}")
def area(slug: str, backends: BackendsDep, step_up: StepUp = None) -> AreaDetail:
    """One area's projects, due and overdue items, waiting items and obligations."""
    return backends.vault.area(slug, step_up)


@router.get("/notes/{cls}/{rel:path}")
def note(cls: VaultClass, rel: str, backends: BackendsDep, step_up: StepUp = None) -> NoteView:
    """One note, read-only; a restricted one needs the Owner's passkey proof once."""
    return backends.vault.note(cls, rel, step_up)


@router.get("/vault-today")
def vault_today(backends: BackendsDep) -> VaultToday:
    """The vault section of Today."""
    return backends.vault.today()


@router.post("/capture")
def capture(body: CaptureRequest, backends: BackendsDep) -> CaptureResult:
    """File a quick note under the class's ``captures/`` folder."""
    return backends.vault.capture(body)
