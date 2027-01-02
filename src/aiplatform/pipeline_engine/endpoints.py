"""The engine's chat endpoints: how web chat and the Discord adapter reach the leads (spec 6.2).

Requests are JSON objects, one per line on the engine's Unix socket (``aiplatform.ipc``), and the
caller is known by the user ID the kernel reports. Brain's user may call the ``chat.*``
operations, after Brain has checked the Owner's session; the Assistant bot adapter's user may
call ``discord.turn`` and ``work.threads``. Anyone else is refused, so there is no way to reach a
lead without an Owner session or the adapter (25.1, Control Center suite). Brain in its stand-in
mode calls ``handle`` in-process with its own user ID, through the same checks.
"""

import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from aiplatform.audit_logger.client import AuditSink
from aiplatform.pipeline_engine.chat_shelf import KEEP_DAYS, ChatShelf
from aiplatform.pipeline_engine.detail import thread_label
from aiplatform.pipeline_engine.front_door import DiscordMessage, FrontDoor
from aiplatform.pipeline_engine.later import GONE, LaterError
from aiplatform.pipeline_engine.lead_loop import LeadLoop, TurnRequest
from aiplatform.pipeline_engine.steps import step_view
from aiplatform.pipeline_engine.store import Turn, WorkStore
from aiplatform.pipeline_engine.tools import BRANCH_MARK, LEADS

type Json = dict[str, Any]

STATE_ORDER = (
    "blocked",
    "needs_owner",
    "paused",
    "working",
    "review_ready",
    "waiting",
    "idle",
    "resolved",
)
"""Thread states in the order boards and ``/threads`` list them (15.8.3)."""

TITLE_WORDS = 6
CARRIED_TURNS = 2
"""Turns a branched thread starts with, after the source's summary (15.8.7, 15.9.8)."""


class EndpointError(ValueError):
    """A request the engine refuses; the message is safe to show the Owner."""


@dataclass(frozen=True)
class Callers:
    """The user IDs allowed to call: Brain's for chat, the adapter's for Discord."""

    brain: frozenset[int]
    adapter: frozenset[int]


def title_from(text: str) -> str:
    """A new conversation's title: its first words, with an ellipsis when cut."""
    words = text.split()
    title = " ".join(words[:TITLE_WORDS])
    return f"{title}…" if len(words) > TITLE_WORDS else title


class ChatEndpoints:
    """Dispatches requests to the lead loop and the store."""

    def __init__(self, loop: LeadLoop, callers: Callers, audit: AuditSink,
                 front_door: FrontDoor | None = None) -> None:  # fmt: skip
        """Serve ``loop``; ``front_door`` is None until Discord is set up (decision 214).

        More of Brain's operations are added with ``serve`` (memory and search, decision 233).
        """
        self.loop = loop
        self.store: WorkStore = loop.store
        self.callers = callers
        self.audit = audit
        self.front_door = front_door
        self.shelf: ChatShelf | None = None  # Where chats stand (decision 272)
        # set where the engine is put together.
        self._ops: dict[str, tuple[str, Callable[[Json], Json]]] = {
            "chat.threads": ("brain", self._threads),
            "chat.thread": ("brain", self._thread),
            "chat.send": ("brain", self._send),
            "chat.edit": ("brain", self._edit),
            "chat.regenerate": ("brain", self._regenerate),
            "chat.switch": ("brain", self._switch),
            "chat.branch": ("brain", self._branch),
            "chat.stop": ("brain", self._stop),
            "chat.later": ("brain", self._later),
            "chat.later_send": ("brain", self._later_send),
            "chat.later_remove": ("brain", self._later_remove),
            "chat.set": ("brain", self._set),
            "discord.turn": ("adapter", self._discord),
            "work.threads": ("adapter", self._threads_command),
            "work.board": ("brain", self._board),
            "work.resolve": ("brain", self._resolve),
            "work.reopen": ("brain", self._reopen),
            "work.move": ("brain", self._move),
        }

    def serve(self, ops: dict[str, Callable[[Json], Json]]) -> None:
        """Add ``ops`` as operations only Brain's user may call; existing names are refused.

        Args:
            ops: Operation name to handler.

        Raises:
            ValueError: An op of that name is already served.
        """
        taken = set(ops) & set(self._ops)
        if taken:
            raise ValueError(f"already served: {sorted(taken)}")
        self._ops.update({name: ("brain", op) for name, op in ops.items()})

    def handle(self, uid: int, request: Json) -> Json:
        """Answer one request from the caller with user ID ``uid``."""
        entry = self._ops.get(str(request.get("op", "")))
        if entry is None:
            return {"ok": False, "error": "unknown_op"}
        who, op = entry
        allowed = self.callers.brain if who == "brain" else self.callers.adapter
        if uid not in allowed:
            self.audit.emit({"event": "engine.refused", "op": request.get("op"), "uid": uid})
            return {"ok": False, "error": "forbidden"}
        try:
            return {"ok": True} | op(request)
        except (EndpointError, KeyError, LaterError) as exc:
            return {"ok": False, "error": "refused", "reason": str(exc).strip("'")}

    # Views

    def _deleted(self, thread_id: str) -> bool:
        """Whether the Owner deleted this chat; no lead and no page can open it then."""
        if self.shelf is None:
            return False
        return self.shelf.state(thread_id).deleted_at is not None

    def _lead_thread(self, request: Json) -> dict[str, Any]:
        lead = str(request.get("lead", ""))
        if lead not in LEADS:
            raise EndpointError("Brain can chat only with the five leads.")
        thread = self.store.thread(str(request.get("thread", "")))
        if thread is None or thread["lead"] != lead:
            raise EndpointError(f"{LEADS[lead].name} has no such thread.")
        if self._deleted(thread["id"]):
            raise EndpointError(f"{LEADS[lead].name} has no such thread.")
        return thread

    def thread_view(self, thread: dict[str, Any]) -> Json:
        """A thread as Brain lists it, with its lead sessions' states."""
        sessions = [s for s in self.store.sessions(thread["id"]) if s["state"] != "ended"]
        return {
            "id": thread["id"],
            "title": thread["title"] or thread["id"],
            "lead": thread["lead"],
            "kind": thread["kind"],
            "state": thread["state"],
            "data_class": thread["data_class"],
            "temporary": bool(thread["temporary"]),
            "learn": bool(thread["learn"]),
            "parent_thread": thread["parent_thread"],
            "created": thread["created"],
            "last_activity": thread["last_activity"],
            "outcome": thread["outcome"],
            "resolved_at": thread["resolved_at"],
            "archived_at": thread["archived_at"],
            "blocked_code": thread["blocked_code"],
            "waiting_on": thread["waiting_on"],
            "pinned": self.shelf.state(thread["id"]).pinned if self.shelf is not None else False,
            "sessions": [
                {"id": s["id"], "state": s["state"], "detail_level": s["detail_level"]}
                for s in sessions
            ],
        }

    def turn_view(self, turn: Turn, siblings: list[str]) -> Json:
        """A turn as Brain shows it; ``siblings`` are the branches at its point, oldest first."""
        return {
            "id": turn.id,
            "parent_id": turn.parent_id,
            "author": turn.author,
            "text": turn.text,
            "time": turn.time,
            "front_end": turn.front_end,
            "streaming": turn.state == "streaming",
            "stopped": turn.state == "stopped",
            "siblings": siblings if len(siblings) > 1 else [],
            "branch": siblings.index(turn.id) + 1 if turn.id in siblings else 1,
            "steps": [step_view(t) for t in self.store.steps(turn.id)]
            if turn.author == "lead"
            else [],
        }

    def _branch_on_show(self, thread: dict[str, Any]) -> list[Json]:
        turns = self.store.turns(thread["id"])
        out = []
        for turn in self.store.path(thread["id"], thread["head_turn"]):
            if turn.author == "tool":
                continue
            siblings = [
                t.id
                for t in turns
                if t.parent_id == turn.parent_id
                and t.author == turn.author
                and (
                    t.id == turn.id
                    or not (t.author == "lead" and t.state == "stopped" and t.text == "")
                )
            ]
            out.append(self.turn_view(turn, siblings))
        return out

    def _threads(self, request: Json) -> Json:
        lead = str(request.get("lead", ""))
        if lead not in LEADS:
            raise EndpointError("Brain can chat only with the five leads.")
        if self.shelf is None:
            return {"threads": [self.thread_view(t) for t in self.store.threads(lead)]}
        away = self.shelf.away()
        archived: list[dict[str, Any]] = []
        deleted: list[dict[str, Any]] = []
        threads: list[dict[str, Any]] = []
        for t in self.store.threads(lead):
            if self.shelf.due(t):
                continue
            if self._shelf_state(away, t, archived, deleted, threads):
                threads.append(self.thread_view(t))
        archived.reverse()
        deleted.reverse()
        threads.reverse()
        return {
            "threads": threads,
            "put_away": {
                "archived": archived,
                "deleted": deleted,
                "keep_days": KEEP_DAYS,
            },
        }

    def _shelf_state(
        self,
        away: dict[str, Any],
        t: dict[str, Any],
        archived: list[dict[str, Any]],
        deleted: list[dict[str, Any]],
        threads: list[dict[str, Any]],
    ) -> bool:
        """Classify a thread into archived or deleted lists.

        Returns:
            True when the thread is not shelf-managed (belongs in threads).

        Args:
            away: The shelf's away map.
            t: The thread row.
            archived: The archived list to append to.
            deleted: The deleted list to append to.
            threads: The threads list to append to.
        """
        assert self.shelf is not None
        state = away.get(t["id"])
        if state is None:
            return True
        if state.deleted_at is not None:
            gone = self.shelf.gone_at(t)
            if gone is not None:
                deleted.append({**self.thread_view(t), "gone_at": gone.isoformat()})
            else:
                archived.append(self.thread_view(t))
        elif state.archived_at is not None:
            archived.append(self.thread_view(t))
        return False

    def _board(self, _request: Json) -> Json:
        """Every thread of every lead for Work's Threads view, temporary chats left out (15.8.9)."""
        threads = [t for t in self.store.threads() if t["lead"] in LEADS and not t["temporary"]]
        if self.shelf is not None:
            away = self.shelf.away()
            threads = [t for t in threads if away.get(t["id"]) is None]
        return {"threads": [self.thread_view(t) for t in threads]}

    # Owner commands on threads (15.8.7, 15.8.10): one tap each, with Undo in Brain

    def _owned_thread(self, request: Json) -> dict[str, Any]:
        thread = self.store.thread(str(request.get("thread", "")))
        if thread is None or thread["lead"] not in LEADS:
            raise EndpointError("That thread isn't there.")
        if self._deleted(thread["id"]):
            raise EndpointError("That thread isn't there.")
        return thread

    def _command(self, thread: dict[str, Any], command: str, **facts: Any) -> Json:
        self.audit.emit(
            {"event": "owner_command", "command": command, "thread": thread["id"]} | facts
        )
        return {"thread": self.thread_view(self.store.thread(thread["id"]) or thread)}

    def _resolve(self, request: Json) -> Json:
        """Resolve a thread; never while its lead is writing a reply (15.8.7)."""
        thread = self._owned_thread(request)
        if thread["resolved_at"]:
            raise EndpointError("That thread is already resolved.")
        if self.loop.busy(thread["id"]):
            raise EndpointError("A reply is being written. Stop it first, then resolve.")
        self.store.resolve(thread["id"], "Resolved by you", actor="owner")
        return self._command(thread, "resolve")

    def _reopen(self, request: Json) -> Json:
        """Reopen a resolved or archived thread."""
        thread = self._owned_thread(request)
        if not thread["resolved_at"]:
            raise EndpointError("That thread is still open.")
        self.store.reopen(thread["id"], actor="owner")
        return self._command(thread, "reopen")

    def _move(self, request: Json) -> Json:
        """Give an open thread to another lead (a misrouted message, 15.8.5)."""
        thread = self._owned_thread(request)
        lead = str(request.get("lead", ""))
        if lead not in LEADS:
            raise EndpointError("A thread can go only to one of the five leads.")
        if lead == thread["lead"]:
            raise EndpointError(f"{LEADS[lead].name} already has that thread.")
        if thread["resolved_at"]:
            raise EndpointError("Reopen the thread before moving it.")
        if self.loop.busy(thread["id"]):
            raise EndpointError("A reply is being written. Stop it first, then move the thread.")
        self.store.move(thread["id"], lead, actor="owner")
        return self._command(thread, "move", to=lead, **{"from": thread["lead"]})

    def _thread(self, request: Json) -> Json:
        thread = self._lead_thread(request)
        return {
            "thread": self.thread_view(thread),
            "turns": self._branch_on_show(thread),
            "busy": self.loop.busy(thread["id"]),
            "later": [{"id": m.id, "text": m.text} for m in self.loop.later.waiting(thread["id"])],
        }

    # Changes

    def _send(self, request: Json) -> Json:
        text = str(request.get("text", "")).strip()
        if not text:
            raise EndpointError("Write a message first.")
        if request.get("thread"):
            thread_id = self._lead_thread(request)["id"]
            if self.shelf is not None and self.shelf.state(thread_id).archived_at is not None:
                self.shelf.put_back(thread_id)
        else:
            lead = str(request.get("lead", ""))
            if lead not in LEADS:
                raise EndpointError("Brain can chat only with the five leads.")
            temporary = bool(request.get("temporary", False))
            thread_id = self.store.open_thread(lead, title_from(text), temporary=temporary)
        self.loop.submit(TurnRequest(thread_id, text))
        return {"thread_id": thread_id}

    def _edit(self, request: Json) -> Json:
        thread = self._lead_thread(request)
        original = self.store.turn(str(request.get("turn", "")))
        if original is None or original.thread_id != thread["id"]:
            raise EndpointError("That message isn't in this conversation.")
        if original.author != "owner":
            raise EndpointError("Only your own messages can be edited. Regenerate a reply instead.")
        text = str(request.get("text", "")).strip()
        if not text:
            raise EndpointError("Write the new message first.")
        at_root = original.parent_id is None
        self.loop.submit(TurnRequest(thread["id"], text, "web", original.parent_id, at_root))
        return {"thread_id": thread["id"]}

    def _regenerate(self, request: Json) -> Json:
        thread = self._lead_thread(request)
        reply = self.store.turn(str(request.get("turn", "")))
        if reply is None or reply.thread_id != thread["id"] or reply.author != "lead":
            raise EndpointError(
                "Only a lead's reply can be regenerated. Edit your message instead."
            )
        request_ = TurnRequest(thread["id"], "", parent_id=reply.parent_id, regenerate=True)
        self.loop.submit(request_)
        return {"thread_id": thread["id"]}

    def _switch(self, request: Json) -> Json:
        thread = self._lead_thread(request)
        turn = self.store.turn(str(request.get("turn", "")))
        if turn is None or turn.thread_id != thread["id"]:
            raise EndpointError("That message isn't in this conversation.")
        self.store.set_thread(thread["id"], head_turn=self.store.leaf(thread["id"], turn.id))
        return {"thread_id": thread["id"]}

    def _branch(self, request: Json) -> Json:
        """A new thread from the branch on show: the source's summary plus its last turns."""
        source = self._lead_thread(request)
        upto = str(request.get("turn", ""))
        path = [t for t in self.store.path(source["id"], upto) if t.author != "tool"]
        if not path:
            raise EndpointError("That message isn't in this conversation.")
        new_id = self.store.open_thread(
            source["lead"],
            f"{source['title']} (branch)",
            parent_thread=source["id"],
            data_class=source["data_class"],
        )
        session = self.store.lead_session(new_id, "full", "web")
        if self.loop.read_outside(source):
            self.store.add_turn(session, None, "tool", "", tool=BRANCH_MARK)
        parent = None
        for turn in path[-CARRIED_TURNS:]:
            parent = self.store.add_turn(session, parent, turn.author, turn.text).id
        self.store.set_thread(new_id, head_turn=parent)
        label = thread_label(source, "full")
        self.store.save_summary(new_id, "full", f"Branched from {label}.", parent)
        self.store.rederive(new_id, session["id"], "branched", "owner")
        return {"thread_id": new_id}

    def _stop(self, request: Json) -> Json:
        thread = self._lead_thread(request)
        if not self.loop.halt(thread["id"]):
            raise EndpointError("Nothing is being written right now.")
        return {"thread_id": thread["id"]}

    def _later(self, request: Json) -> Json:
        """Save a turn for after the current streaming lead reply finishes."""
        thread = self._lead_thread(request)
        turn_id = str(request.get("turn", ""))
        with self.store.lock:
            held = self.store.turn(turn_id)
            if held is None or held.thread_id != thread["id"] or held.author != "owner":
                raise EndpointError("That message isn't in this conversation.")
            current_id = self.loop.answering(thread["id"])
            current = self.store.turn(current_id) if current_id else None
            if current is None or current.thread_id != thread["id"] or current.author != "lead":
                raise EndpointError("That message is no longer being answered.")
            if current.parent_id != held.id:
                raise EndpointError("That message is no longer being answered.")
            parent_id = held.parent_id
            if parent_id is None:
                raise EndpointError("There was nothing to finish before that message.")
            parent = self.store.turn(parent_id)
            if parent is None or parent.thread_id != thread["id"]:
                raise EndpointError("There was nothing to finish before that message.")
            if parent.author != "lead" or parent.state != "stopped":
                raise EndpointError("There was nothing to finish before that message.")
            grandparent_id = parent.parent_id
            if grandparent_id is None:
                raise EndpointError("There was nothing to finish before that message.")
            grandparent = self.store.turn(grandparent_id)
            if (
                grandparent is None
                or grandparent.thread_id != thread["id"]
                or grandparent.author != "owner"
            ):
                raise EndpointError("There was nothing to finish before that message.")
            saved = self.loop.later.add(thread["id"], held.text)
            if not self.loop.halt(thread["id"]):
                self.loop.later.take(thread["id"], saved.id)
                raise EndpointError("That message is no longer being answered.")
            self.loop.submit(
                TurnRequest(thread["id"], "", parent_id=current.parent_id, regenerate=True)
            )
        return {"thread_id": thread["id"]}

    def _later_send(self, request: Json) -> Json:
        """Send a waiting message to the thread."""
        thread = self._lead_thread(request)
        later_id = request.get("later")
        if not isinstance(later_id, str) or not later_id:
            raise LaterError(GONE)
        with self.store.lock:
            message = self.loop.later.take(thread["id"], later_id)
            if message is None:
                raise LaterError(GONE)
            self.loop.submit(TurnRequest(thread["id"], message.text))
        return {"thread_id": thread["id"]}

    def _later_remove(self, request: Json) -> Json:
        """Remove a waiting message from the thread."""
        thread = self._lead_thread(request)
        later_id = request.get("later")
        if not isinstance(later_id, str) or not later_id:
            raise LaterError(GONE)
        with self.store.lock:
            message = self.loop.later.take(thread["id"], later_id)
            if message is None:
                raise LaterError(GONE)
        return {"thread_id": thread["id"]}

    def _set(self, request: Json) -> Json:
        """Keep a temporary chat, or turn learning off or on (15.9.6)."""
        thread = self._lead_thread(request)
        if request.get("keep"):
            if not thread["temporary"]:
                raise EndpointError("This chat is already kept.")
            self.store.set_thread(thread["id"], temporary=0)
        if "learn" in request:
            if thread["temporary"] and not request.get("keep"):
                raise EndpointError("A temporary chat never learns. Keep it first.")
            self.store.set_thread(thread["id"], learn=int(bool(request["learn"])))
        return {"thread_id": thread["id"]}

    # Discord

    def _discord(self, request: Json) -> Json:
        """A message the adapter received, admitted again here before any lead sees it."""
        if self.front_door is None:
            raise EndpointError("Discord is not set up yet.")
        message = DiscordMessage(**request["message"])
        lead, reason = self.front_door.admit(message)
        digest = hashlib.sha256(message.text.encode()).hexdigest()
        self.audit.emit({"event": "front_door.message", "result": reason, "message_sha256": digest})
        if lead is None:
            return {"ignored": True, "reason": reason}
        thread = self._discord_thread(lead, message)
        reply = self.loop.run(TurnRequest(thread["id"], message.text, front_end="discord"))
        return {"thread_id": thread["id"], "reply": reply.text}

    def _discord_thread(self, lead: str, message: DiscordMessage) -> dict[str, Any]:
        if message.discord_thread_id is not None:
            found = [
                t
                for t in self.store.threads(lead)
                if t["discord_thread_id"] == message.discord_thread_id
            ]
            if found:
                return found[0]
        thread_id = self.store.open_thread(lead, title_from(message.text), opened_via="discord")
        if message.discord_thread_id is not None:
            self.store.set_thread(thread_id, discord_thread_id=message.discord_thread_id)
        thread = self.store.thread(thread_id)
        if thread is None:
            raise KeyError(thread_id)
        return thread

    def _threads_command(self, request: Json) -> Json:
        """``/threads [state or lead]``: open threads by state, with lead sessions' states."""
        wanted = str(request.get("filter", "")).lower()
        lines = []
        for state in STATE_ORDER[:-1]:
            for thread in self.store.threads():
                lead = LEADS[thread["lead"]]
                if thread["state"] != state or wanted not in ("", state, lead.id):
                    continue
                level = self.loop.level_for(thread, "discord")
                sessions = [s for s in self.store.sessions(thread["id"]) if s["state"] != "ended"]
                states = ", ".join(s["state"] for s in sessions) or "no session"
                label = thread_label(thread, level)
                lines.append(f"{state} · {lead.name} · {label} · lead session {states}")
        return {"lines": lines or ["No open threads."]}
