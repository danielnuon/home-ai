"""Areas, notes and Capture (spec v2 8.1): the vault through the ``aivault`` service."""

from fastapi import APIRouter

from control_center.contract.vault import (
    AreaDetail,
    AreasOverview,
    CaptureRequest,
    CaptureResult,
    FileCaptureRequest,
    FileCaptureResult,
    JobStart,
    JobStarted,
    NoteView,
    RecentFolder,
    RecentNotes,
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


@router.get("/vault-recent/{folder}")
def vault_recent(folder: RecentFolder, backends: BackendsDep) -> RecentNotes:
    """The newest captures or drafts."""
    return backends.vault.recent(folder)


@router.post("/capture")
def capture(body: CaptureRequest, backends: BackendsDep) -> CaptureResult:
    """File a quick note under the class's ``captures/`` folder."""
    return backends.vault.capture(body)


@router.post("/capture/file")
def file_capture(body: FileCaptureRequest, backends: BackendsDep) -> FileCaptureResult:
    """Move one capture to its place in the same class."""
    return backends.vault.file_capture(body)


@router.post("/capture/jobs", status_code=202)
def start_job(body: JobStart, backends: BackendsDep) -> JobStarted:
    """Start a draft, summary or triage job; a triage is told the internal areas."""
    areas: list[tuple[str, str]] = []
    if body.kind == "triage":
        cards = backends.vault.areas().areas
        areas = [(card.slug, card.name) for card in cards if card.cls == "internal"]
    return backends.vault_jobs.start(body, areas)
