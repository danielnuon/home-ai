"""Idea chat routes (spec v2 §14): start, answer, frame, revise, check, confirm, list and read.

They live under ``/idea-chats`` because the old Work board already owns ``/ideas``: both used to
declare ``POST /ideas``, the board's came first, and no idea chat could be started.
"""

from fastapi import APIRouter

from control_center.contract.ideas import IdeaList, IdeaText, IdeaView
from control_center.routes import BackendsDep

router = APIRouter()


@router.post("/idea-chats")
def start_idea(body: IdeaText, backends: BackendsDep) -> IdeaView:
    """Start a conversation from a loose idea; the planner answers with its first questions."""
    return backends.ideas.start(body.text)


@router.get("/idea-chats")
def ideas(backends: BackendsDep) -> IdeaList:
    """The newest idea conversations, newest first."""
    return backends.ideas.recent()


@router.get("/idea-chats/{idea_id}")
def idea(idea_id: str, backends: BackendsDep) -> IdeaView:
    """One idea conversation; 404 when there is none."""
    return backends.ideas.get(idea_id)


@router.post("/idea-chats/{idea_id}/answer")
def answer_idea(idea_id: str, body: IdeaText, backends: BackendsDep) -> IdeaView:
    """The Owner's answer; the planner asks again or, after the last round, frames the idea."""
    return backends.ideas.answer(idea_id, body.text)


@router.post("/idea-chats/{idea_id}/frame")
def frame_idea(idea_id: str, backends: BackendsDep) -> IdeaView:
    """Frame the idea now and save its note."""
    return backends.ideas.frame(idea_id)


@router.post("/idea-chats/{idea_id}/revise")
def revise_idea(idea_id: str, body: IdeaText, backends: BackendsDep) -> IdeaView:
    """Say what to change in a framed idea; the planner frames it again. 409 unless framed."""
    return backends.ideas.revise(idea_id, body.text)


@router.post("/idea-chats/{idea_id}/check")
def check_idea(idea_id: str, backends: BackendsDep) -> IdeaView:
    """Look the idea up on the web for what exists already; 409 unless it is framed.

    Sends search words off the Mac.
    """
    return backends.ideas.check(idea_id)


@router.post("/idea-chats/{idea_id}/confirm")
def confirm_idea(idea_id: str, backends: BackendsDep) -> IdeaView:
    """Send the framed idea to the factory as a request; 409 unless it is framed."""
    return backends.ideas.confirm(idea_id)
