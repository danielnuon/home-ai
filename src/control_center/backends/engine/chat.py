"""Web chat through the engine's chat endpoints (spec 6.2, 15.8.8). Implements `LeadChat`.

Each call is one request to `ChatEndpoints.handle`, which checks that Brain's user may call it.
The engine owns the threads, sessions and the message tree; this module turns its answers into
Brain's contract and relays the reply as it streams, from the lead loop's threads onto the event
bus on the server's event loop.
"""

import asyncio
import os
from datetime import datetime, timedelta
from typing import Any

from aiplatform.pipeline_engine.endpoints import ChatEndpoints
from aiplatform.pipeline_engine.store import Turn
from control_center.backends.errors import ConflictError, NotFoundError
from control_center.backends.mock.fixtures import chat as chat_fixtures
from control_center.backends.mock.fixtures import threads as thread_fixtures
from control_center.contract.today import (
    ChatLater,
    ChatLead,
    ChatMessage,
    ChatPutAway,
    ChatStep,
    ChatThread,
    DeletedChat,
)
from control_center.contract.work import Thread
from control_center.events import EventBus

TEMPORARY_RETAIN_HOURS = 24
REPLY_NOTE = "Stand-in model · local · nothing sent anywhere"
"""The note under a reply on the stand-in; the real engine names its model instead."""
SESSION_WORDS = {
    "hibernated": "asleep; wakes with its summary",
    "idle": "idle",
    "running": "writing",
    "queued": "queued for the model",
    "waiting": "waiting",
}


def thread_contract(view: dict[str, Any]) -> Thread:
    """A thread as the engine's ``thread_view`` gives it, in Brain's contract."""
    name, department, pipeline = thread_fixtures.LEADS[view["lead"]]
    sessions = view["sessions"]
    detail = (
        f"{name}'s session "
        + ", ".join(SESSION_WORDS.get(s["state"], s["state"]) for s in sessions)
        if sessions
        else f"{name} has no session open"
    )
    created = datetime.fromisoformat(view["created"])
    until = created + timedelta(hours=TEMPORARY_RETAIN_HOURS) if view["temporary"] else None
    return Thread(
        id=view["id"],
        title=view["title"],
        kind=view["kind"],
        unit_id=None,
        lead_id=view["lead"],
        lead_name=name,
        lead_department=department,
        pipeline=pipeline,
        principal="owner",
        state=view["state"],
        detail=detail,
        since=created.strftime("%H:%M"),
        closing_summary=f"Resolved: {view['outcome']}" if view["outcome"] else None,
        branched_from=view["parent_thread"],
        temporary_until=until,
        learning=view["learn"],
        pinned=bool(view.get("pinned", False)),
        last_activity=datetime.fromisoformat(view["last_activity"]),
    )


class EngineLeadChat:
    """Brain's web chat on the engine."""

    def __init__(self, endpoints: ChatEndpoints, bus: EventBus, note: str = REPLY_NOTE) -> None:
        """Call `endpoints` as this process's user, and publish streamed words on `bus`."""
        self._note = note
        self._endpoints = endpoints
        self._bus = bus
        self._uid = os.getuid()
        self._loop: asyncio.AbstractEventLoop | None = None
        endpoints.loop.listeners.append(self._on_turn)

    def _call(self, op: str, **fields: Any) -> dict[str, Any]:
        answer = self._endpoints.handle(self._uid, {"op": op} | fields)
        if answer.get("ok"):
            return answer
        reason = str(answer.get("reason") or answer.get("error"))
        if "no such thread" in reason or "five leads" in reason or "isn't in" in reason:
            raise NotFoundError(reason)
        raise ConflictError(reason)

    def _remember_loop(self) -> None:
        try:
            self._loop = asyncio.get_running_loop()
        except RuntimeError:
            return

    # Contract

    def _lead(self, lead_id: str) -> ChatLead:
        lead = next((lead for lead in chat_fixtures.LEADS if lead.id == lead_id), None)
        if lead is None:
            raise NotFoundError("Brain can chat only with the five leads.")
        return lead

    def _thread_contract(self, view: dict[str, Any]) -> Thread:
        return thread_contract(view)

    def _put_away(self, listed: dict[str, Any]) -> ChatPutAway | None:
        """The archived and deleted chats; None until the engine has them (specs cl1 to cl7)."""
        if "put_away" not in listed:
            return None
        away = listed["put_away"]
        return ChatPutAway(
            archived=[self._thread_contract(view) for view in away["archived"]],
            deleted=[
                DeletedChat(
                    thread=self._thread_contract(view),
                    gone_at=datetime.fromisoformat(view["gone_at"]),
                )
                for view in away["deleted"]
            ],
            keep_days=away["keep_days"],
        )

    def _message(self, lead_id: str, thread_id: str, turn: dict[str, Any]) -> ChatMessage:
        return ChatMessage(
            id=turn["id"],
            lead_id=lead_id,
            thread_id=thread_id,
            parent_id=turn["parent_id"],
            author="owner" if turn["author"] == "owner" else "lead",
            text=turn["text"],
            at=datetime.fromisoformat(turn["time"]),
            note=self._note if turn["author"] == "lead" else None,
            streaming=turn["streaming"],
            stopped=turn["stopped"],
            branch=turn["branch"],
            sibling_ids=turn["siblings"],
            steps=[ChatStep(**step) for step in turn["steps"]],
        )

    # LeadChat

    def thread(self, lead_id: str, thread_id: str | None = None) -> ChatThread:
        """The lead, its threads from the engine, and the branch on show of the one picked."""
        lead = self._lead(lead_id)
        listed = self._call("chat.threads", lead=lead_id)
        threads = [self._thread_contract(v) for v in listed["threads"]]
        picked, messages, later = None, [], None
        if thread_id is not None:
            answer = self._call("chat.thread", lead=lead_id, thread=thread_id)
            picked = self._thread_contract(answer["thread"])
            messages = [self._message(lead_id, thread_id, t) for t in answer["turns"]]
            # Absent until the engine can save messages for after (specs sa1 to sa3).
            if "later" in answer:
                later = [ChatLater(id=item["id"], text=item["text"]) for item in answer["later"]]
        return ChatThread(
            lead=lead,
            leads=list(chat_fixtures.LEADS),
            threads=threads,
            thread=picked,
            messages=messages,
            later=later,
            put_away=self._put_away(listed),
        )

    def send(
        self, lead_id: str, text: str, thread_id: str | None = None, temporary: bool = False
    ) -> ChatThread:
        """Send the Owner's message; the engine starts a thread if none is given."""
        self._remember_loop()
        fields: dict[str, Any] = {"lead": lead_id, "text": text, "temporary": temporary}
        if thread_id is not None:
            fields["thread"] = thread_id
        answer = self._call("chat.send", **fields)
        self._bus.changed("chat")
        return self.thread(lead_id, answer["thread_id"])

    def keep(self, lead_id: str, thread_id: str) -> ChatThread:
        """Keep a temporary chat."""
        self._call("chat.set", lead=lead_id, thread=thread_id, keep=True)
        return self.thread(lead_id, thread_id)

    def set_learning(self, lead_id: str, thread_id: str, learning: bool) -> ChatThread:
        """Turn "Don't learn from this chat" off or on."""
        self._call("chat.set", lead=lead_id, thread=thread_id, learn=learning)
        return self.thread(lead_id, thread_id)

    def edit(self, lead_id: str, thread_id: str, message_id: str, text: str) -> ChatThread:
        """Re-run the turn from an edited message, as a new branch."""
        self._remember_loop()
        self._call("chat.edit", lead=lead_id, thread=thread_id, turn=message_id, text=text)
        return self.thread(lead_id, thread_id)

    def regenerate(self, lead_id: str, thread_id: str, message_id: str) -> ChatThread:
        """Write the reply again, as a new branch."""
        self._remember_loop()
        self._call("chat.regenerate", lead=lead_id, thread=thread_id, turn=message_id)
        return self.thread(lead_id, thread_id)

    def switch(self, lead_id: str, thread_id: str, message_id: str) -> ChatThread:
        """Show the branch through a message."""
        self._call("chat.switch", lead=lead_id, thread=thread_id, turn=message_id)
        return self.thread(lead_id, thread_id)

    def branch(self, lead_id: str, thread_id: str, message_id: str) -> ChatThread:
        """Start a new thread from the source's summary and its last turns."""
        answer = self._call("chat.branch", lead=lead_id, thread=thread_id, turn=message_id)
        self._bus.changed("chat")
        return self.thread(lead_id, answer["thread_id"])

    def stop(self, lead_id: str, thread_id: str) -> ChatThread:
        """Stop the reply being written."""
        self._call("chat.stop", lead=lead_id, thread=thread_id)
        return self.thread(lead_id, thread_id)

    def remember(self, lead_id: str, thread_id: str, message_id: str) -> ChatThread:
        """Save one of the Owner's messages to memory: the engine checks it is theirs (15.9.3)."""
        self._call("memory.save", lead=lead_id, thread=thread_id, message=message_id)
        self._bus.changed("memory")
        return self.thread(lead_id, thread_id)

    def save_for_after(self, lead_id: str, thread_id: str, message_id: str) -> ChatThread:
        """Hold the message being answered; the lead goes back to the one before it."""
        self._remember_loop()
        self._call("chat.later", lead=lead_id, thread=thread_id, turn=message_id)
        return self.thread(lead_id, thread_id)

    def send_later(self, lead_id: str, thread_id: str, later_id: str) -> ChatThread:
        """Send a message that was saved for after now."""
        self._remember_loop()
        self._call("chat.later_send", lead=lead_id, thread=thread_id, later=later_id)
        return self.thread(lead_id, thread_id)

    def drop_later(self, lead_id: str, thread_id: str, later_id: str) -> ChatThread:
        """Remove a message that was saved for after, unsent."""
        self._call("chat.later_remove", lead=lead_id, thread=thread_id, later=later_id)
        return self.thread(lead_id, thread_id)

    # The chat list (decision 272). Each answers with the list, as no chat may be left open.

    def _listed(self, op: str, lead_id: str, thread_id: str, **fields: Any) -> ChatThread:
        self._call(op, lead=lead_id, thread=thread_id, **fields)
        self._bus.changed("chat")
        return self.thread(lead_id)

    def rename(self, lead_id: str, thread_id: str, title: str) -> ChatThread:
        """Give a chat another name."""
        return self._listed("chat.rename", lead_id, thread_id, title=title)

    def pin(self, lead_id: str, thread_id: str, pinned: bool) -> ChatThread:
        """Keep a chat at the top of the list, or stop."""
        return self._listed("chat.pin", lead_id, thread_id, pinned=pinned)

    def archive(self, lead_id: str, thread_id: str) -> ChatThread:
        """Hide a chat from the list until it is put back."""
        return self._listed("chat.archive", lead_id, thread_id)

    def put_back(self, lead_id: str, thread_id: str) -> ChatThread:
        """Return an archived or deleted chat to the list."""
        return self._listed("chat.put_back", lead_id, thread_id)

    def delete(self, lead_id: str, thread_id: str) -> ChatThread:
        """Delete a chat; it can be put back for 30 days."""
        return self._listed("chat.delete", lead_id, thread_id)

    def purge(self, lead_id: str, thread_id: str) -> ChatThread:
        """Delete an already deleted chat for good."""
        return self._listed("chat.purge", lead_id, thread_id)

    def sweep(self) -> bool:
        """Delete for good the chats whose time is up; queue task cl7 calls this on a timer."""
        return bool(self._call("chat.sweep")["gone"])

    # Streaming

    def _on_turn(self, turn: Turn) -> None:
        """A turn changed on a lead-loop thread: publish it on the server's event loop."""
        loop = self._loop
        if loop is None or loop.is_closed() or turn.author == "tool":
            return
        thread = self._endpoints.store.thread(turn.thread_id)
        if thread is None:
            return
        view = self._endpoints.turn_view(turn, [])
        message = self._message(thread["lead"], turn.thread_id, view)
        done = turn.state != "streaming"
        loop.call_soon_threadsafe(self._publish, message, done)

    def _publish(self, message: ChatMessage, done: bool) -> None:
        self._bus.publish("chat.message", message.model_dump(mode="json"))
        if done:
            self._bus.changed("chat")
