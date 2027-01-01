"""The lead loop: one turn of one thread, in the engine's own agent loop (spec C1, 10.3, 15.8).

A turn adds the Owner's message to the thread, picks the thread's lead session for the front end's
detail level (15.8.8), builds the prompt from that thread's own branch and nothing else, and asks
the model. A tool call goes to the tool server if it is one of the lead's platform tools, and is
answered "no such tool" otherwise; the result goes back into the prompt, up to
``max_tool_steps`` times. The reply streams into the transcript as the model writes it (word by
word on the stand-in), and the Owner can stop it. Turns of one thread queue in order; turns of
different threads run side by side and never share a context. Idle sessions hibernate after
``hibernate_after_minutes`` or when the live-session cap is reached, and wake from the thread's
summary and recent turns (15.8.2).
"""

import json
import threading
import time
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from aiplatform import personas
from aiplatform.audit_logger.client import AuditSink
from aiplatform.inference.router import Deferred
from aiplatform.inference.worker import ContextTooLong, EngineFailed, EngineUnavailable
from aiplatform.pipeline_engine.detail import DISCORD_DEFAULT, thread_label, visible
from aiplatform.pipeline_engine.later import LaterBox
from aiplatform.pipeline_engine.lead_web import AFTER_LOOKUP, FOR_OWNER, TOOL, owner_stopped
from aiplatform.pipeline_engine.model import LeadModel, ModelReply, Prompt, Stream
from aiplatform.pipeline_engine.reply_links import (
    footer,
    links_in,
    without_addresses,
    without_links,
)
from aiplatform.pipeline_engine.store import Turn, WorkStore
from aiplatform.pipeline_engine.tools import LEADS, OUTSIDE_TOOLS, Lead, identity_for
from aiplatform.pipeline_engine.turn_note import chosen, turn_note
from aiplatform.tool_server.server import ToolServer

type Listener = Callable[[Turn], None]

SUMMARY_WORDS = 12
"""Words kept from each of the last owner messages in a ``full`` summary."""

NO_ANSWER = "The model finished without an answer. Try asking again, or in other words."
UNAVAILABLE = (
    "The local model isn't answering right now ({reason}). It runs in your login session on "
    "the Mac mini, so it is back once you're logged in there and it has loaded."
)
FAILED = (
    "The local model ran into an error while answering ({reason}). It is logged in the MLX "
    "worker's log on the Mac mini. Try again; if it keeps happening, the engine needs a fix."
)


def role_prompt(name: str, title: str) -> str:
    """The stable first section of every lead prompt (8.8.3), then the rules every role shares."""
    return (
        f"You are {name}, the {title} of the Owner's home AI platform. You run on a local model "
        "on the Owner's Mac mini. Answer the Owner briefly and plainly. When the answer depends on "
        "the platform's current state, call one of your tools rather than guess; never make up "
        "figures, threads or results. If none of your tools can do what is asked, say so.\n\n"
        f"{personas.QUALITY_RULES}"
    )


CHAT_RULES = (
    "You are chatting with the Owner in Brain, the platform's web app. You run on a local model on "
    "their Mac mini. The tools you are given here are all you can use right now, whatever else "
    "your role covers. Call one only when the Owner asks about something it shows; a greeting or "
    "small talk never needs one. If you have tools for the Owner's notes, look there before you "
    "answer what is due, waiting or planned, or what they wrote down. Unless a tool shows it to "
    "you, you can't see the Owner's calendar, contacts, notes, mail or files, or "
    "earlier conversations, and you can't fetch them: ask the Owner to paste what you need. "
    "Brain adds a note to the newest message with the time and what the Owner asked you to "
    "remember: use it when it matters, and don't mention the note. You "
    "can always think, plan, explain and write.\n\n"
    "Before you send a reply, check three things. If it says you checked or looked at something "
    "and no tool result here shows it, take that out. If it says you will watch, remember or flag "
    "something later, take that out too. If it ends with an offer of more help, stop one sentence "
    "earlier. Don't bring up the platform unless the Owner does."
)
"""What a persona needs to know about chat, added after its own prompt."""

FOLLOW_UP_TOOLS = frozenset({"pipeline.status"})
"""Tools whose results stay in view for the next reply, so "what went wrong with the first one?"
is answered from them and not made up. Never a tool that shows outside text, such as web pages:
that text must not reach a turn it wasn't asked for in."""
FOLLOW_UP_MINUTES = 10
"""How long such a result stays in view; the build moves on, so after that Atlas looks again."""
FOLLOW_UP_CHARS = 12_000
"""How much of them stays in view at most, about 3,000 tokens: one long list and one task."""


def _asked(result: str) -> dict[str, Any]:
    """The arguments behind a stored result: ``pipeline.status`` repeats them in its answer."""
    try:
        data = json.loads(result)
    except ValueError:
        return {}
    return {k: data[k] for k in ("view", "item") if k in data} if isinstance(data, dict) else {}


def lead_prompt(lead: Lead, folder: Path | None = None) -> str:
    """The first section of a lead's prompt: its persona and the chat rules, or the built-in one.

    Args:
        lead: The lead.
        folder: The persona folder; the installed release's (or the repo's) when None.

    Returns:
        The prompt.

    Raises:
        OSError: The persona file can't be read.
        ValueError: The loader refuses the persona file.
    """  # noqa: DOC502 raised by the loader
    if not lead.persona:
        return role_prompt(lead.name, lead.title)
    persona = personas.load((folder or personas.default_dir()) / f"{lead.persona}.md")
    return f"{persona.prompt}\n\n{CHAT_RULES}"


@dataclass(frozen=True)
class LoopSettings:
    """The ``work.*`` settings the loop reads (22.13), with their defaults."""

    hibernate_after_minutes: int = 30
    max_live_lead_sessions: int = 6
    recent_turns: int = 6
    """Turns a session keeps after its thread's summary when it wakes (15.8.2)."""
    max_tool_steps: int = 4
    word_delay_s: float = 0.0
    discord_levels: dict[str, str] = field(default_factory=lambda: dict(DISCORD_DEFAULT))
    """Discord detail level by data class; restricted defaults to ``summary`` (7.9)."""
    persona_dir: Path | None = None
    """Where the leads' persona files are; the installed release's (or the repo's) when None."""


@dataclass(frozen=True)
class TurnRequest:
    """An Owner message for a thread, as a front end hands it to the engine.

    ``parent_id`` is the turn it follows (the branch on show); None means the end of that branch.
    ``at_root`` starts a new first message (an edit of the first one). ``regenerate`` re-answers
    the existing owner turn ``parent_id`` instead of adding ``text``.
    """

    thread_id: str
    text: str
    front_end: str = "web"
    parent_id: str | None = None
    at_root: bool = False
    regenerate: bool = False


@dataclass
class _Running:
    cancel: threading.Event
    reply_id: str


def summarize(turns: list[Turn], label: str, level: str) -> str:
    """The deterministic summary a session wakes from, written at ``level`` (15.8.2, 15.8.8).

    At ``full`` it keeps the gist of the Owner's last messages; below ``full`` it keeps only the
    thread's label and how many messages there were, so nothing above the level is handed over.
    """
    said = [t for t in turns if t.author == "owner"]
    if level != "full":
        return f"{label}: {len(said)} messages so far; the details stay in Brain."
    gist = ["“" + " ".join(t.text.split()[:SUMMARY_WORDS]) + "”" for t in said[-3:]]
    return f"{label}: {len(said)} messages so far. Lately you asked " + "; ".join(gist) + "."


@dataclass
class _Web:
    """What one turn may link to, and what it looked up."""

    allowed: frozenset[str]
    found: dict[str, Any] | None = None

    def words(self, text: str) -> str:
        """The model's words, where only an allowed address can be a link."""
        return without_links(text, self.allowed)

    def keep(self, told: Any) -> Any:
        """Take the Owner's part out of a lookup's result; the model gets the rest."""
        if not isinstance(told, dict) or FOR_OWNER not in told:
            return told
        self.found = told[FOR_OWNER]
        return {key: value for key, value in told.items() if key != FOR_OWNER}

    def foot(self) -> str:
        """What was looked up and the sources, written by code; empty when nothing was sent."""
        if self.found is None or not self.found["searched"]:
            return ""
        return footer(self.found["searched"], self.found["urls"], self.found["ignored"])


@dataclass(frozen=True)
class _Ask:
    """How one turn talks: where its words go, and what it knows of the web."""

    stream: Stream
    web: _Web


class LeadLoop:
    """Runs lead turns for every thread; one instance per engine."""

    def __init__(self, store: WorkStore, tools: ToolServer, model: LeadModel,
                 audit: AuditSink, settings: LoopSettings | None = None) -> None:  # fmt: skip
        """Bind the loop to its store, the tool server, the model and the audit log."""
        self.store = store
        self.tools = tools
        self.model = model
        self.audit = audit
        self.settings = settings or LoopSettings()
        self.listeners: list[Listener] = []
        self.later = LaterBox(store.conn, store.lock, store.clock)
        self.saved_notes: Callable[[dict[str, Any]], list[dict[str, Any]]] = lambda _thread: []
        self._pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="lead")
        self._thread_locks: dict[str, threading.Lock] = {}
        self._running: dict[str, _Running] = {}
        self._guard = threading.Lock()
        self._closing = False

    # The front ends' calls

    def level_for(self, thread: dict[str, Any], front_end: str) -> str:
        """The detail level of the session a front end's turns run in."""
        if front_end == "web":
            return "full"
        return self.settings.discord_levels.get(thread["data_class"], "summary")

    def submit(self, request: TurnRequest) -> tuple[Turn, Turn, Future[None]]:
        """Store the Owner's turn and an empty reply, and start writing the reply.

        Args:
            request: The message and where it goes.

        Returns:
            The Owner's turn, the reply turn (streaming), and the future that finishes with it.

        Raises:
            KeyError: No such thread, or ``parent_id`` is not one of its turns.
        """
        thread = self.store.thread(request.thread_id)
        if thread is None:
            raise KeyError(request.thread_id)
        level = self.level_for(thread, request.front_end)
        session = self.store.lead_session(thread["id"], level, request.front_end)
        self.halt(thread["id"])
        if request.regenerate:
            owner = self.store.turn(request.parent_id or "")
            if owner is None or owner.author != "owner" or owner.thread_id != thread["id"]:
                raise KeyError(request.parent_id)
        else:
            parent = None if request.at_root else request.parent_id or thread["head_turn"]
            if parent is not None and self.store.turn(parent) is None:
                raise KeyError(parent)
            owner = self.store.add_turn(
                session, parent, "owner", request.text, front_end=request.front_end
            )
        reply = self.store.add_turn(
            session, owner.id, "lead", "", front_end=request.front_end, state="streaming"
        )
        self.store.set_thread(thread["id"], head_turn=reply.id)
        cancel = threading.Event()
        with self._guard:
            self._running[thread["id"]] = _Running(cancel, reply.id)
        self.store.set_session(session["id"], "queued", cause="owner_message", actor="owner")
        future = self._pool.submit(self._turn, session["id"], reply, cancel)
        return owner, reply, future

    def run(self, request: TurnRequest) -> Turn:
        """Run one turn to the end and return the finished reply (Discord, tests)."""
        _owner, reply, future = self.submit(request)
        future.result()
        done = self.store.turn(reply.id)
        if done is None:
            raise KeyError(reply.id)
        return done

    def halt(self, thread_id: str) -> bool:
        """Stop the reply being written in a thread, keeping its words. Whether one was."""
        with self._guard:
            running = self._running.get(thread_id)
            if running is None or running.cancel.is_set():
                return False
            running.cancel.set()
            return True

    def busy(self, thread_id: str) -> bool:
        """Whether a reply is being written in the thread."""
        with self._guard:
            return thread_id in self._running

    def answering(self, thread_id: str) -> str | None:
        """The reply being written in the thread, unless it has been stopped."""
        with self._guard:
            running = self._running.get(thread_id)
            return None if running is None or running.cancel.is_set() else running.reply_id

    def sweep(self) -> list[str]:
        """Hibernate lead sessions idle or waiting past the hibernation time (15.8.2)."""
        limit = timedelta(minutes=self.settings.hibernate_after_minutes)
        now = self.store.clock()
        out = []
        for session in self.store.live_lead_sessions():
            if session["state"] not in ("idle", "waiting"):
                continue
            if now - datetime.fromisoformat(session["last_event"]) >= limit:
                self.hibernate(session)
                out.append(session["id"])
        return out

    def hibernate(self, session: dict[str, Any]) -> None:
        """Release a session's context, writing the summary it will wake from."""
        thread = self.store.thread(session["thread_id"])
        if thread is None:
            return
        level = session["detail_level"]
        head = thread["head_turn"]
        turns = [t for t in self.store.path(thread["id"], head) if visible(t.detail_level, level)]
        label = thread_label(thread, level)
        self.store.save_summary(thread["id"], level, summarize(turns, label, level), head)
        self.store.set_session(session["id"], "hibernated", cause="hibernate")

    # The turn itself

    def _turn(self, session_id: str, reply: Turn, cancel: threading.Event) -> None:
        with self._lock(reply.thread_id):
            try:
                answered = self._answer(session_id, reply, cancel)
            finally:
                self._finished(reply)
        if answered:
            self._send_next(reply)

    def _send_next(self, reply: Turn) -> None:
        """Send the thread's oldest saved message, once a reply has ended by itself."""
        thread, ended = self.store.thread(reply.thread_id), self.store.turn(reply.id)
        if thread is None or thread["resolved_at"] or ended is None or ended.state != "done":
            return
        # A closing loop takes no more work: the message waits for the next start.
        if self._closing or self.busy(reply.thread_id):
            return
        saved = self.later.take(reply.thread_id)
        if saved is not None:
            owner, _, _ = self.submit(TurnRequest(reply.thread_id, saved.text))
            self._emit(owner.id)

    def _finished(self, reply: Turn) -> None:
        with self._guard:
            running = self._running.get(reply.thread_id)
            if running is not None and running.reply_id == reply.id:
                del self._running[reply.thread_id]

    def _lock(self, thread_id: str) -> threading.Lock:
        with self._guard:
            return self._thread_locks.setdefault(thread_id, threading.Lock())

    def _answer(self, session_id: str, reply: Turn, cancel: threading.Event) -> bool:
        """Write the reply. Whether the model answered; its faults are told in the reply."""
        session = self.store.session(session_id)
        thread = self.store.thread(reply.thread_id)
        if session is None or thread is None:
            return False
        cause = "wake" if session["state"] == "hibernated" else "turn"
        self.store.set_session(session_id, "running", cause=cause)
        self._make_room(session_id)
        prompt = self._prompt(thread, session, reply)
        web = _Web(self._typed_links(reply))
        stream = Stream(lambda text: self._partial(reply.id, web.words(text)), cancel)
        answer, proposed = self._think(thread, session, reply, prompt, _Ask(stream, web))
        answer = replace(answer, text=web.words(answer.text))
        self._stream(reply, answer, cancel, web.foot())
        self._after(thread, session, proposed)
        return not answer.failed

    def _typed_links(self, reply: Turn) -> frozenset[str]:
        """The addresses the Owner typed or an earlier reply showed on this branch.

        A tool's result doesn't count: an address in one is a stranger's.
        """
        turns = self.store.path(reply.thread_id, reply.parent_id)
        return frozenset().union(*(links_in(t.text) for t in turns if t.author != "tool"))

    def _note(self, thread: dict[str, Any], level: str, question: str) -> str:
        """Code's note beside the newest message: the time, and the saved notes that fit it.

        Only a session that may see everything gets saved notes, as with past chats.
        """
        try:
            notes = chosen(self.saved_notes(thread), question) if level == "full" else []
        except Exception:  # noqa: BLE001 -- a reply without saved notes beats no reply
            notes = []
        return turn_note(self.store.clock().astimezone(), notes)

    def _prompt(self, thread: dict[str, Any], session: dict[str, Any], reply: Turn) -> Prompt:
        """The lead prompt from this thread's branch only, at the session's level (15.8.8)."""
        lead = LEADS[thread["lead"]]
        level = session["detail_level"]
        branch = [
            t
            for t in self.store.path(thread["id"], reply.parent_id)
            if t.author != "tool" and visible(t.detail_level, level)
        ]
        summary = self.store.summary(thread["id"], level)
        if summary is not None:
            ids = [t.id for t in branch]
            after = ids.index(summary["upto_turn"]) + 1 if summary["upto_turn"] in ids else 0
            branch = branch[min(after, max(0, len(branch) - self.settings.recent_turns)) :]
        # Only now, so a summary that ends at an empty reply still finds its place above.
        branch = [t for t in branch if t.author != "lead" or t.text]
        tools = self.tools.tools_for(identity_for(lead, session, thread))
        if thread["temporary"]:
            tools = [t for t in tools if t != "chats.search"]
        return Prompt(
            lead=lead.name,
            session_id=session["id"],
            role_prompt=self._role_prompt(lead),
            tools=tools,
            summary=summary["text"] if summary else "",
            # A source's address is a stranger's text, and this turn's tools are all back.
            recent_turns=[
                (t.author, without_addresses(t.text) if t.author == "lead" else t.text)
                for t in branch
            ],
            last_shown=self._last_shown(branch, level, tools),
            note=self._note(
                thread, level, next((t.text for t in reversed(branch) if t.author == "owner"), "")
            ),
        )

    def _last_shown(
        self, branch: list[Turn], level: str, offered: list[str]
    ) -> list[tuple[str, dict[str, Any], str]]:
        """What :data:`FOLLOW_UP_TOOLS` showed for the branch's last reply, oldest first.

        Tool turns hang under the reply they were made for, so a regenerated reply has its own.
        Only a tool that this turn may use counts (the thread may have moved to another lead),
        and only for a few minutes: the model has no clock to see that a result is old. Of the
        same call the newest result is kept, and older ones go first when there is too much.
        """
        reply = next((t for t in reversed(branch) if t.author not in ("owner", "tool")), None)
        if reply is None:
            return []
        since = self.store.clock() - timedelta(minutes=FOLLOW_UP_MINUTES)
        kept: list[tuple[str, dict[str, Any], str]] = []
        room = FOLLOW_UP_CHARS
        for turn in reversed(self.store.steps(reply.id)):
            tool = turn.tool or ""
            if tool not in FOLLOW_UP_TOOLS or tool not in offered:
                continue
            if not visible(turn.detail_level, level) or datetime.fromisoformat(turn.time) < since:
                continue
            args = _asked(turn.text)
            if len(turn.text) > room or (tool, args) in [(k[0], k[1]) for k in kept]:
                continue
            room -= len(turn.text)
            kept.insert(0, (tool, args, turn.text))
        return kept

    def _role_prompt(self, lead: Lead) -> str:
        """The lead's prompt; a broken persona file is audited and must not stop chat."""
        try:
            return lead_prompt(lead, self.settings.persona_dir)
        except (OSError, ValueError):
            self.audit.emit({"event": "lead.persona_unreadable", "agent": lead.name})
            return role_prompt(lead.name, lead.title)

    def _think(self, thread: dict[str, Any], session: dict[str, Any], reply: Turn,
               prompt: Prompt, ask: _Ask) -> tuple[ModelReply, str | None]:  # fmt: skip
        """Ask the model, running its tool calls, until it answers. Returns (answer, outcome)."""
        lead = LEADS[thread["lead"]]
        who = identity_for(lead, session, thread, reply.parent_id or "")
        stream = ask.stream
        offered = set(prompt.tools)
        proposed = None
        for _ in range(self.settings.max_tool_steps + 1):
            try:
                answer = self.model.reply(prompt, stream)
            except (ContextTooLong, Deferred) as exc:
                return ModelReply(f"I couldn't answer just now: {exc}.", failed=True), None
            except EngineUnavailable as exc:
                return ModelReply(UNAVAILABLE.format(reason=exc), failed=True), None
            except EngineFailed as exc:
                return ModelReply(FAILED.format(reason=exc), failed=True), None
            if answer.tool is None or stream.cancel.is_set():
                return answer, proposed
            who.extra["reply"] = reply.id
            who.extra["outside"] = (
                "turn"
                if any(t[0] in OUTSIDE_TOOLS for t in prompt.tool_results)
                else "chat"
                if self.read_outside(thread)
                else ""
            )
            stop = owner_stopped.set(stream.cancel.is_set)
            try:
                result = self._step(session, reply, who, answer, offered)
            finally:
                owner_stopped.reset(stop)
            if answer.tool == "work.propose_resolution" and result.get("status") == "ok":
                proposed = str(result["result"]["proposed"])
            told = result.get("result", result.get("reason", ""))
            text = json.dumps(told)
            is_tool = answer.tool == TOOL and TOOL in offered
            if answer.tool in (TOOL, "chats.search") and answer.tool in offered:
                # Words from a page are in the prompt from here on: only tools that read are left.
                offered &= set(AFTER_LOOKUP)
                prompt.tools = [name for name in prompt.tools if name in offered]
            if is_tool:
                text = json.dumps(ask.web.keep(told))
            prompt.tool_results.append((answer.tool, text))
            prompt.tool_args.append(dict(answer.args))
        return ModelReply("I stopped after too many tool calls in one turn."), None

    def read_outside(self, thread: dict[str, Any]) -> bool:
        """True when any turn of the thread, on any branch, has a tool in OUTSIDE_TOOLS.

        Also follows each ``parent_thread`` once.
        """
        visited: set[str] = set()

        def _check(tid: str) -> bool:
            if tid in visited:
                return False
            visited.add(tid)
            for turn in self.store.turns(tid):
                if turn.tool in OUTSIDE_TOOLS:
                    return True
            t = self.store.thread(tid)
            pt = t.get("parent_thread") if t else None
            if pt:
                return _check(pt)
            return False

        return _check(thread["id"])

    def _tool(self, who: Any, answer: ModelReply, offered: set[str]) -> dict[str, Any]:
        """One tool call: through the tool server if it is offered, else "no such tool"."""
        tool = answer.tool or ""
        if tool not in offered:
            self.audit.emit(
                {"event": "lead.no_such_tool", "agent": who.agent, "task": who.task, "tool": tool}
            )
            return {"status": "no_such_tool", "reason": f"there is no {tool} tool here"}
        return self.tools.call(who, tool, answer.args)

    def _step(self, session: dict[str, Any], reply: Turn, who: Any, answer: ModelReply,
              offered: set[str]) -> dict[str, Any]:  # fmt: skip
        """One tool call, kept under the reply from its start, so Brain can show it running."""
        step = self.store.add_turn(
            session, reply.id, "tool", "", tool=answer.tool or "", state="streaming"
        )
        text, state = "", "stopped"
        try:
            self._emit(reply.id)
            result = self._tool(who, answer, offered)
            text = json.dumps(result.get("result", result.get("reason", "")))
            state = "done" if result.get("status") == "ok" else "stopped"
        finally:
            self.store.update_turn(step.id, text, state)
        self._emit(reply.id)
        return result

    def _partial(self, reply_id: str, text: str) -> None:
        """The model's words so far, written into the reply turn while it streams."""
        self.store.update_turn(reply_id, text, "streaming")
        self._emit(reply_id)

    def _stream(
        self, reply: Turn, answer: ModelReply, cancel: threading.Event, foot: str = ""
    ) -> None:
        """Finish the reply turn; a stand-in answer is written word by word first.

        ``foot`` stands under it also when the reply is empty or was stopped: the Owner always
        sees what was sent.
        """
        if answer.streamed:
            text = answer.text or ("" if answer.stopped or cancel.is_set() else NO_ANSWER)
            stopped = answer.stopped or cancel.is_set()
            text = (text + foot).lstrip("\n") if foot else text
            self.store.update_turn(reply.id, text, "stopped" if stopped else "done")
            self._emit(reply.id)
            return
        words, text = answer.text.split(" "), ""
        for word in words:
            if cancel.is_set():
                break
            text = f"{text} {word}".strip()
            self.store.update_turn(reply.id, text, "streaming")
            self._emit(reply.id)
            if self.settings.word_delay_s:
                time.sleep(self.settings.word_delay_s)
        text = (text + foot).lstrip("\n") if foot else text
        self.store.update_turn(reply.id, text, "stopped" if cancel.is_set() else "done")
        self._emit(reply.id)

    def _after(self, thread: dict[str, Any], session: dict[str, Any], proposed: str | None) -> None:
        """Settle the session, hand a Discord-level summary over, apply a resolution."""
        self.store.set_session(session["id"], "idle", cause="turn_ended")
        if thread["data_class"] == "restricted" and session["detail_level"] == "full":
            fresh = self.store.thread(thread["id"]) or thread
            for level in sorted(set(self.settings.discord_levels.values()) - {"full"}):
                turns = self.store.path(thread["id"], fresh["head_turn"])
                own = [t for t in turns if visible(t.detail_level, level)]
                text = summarize(turns, thread_label(thread, level), level)
                self.store.save_summary(thread["id"], level, text, own[-1].id if own else None)
        if proposed is not None:
            self.store.resolve(thread["id"], proposed, actor=LEADS[thread["lead"]].name)

    def _make_room(self, session_id: str) -> None:
        """Hibernate the least recently active idle sessions past the live-session cap."""
        live = self.store.live_lead_sessions()
        extra = len(live) - self.settings.max_live_lead_sessions
        for session in live:
            if extra <= 0:
                return
            if session["id"] != session_id and session["state"] == "idle":
                self.hibernate(session)
                extra -= 1

    def _emit(self, turn_id: str) -> None:
        turn = self.store.turn(turn_id)
        if turn is None:
            return
        for listener in list(self.listeners):
            listener(turn)

    def close(self) -> None:
        """Finish running turns and stop the pool."""
        self._closing = True
        self._pool.shutdown(wait=True)
