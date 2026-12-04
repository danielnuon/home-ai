"""Platform updates (C18; decision 223): see what is waiting, approve it with a passkey."""

from fastapi import APIRouter

from control_center.contract.release import (
    UpdateChallenge,
    UpdateChallengeRequest,
    UpdateInstallRequest,
    UpdatesOverview,
)
from control_center.routes import BackendsDep

router = APIRouter()


@router.get("/updates")
def updates(backends: BackendsDep) -> UpdatesOverview:
    """The installed release, the waiting update and the latest install's progress."""
    return backends.releases.overview()


@router.post("/updates/challenge")
def update_challenge(body: UpdateChallengeRequest, backends: BackendsDep) -> UpdateChallenge:
    """A passkey challenge bound to this exact release."""
    return backends.releases.challenge(body.commit)


@router.post("/updates/install")
def install_update(body: UpdateInstallRequest, backends: BackendsDep) -> UpdatesOverview:
    """Pass the passkey's answer to the gate; the config applier installs from there."""
    return backends.releases.install(body.commit, body.assertion)
