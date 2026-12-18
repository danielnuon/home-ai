"""Personas (decision 258): who each persona is and what it may touch. Read-only."""

from fastapi import APIRouter

from control_center.contract.personas import PersonaDetail, PersonasOverview
from control_center.routes import BackendsDep

router = APIRouter()


@router.get("/personas")
def personas(backends: BackendsDep) -> PersonasOverview:
    """Every persona file, sorted by id, and any the loader refused."""
    return backends.personas.overview()


@router.get("/personas/{persona_id}")
def persona(persona_id: str, backends: BackendsDep) -> PersonaDetail:
    """One persona with its prompt; 404 when there is none or its file is refused."""
    return backends.personas.get(persona_id)
