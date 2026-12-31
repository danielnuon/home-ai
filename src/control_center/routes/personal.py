"""Today, personal records, finance, Setup, search and chat."""

from datetime import UTC, datetime
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Query, Request

from control_center.backends.errors import BackendError
from control_center.contract.common import Principal
from control_center.contract.personal import (
    Case,
    CaseAction,
    FinanceOverview,
    PersonalOverview,
    SetupAction,
    SetupStep,
)
from control_center.contract.today import (
    ChatEdit,
    ChatLearning,
    ChatPin,
    ChatSend,
    ChatThread,
    ChatTitle,
    SearchResult,
    SearchResults,
    SearchSection,
    TodayOverview,
)
from control_center.routes import BackendsDep, StepUp
from control_center.today import build_today

router = APIRouter()


@router.get("/today")
def today(request: Request, backends: BackendsDep) -> TodayOverview:
    """Everything on Today in one response."""
    live = request.app.state.config.data == "live"
    return build_today(backends, datetime.now(UTC), live=live)


@router.get("/personal")
def personal(backends: BackendsDep) -> PersonalOverview:
    """Cases, domains and recent automatic changes."""
    return backends.engine.personal()


@router.post("/cases/{case_id}/action")
def case_action(case_id: str, body: CaseAction, backends: BackendsDep) -> Case:
    """Mark a case done, snooze it or reopen it."""
    return backends.engine.case_action(case_id, body)


@router.post("/changes/{change_id}/undo")
def undo_change(change_id: str, backends: BackendsDep) -> PersonalOverview:
    """Undo an automatic change."""
    return backends.engine.undo_change(change_id)


@router.get("/finance/{principal}")
def finance(principal: Principal, backends: BackendsDep, step_up: StepUp = None) -> FinanceOverview:
    """Finance for one principal; answers 403 step_up_required until the passkey is given."""
    return backends.engine.finance(principal, step_up)


@router.get("/setup")
def setup_steps(backends: BackendsDep) -> list[SetupStep]:
    """Every Setup step."""
    return backends.engine.setup_steps()


@router.post("/setup/{step_id}")
def setup_action(step_id: str, body: SetupAction, backends: BackendsDep) -> SetupStep:
    """Start, defer, resume or redo a step."""
    return backends.engine.setup_action(step_id, body)


@router.get("/search")
def search(backends: BackendsDep, q: Annotated[str, Query(max_length=200)] = "") -> SearchResults:
    """Search everything the Owner can see."""
    results = backends.engine.search(q)
    return _with_notes(results, backends, q) if q.strip() else results


def _with_notes(results: SearchResults, backends: BackendsDep, query: str) -> SearchResults:
    """``results`` with the matching notes after them.

    An outage is said in the section's name, so it never looks like "nothing matched", and the
    past chats still show.
    """
    try:
        hits = backends.vault.search(query).hits
    except BackendError:
        notes = SearchSection(name="Notes can't be searched right now", results=[])
    else:
        if not hits:
            return results
        found = [
            SearchResult(
                id=f"{hit.cls}/{hit.rel}",
                title=hit.title,
                meta=hit.snippet,
                href=f"/notes/{hit.cls}/{quote(hit.rel)}",
            )
            for hit in hits
        ]
        notes = SearchSection(name="Notes", results=found)
    return results.model_copy(update={"sections": [*results.sections, notes]})


@router.get("/chat/{lead_id}")
def chat_thread(lead_id: str, backends: BackendsDep, thread: str | None = None) -> ChatThread:
    """Chat with a lead: its threads, and the messages of `thread` (none for a new chat)."""
    return backends.chat.thread(lead_id, thread)


@router.post("/chat/{lead_id}")
async def chat_send(lead_id: str, body: ChatSend, backends: BackendsDep) -> ChatThread:
    """Send a message. Async because the mock chat streams its reply on the event loop."""
    return backends.chat.send(lead_id, body.text, body.thread_id, body.temporary)


@router.post("/chat/{lead_id}/{thread_id}/keep")
def chat_keep(lead_id: str, thread_id: str, backends: BackendsDep) -> ChatThread:
    """Keep a temporary chat: it becomes a normal thread (spec 15.9.6)."""
    return backends.chat.keep(lead_id, thread_id)


@router.put("/chat/{lead_id}/{thread_id}/learning")
def chat_learning(
    lead_id: str, thread_id: str, body: ChatLearning, backends: BackendsDep
) -> ChatThread:
    """Turn "Don't learn from this chat" off or on (spec 15.9.6)."""
    return backends.chat.set_learning(lead_id, thread_id, body.learning)


@router.put("/chat/{lead_id}/{thread_id}/title")
def chat_rename(lead_id: str, thread_id: str, body: ChatTitle, backends: BackendsDep) -> ChatThread:
    """Give a chat another name."""
    return backends.chat.rename(lead_id, thread_id, body.title)


@router.put("/chat/{lead_id}/{thread_id}/pinned")
def chat_pin(lead_id: str, thread_id: str, body: ChatPin, backends: BackendsDep) -> ChatThread:
    """Keep a chat at the top of the list, or stop."""
    return backends.chat.pin(lead_id, thread_id, body.pinned)


@router.post("/chat/{lead_id}/{thread_id}/archive")
def chat_archive(lead_id: str, thread_id: str, backends: BackendsDep) -> ChatThread:
    """Hide a chat from the list until it is put back."""
    return backends.chat.archive(lead_id, thread_id)


@router.post("/chat/{lead_id}/{thread_id}/put-back")
def chat_put_back(lead_id: str, thread_id: str, backends: BackendsDep) -> ChatThread:
    """Return an archived or deleted chat to the list."""
    return backends.chat.put_back(lead_id, thread_id)


@router.post("/chat/{lead_id}/{thread_id}/delete")
def chat_delete(lead_id: str, thread_id: str, backends: BackendsDep) -> ChatThread:
    """Delete a chat; it can be put back for 30 days."""
    return backends.chat.delete(lead_id, thread_id)


@router.post("/chat/{lead_id}/{thread_id}/purge")
def chat_purge(lead_id: str, thread_id: str, backends: BackendsDep) -> ChatThread:
    """Delete an already deleted chat for good."""
    return backends.chat.purge(lead_id, thread_id)


@router.post("/chat/{lead_id}/{thread_id}/stop")
async def chat_stop(lead_id: str, thread_id: str, backends: BackendsDep) -> ChatThread:
    """Stop the reply being written (spec 15.9.8)."""
    return backends.chat.stop(lead_id, thread_id)


@router.post("/chat/{lead_id}/{thread_id}/messages/{message_id}/edit")
async def chat_edit(
    lead_id: str, thread_id: str, message_id: str, body: ChatEdit, backends: BackendsDep
) -> ChatThread:
    """Re-run the turn from an edited message, as a new branch."""
    return backends.chat.edit(lead_id, thread_id, message_id, body.text)


@router.post("/chat/{lead_id}/{thread_id}/messages/{message_id}/regenerate")
async def chat_regenerate(
    lead_id: str, thread_id: str, message_id: str, backends: BackendsDep
) -> ChatThread:
    """Write a reply again, as a new branch."""
    return backends.chat.regenerate(lead_id, thread_id, message_id)


@router.post("/chat/{lead_id}/{thread_id}/messages/{message_id}/switch")
def chat_switch(lead_id: str, thread_id: str, message_id: str, backends: BackendsDep) -> ChatThread:
    """Show the branch that runs through a message."""
    return backends.chat.switch(lead_id, thread_id, message_id)


@router.post("/chat/{lead_id}/{thread_id}/messages/{message_id}/remember")
def chat_remember(
    lead_id: str, thread_id: str, message_id: str, backends: BackendsDep
) -> ChatThread:
    """Save one of the Owner's messages to memory (spec 15.9.3)."""
    return backends.chat.remember(lead_id, thread_id, message_id)


@router.post("/chat/{lead_id}/{thread_id}/messages/{message_id}/later")
async def chat_save_for_after(
    lead_id: str, thread_id: str, message_id: str, backends: BackendsDep
) -> ChatThread:
    """Hold the message being answered until the lead has finished the one before (270)."""
    return backends.chat.save_for_after(lead_id, thread_id, message_id)


@router.post("/chat/{lead_id}/{thread_id}/later/{later_id}/send")
async def chat_send_later(
    lead_id: str, thread_id: str, later_id: str, backends: BackendsDep
) -> ChatThread:
    """Send a message that was saved for after now."""
    return backends.chat.send_later(lead_id, thread_id, later_id)


@router.post("/chat/{lead_id}/{thread_id}/later/{later_id}/remove")
def chat_drop_later(
    lead_id: str, thread_id: str, later_id: str, backends: BackendsDep
) -> ChatThread:
    """Remove a message that was saved for after, unsent."""
    return backends.chat.drop_later(lead_id, thread_id, later_id)


@router.post("/chat/{lead_id}/{thread_id}/messages/{message_id}/branch")
def chat_branch(lead_id: str, thread_id: str, message_id: str, backends: BackendsDep) -> ChatThread:
    """Start a new conversation thread from the branch on show, up to a message."""
    return backends.chat.branch(lead_id, thread_id, message_id)
