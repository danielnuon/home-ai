"""Idea chat sessions: from a loose idea to a factory request (spec v2 §14, first iteration).

Brain's idea routes call :class:`IdeaSessions`. A session starts from the Owner's loose idea;
the planner asks numbered questions (``idea_chat``) for at most three rounds; the Owner answers
or says "frame it"; the planner then frames the idea, which is saved as an internal
``type: idea`` note; the Owner confirms, which writes the factory request. The model, the vault
and the request folder are injected callables, so this module never opens a socket, reads the
vault or knows which model runs: Brain's wiring decides that. Session state is one versioned
JSON file per session under ``store``.
"""

import contextlib
import hashlib
import json
import os
import re
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from aiplatform.jobs import idea_chat
from aiplatform.jobs.idea_chat import (
    DATA_RULES,
    PLACE_RULES,
    IdeaTurn,
    parse_questions,
    question_messages,
    rounds_left,
    wants_frame,
)
from aiplatform.jobs.idea_frame import frame_draft
from aiplatform.personas import QUALITY_RULES

SESSION_VERSION = 1
"""Format version of a stored session file."""
STATES = ("asking", "framed", "confirmed")
"""A session's life: questions, then a framed note, then a confirmed request."""
MAX_ASSUMPTIONS = 5
"""Most assumption and test pairs a frame may carry."""
_FRAME_RULES = (
    "You write the plan for a software idea the Owner has discussed with you. Reply with exactly "
    "these lines and nothing else. One line 'PROBLEM: ' and what the Owner has trouble with or "
    "wants, in one sentence about them and never about this conversation. Then one to "
    f"{MAX_ASSUMPTIONS} lines 'ASSUMPTION: ' and one thing you decided because the Owner didn't "
    "say it, then ' | TEST: ' and how the finished work shows whether that was right. Then one "
    "line 'RECOMMENDATION: Build ' and what to build, in two to four sentences: every feature, "
    "field, number and limit the Owner gave, in their words, and nothing they didn't ask for. "
    "Choose the simplest thing that does it. Where the Owner left something open, pick one way, "
    "list it as an assumption and write the same thing in the RECOMMENDATION, which must be "
    "enough to build from by itself. When the Owner asked for something that waits for approval, "
    "such as deleting, the RECOMMENDATION says that it is done, how, and that it is done only "
    "after the Owner approves what is shown. Never offer two "
    "ways, never invent a number or a place and state it as theirs, never complain about missing "
    "answers, never tell the Owner to clarify, and never list as an assumption what they already "
    "said. "
)
_SHARED = f"{PLACE_RULES} {DATA_RULES}\n\n{QUALITY_RULES}"
FRAME_PROMPT = _FRAME_RULES + _SHARED
"""The planner's system text for framing, ending with the rules every role shares."""
REVISE_PROMPT = (
    _FRAME_RULES
    + "The last planner turn is your earlier plan and the last owner turn is a change the Owner "
    "wants. Write the whole plan again with that change made: the RECOMMENDATION line must say "
    "it, every line and test it makes untrue must go, and the rest stays. " + _SHARED
)
"""The planner's system text for framing again after the Owner asked for a change."""

SAME_WORDS = 0.75
"""Two questions sharing more than this part of their words are one: the model rewords a repeat."""

Ask = Callable[[list[dict[str, str]]], str]
"""Sends chat messages to the planner's local model and returns its reply text."""
SaveNote = Callable[[str, str], str]
"""``(file name, note text)`` -> the note's path relative to the internal class folder."""
WriteRequest = Callable[[str, str], str]
"""``(session id, request text)`` -> where the request was written, for display."""


@dataclass(frozen=True)
class IdeaSession:
    """One idea conversation as stored and as Brain shows it.

    Attributes:
        id: ``idea-YYYYMMDD-HHMMSS-<6 hex>`` (see :func:`new_id`).
        idea: The Owner's loose idea as first written.
        turns: The conversation after the idea, oldest first.
        state: One of :data:`STATES`.
        framed: The framed Markdown body (``idea_frame.frame_draft``), ``""`` until framed.
        note_rel: The idea note's path relative to the internal class folder, ``""`` until
            framed.
        request_rel: What ``WriteRequest`` returned, ``""`` until confirmed.
    """

    id: str
    idea: str
    turns: tuple[IdeaTurn, ...] = field(default=())
    state: str = "asking"
    framed: str = ""
    note_rel: str = ""
    request_rel: str = ""


def new_id(idea: str, now: datetime) -> str:
    """A new session id: ``"idea-" + now.strftime("%Y%m%d-%H%M%S") + "-" + h``.

    ``h`` is the first 6 hex characters of ``hashlib.sha256(idea.encode()).hexdigest()``.

    Args:
        idea: The Owner's idea text.
        now: The current time.

    Returns:
        The id; it always matches ``idea_chat``'s id rule.
    """
    h = hashlib.sha256(idea.encode()).hexdigest()[:6]
    return f"idea-{now.strftime('%Y%m%d-%H%M%S')}-{h}"


def to_json(session: IdeaSession) -> str:
    r"""The stored form of a session.

    ``json.dumps({"version": SESSION_VERSION, "id", "idea", "turns": [{"role", "text"}, ...],
    "state", "framed", "note_rel", "request_rel"}, ensure_ascii=False, indent=2) + "\n"``.

    Args:
        session: The session.

    Returns:
        The JSON text.
    """
    data = {
        "version": SESSION_VERSION,
        "id": session.id,
        "idea": session.idea,
        "turns": [{"role": t.role, "text": t.text} for t in session.turns],
        "state": session.state,
        "framed": session.framed,
        "note_rel": session.note_rel,
        "request_rel": session.request_rel,
    }
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def from_json(text: str) -> IdeaSession:
    """Read a stored session back; the inverse of :func:`to_json`.

    Args:
        text: A stored session file's text.

    Returns:
        The session.

    Raises:
        ValueError: Not a JSON object, ``version`` other than :data:`SESSION_VERSION`, a
            missing or non-string field, a turn role outside ``idea_chat.ROLES``, or a state
            outside :data:`STATES`. The message names the field, never its value.
    """  # noqa: DOC502 the queue task writing the body raises it
    from aiplatform.jobs.idea_chat import ROLES

    data = json.loads(text)
    _check_dict(data)
    _check_version(data)
    _check_str_fields(data)
    turns = _check_turns(data, ROLES)
    _check_state(data)
    return IdeaSession(
        id=data["id"],
        idea=data["idea"],
        turns=turns,
        state=data["state"],
        framed=data["framed"],
        note_rel=data["note_rel"],
        request_rel=data["request_rel"],
    )


def _check_dict(data: object) -> None:
    if not isinstance(data, dict):
        raise ValueError("not a JSON object")


def _check_version(data: dict[str, object]) -> None:
    if data.get("version") != SESSION_VERSION:
        raise ValueError("version")


def _check_str_fields(data: dict[str, object]) -> None:
    for field_name in ("id", "idea", "state", "framed", "note_rel", "request_rel"):
        val = data.get(field_name)
        if val is None:
            raise ValueError(field_name)
        if not isinstance(val, str):
            raise ValueError(field_name)


def _check_turns(data: dict[str, object], roles: tuple[str, ...]) -> tuple[IdeaTurn, ...]:
    turns = data.get("turns")
    if not isinstance(turns, list):
        raise ValueError("turns")
    result: list[IdeaTurn] = []
    for t in turns:
        if not isinstance(t, dict):
            raise ValueError("turn")
        role = t.get("role")
        if role is None or not isinstance(role, str):
            raise ValueError("role")
        if role not in roles:
            raise ValueError("role")
        text_val = t.get("text")
        if text_val is None or not isinstance(text_val, str):
            raise ValueError("text")
        result.append(IdeaTurn(role=role, text=text_val))
    return tuple(result)


def _check_state(data: dict[str, object]) -> None:
    state = data.get("state")
    if state not in STATES:
        raise ValueError("state")


def frame_messages(idea: str, turns: Sequence[IdeaTurn]) -> list[dict[str, str]]:
    """The two chat messages that ask the planner to frame the idea.

    ``[{"role": "system", "content": FRAME_PROMPT}, {"role": "user", "content":
    json.dumps({"idea": idea, "turns": [{"role", "text"}, ...]}, ensure_ascii=False,
    separators=(",", ":"))}]``.

    Args:
        idea: The Owner's idea.
        turns: The conversation so far.

    Returns:
        The messages.

    Raises:
        ValueError: ``idea`` is blank.
    """
    if not idea.strip():
        raise ValueError("idea is blank")
    turns_list = [{"role": t.role, "text": t.text} for t in turns]
    user_content = json.dumps(
        {"idea": idea, "turns": turns_list},
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return [
        {"role": "system", "content": FRAME_PROMPT},
        {"role": "user", "content": user_content},
    ]


def _split_assumption(rest: str) -> tuple[str, str] | None:
    """Split an assumption line on its first ``| TEST:``.

    Returns ``(assumption, test)`` or ``None`` if no valid split.
    """
    m = re.search(r"\s*\|\s*test:", rest, re.IGNORECASE)
    if m is None:
        return None
    abs_idx = m.start()
    assumption = rest[:abs_idx].strip()
    test = rest[m.end() :].strip()
    if assumption and test:
        return (assumption, test)
    return None


def _parse_line(stripped: str) -> tuple[str | None, str | None, tuple[str, str] | None]:
    """Parse one stripped line. Returns (problem, recommendation, assumption)."""
    lower = stripped.lower()
    if lower.startswith("problem:"):
        val = stripped[len("problem:") :].strip()
        return (val, None, None)
    elif lower.startswith("recommendation:"):
        return (None, stripped[len("recommendation:") :].strip(), None)
    elif lower.startswith("assumption:"):
        result = _split_assumption(stripped[len("assumption:") :].strip())
        if result is not None:
            return (None, None, result)
    return (None, None, None)


def parse_frame(reply: str) -> tuple[str, list[tuple[str, str]], str]:
    """Read the planner's framing reply: (problem, [(assumption, test), ...], recommendation).

    Lines are stripped and blank ones skipped. ``PROBLEM:``, ``ASSUMPTION:`` and
    ``RECOMMENDATION:`` prefixes match case-insensitively; the text after the prefix is
    stripped. An assumption line splits on its first ``| TEST:`` (case-insensitive, spaces
    around ``|`` optional). Other lines are ignored. The first PROBLEM and the first
    RECOMMENDATION count; at most :data:`MAX_ASSUMPTIONS` pairs are kept, in order.

    Args:
        reply: The model's reply.

    Returns:
        The three parts.

    Raises:
        ValueError: No PROBLEM, no RECOMMENDATION, no complete assumption pair, or a blank
            part.
    """
    problem: str | None = None
    first_recommendation: str | None = None
    assumptions: list[tuple[str, str]] = []
    for line in reply.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        p, r, a = _parse_line(stripped)
        if p is not None and problem is None:
            problem = p
        if r is not None and first_recommendation is None:
            first_recommendation = r
        if a is not None:
            assumptions.append(a)
    if not problem:
        raise ValueError("no PROBLEM")
    if first_recommendation is None:
        raise ValueError("no RECOMMENDATION")
    if not first_recommendation:
        raise ValueError("blank RECOMMENDATION")
    if not assumptions:
        raise ValueError("no assumption")
    return (problem, assumptions[:MAX_ASSUMPTIONS], first_recommendation)


def _new_questions(questions: Sequence[str], turns: Sequence[IdeaTurn]) -> list[str]:
    """The questions no earlier planner turn asked, not even in nearly the same words."""

    def words(text: str) -> set[str]:
        return set(re.findall(r"\w+", text.lower()))

    def same(one: set[str], other: set[str]) -> bool:
        return one == other or len(one & other) > SAME_WORDS * len(one | other)

    asked = [
        words(re.sub(r"^\d+\.\s", "", line))
        for turn in turns
        if turn.role == "planner"
        for line in turn.text.splitlines()
    ]
    return [q for q in questions if not any(same(words(q), old) for old in asked)]


def idea_title(idea: str) -> str:
    """The first non-blank line of an idea, stripped and cut to 80 characters.

    Args:
        idea: The Owner's idea text.

    Returns:
        The title, or ``""`` for a blank idea.
    """
    return next((line.strip()[:80] for line in idea.splitlines() if line.strip()), "")


def note_text(session: IdeaSession, framed: str, now: datetime) -> str:
    r"""The idea note saved through the vault.

    ``"---\ntype: idea\nid: <id>\ncreated: <now.isoformat()>\n---\n# <title>\n\n" +
    framed``, where ``<title>`` is the first non-blank line of ``session.idea``, stripped and
    cut to 80 characters.

    Args:
        session: The session being framed.
        framed: The framed body from ``idea_frame.frame_draft``.
        now: The current time.

    Returns:
        The note text, ending with one newline.
    """
    title = idea_title(session.idea)
    front = f"---\ntype: idea\nid: {session.id}\ncreated: {now.isoformat()}\n---\n# {title}\n\n"
    return front + framed


class IdeaSessions:
    """The idea chat's state machine over injected model, vault and request writers."""

    def __init__(
        self,
        store: Path,
        ask: Ask,
        save_note: SaveNote,
        write_request: WriteRequest,
        now: Callable[[], datetime],
    ) -> None:
        """Keep the collaborators; ``store`` is created on first write.

        Args:
            store: Folder holding ``<id>.json`` session files.
            ask: The planner model.
            save_note: Writes the idea note.
            write_request: Writes the factory request.
            now: The clock.
        """
        self._store = store
        self._ask = ask
        self._save_note = save_note
        self._write_request = write_request
        self._now = now

    def _write(self, session: IdeaSession) -> None:
        """Replace the session's file in one step, readable by this account only.

        A crash or a full disk half way leaves the old file as it was.

        Args:
            session: What to store.
        """
        self._store.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd, temp = tempfile.mkstemp(dir=self._store, prefix=".idea-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as out:
                out.write(to_json(session))
                out.flush()
                os.fsync(out.fileno())
            os.replace(temp, self._store / f"{session.id}.json")
        finally:
            with contextlib.suppress(FileNotFoundError):  # gone once it took the file's place
                os.unlink(temp)

    def recent(self, limit: int) -> list[IdeaSession]:
        """The newest stored sessions, newest first.

        Takes the file names in ``store`` that are ``<id>.json`` with an id this module makes
        (``idea-``, 8 digits, ``-``, 6 digits, ``-``, 6 lowercase hex; ASCII only), sorts the ids
        from last to first (they start with the time) and reads files until ``limit`` sessions
        are read. A file that can't be opened, isn't UTF-8, fails :func:`from_json` or holds
        another id is skipped. A missing ``store`` gives ``[]``. Nothing is written.

        Args:
            limit: The most sessions to return.

        Returns:
            The sessions.
        """
        id_re = re.compile(r"idea-[0-9]{8}-[0-9]{6}-[a-f0-9]{6}[.]json")
        if not self._store.is_dir():
            return []
        results: list[IdeaSession] = []
        for name in sorted(self._store.iterdir(), key=lambda p: p.name, reverse=True):
            if len(results) >= limit:
                break
            if not id_re.fullmatch(name.name):
                continue
            try:
                text = name.read_text(encoding="utf-8")
            except (OSError, ValueError):
                continue
            try:
                session = from_json(text)
            except (OSError, ValueError):
                continue
            if session.id != name.stem:
                continue
            results.append(session)
        return results

    def get(self, session_id: str) -> IdeaSession:
        """A stored session.

        Args:
            session_id: The id.

        Returns:
            The session read from ``store / f"{session_id}.json"``.

        Raises:
            KeyError: The id fails ``idea_chat``'s id rule or has no file.
        """
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", session_id):
            raise KeyError(session_id)
        path = self._store / f"{session_id}.json"
        if not path.exists():
            raise KeyError(session_id)
        return from_json(path.read_text(encoding="utf-8"))

    def start(self, idea: str) -> IdeaSession:
        r"""Open a session and ask the first question round.

        Builds ``IdeaSession(new_id(idea, now()), idea)``, asks the model with
        ``idea_chat.question_messages(idea, [])``, appends one planner turn holding the
        questions from ``idea_chat.parse_questions`` joined as ``"1. ...\n2. ..."``, saves and
        returns it. Nothing is saved if the model call or the parse raises.

        Args:
            idea: The Owner's loose idea.

        Returns:
            The new session in state ``"asking"``.

        Raises:
            ValueError: A blank idea, or a reply with no numbered question.
        """  # noqa: DOC502 question_messages and parse_questions raise it
        questions = parse_questions(self._ask(question_messages(idea, [])))
        joined = "\n".join(f"{i + 1}. {q}" for i, q in enumerate(questions))
        session_id = new_id(idea, self._now())
        session = IdeaSession(
            id=session_id,
            idea=idea,
            turns=(IdeaTurn(role="planner", text=joined),),
            state="asking",
        )
        self._write(session)
        return session

    def answer(self, session_id: str, text: str) -> IdeaSession:
        """Add the Owner's answer, then ask again or frame.

        Appends an owner turn. If ``idea_chat.wants_frame(text)`` or
        ``idea_chat.rounds_left`` of the new turns is 0, returns :meth:`frame` of the saved
        session. Otherwise asks the next round as :meth:`start` does, leaves out the questions
        an earlier round already asked, appends the planner turn, saves and returns. When every
        question was asked before, it frames instead. Nothing is saved if the
        model call or the parse raises.

        Args:
            session_id: The session.
            text: The Owner's answer.

        Returns:
            The updated session.

        Raises:
            KeyError: As :meth:`get`.
            ValueError: Blank text, or the session is not ``"asking"``.
        """  # noqa: DOC503 the queue task writing the body raises it
        if not text.strip():
            raise ValueError("text is blank")
        session = self.get(session_id)
        if session.state != "asking":
            raise ValueError("session is not asking")
        turn = IdeaTurn(role="owner", text=text)
        new_turns = (*session.turns, turn)
        if wants_frame(text) or rounds_left(new_turns) == 0:
            # Not ``frame``: it reads the stored turns, which lack this answer.
            messages = frame_messages(session.idea, new_turns)
            return self._frame_session(session, session_id, messages, new_turns)
        questions = _new_questions(
            parse_questions(self._ask(question_messages(session.idea, new_turns))), session.turns
        )
        if not questions:  # the model has nothing left to ask
            messages = frame_messages(session.idea, new_turns)
            return self._frame_session(session, session_id, messages, new_turns)
        joined = "\n".join(f"{i + 1}. {q}" for i, q in enumerate(questions))
        planner_turn = IdeaTurn(role="planner", text=joined)
        new_turns = (*new_turns, planner_turn)
        session = IdeaSession(
            id=session.id,
            idea=session.idea,
            turns=new_turns,
            state="asking",
        )
        self._write(session)
        return session

    def _frame_session(
        self,
        session: IdeaSession,
        session_id: str,
        messages: list[dict[str, str]],
        turns: tuple[IdeaTurn, ...] | None = None,
    ) -> IdeaSession:
        """Ask the model, parse, render, save note and session as framed.

        Args:
            session: The session being framed.
            session_id: The session id.
            messages: The messages to send to the model.
            turns: The turns to store; defaults to ``session.turns``.

        Returns:
            The framed session.

        Raises:
            ValueError: The reply can't be parsed (the session is left unchanged).
        """  # noqa: DOC502 parse_frame raises ValueError
        reply = self._ask(messages)
        problem, assumptions, recommendation = parse_frame(reply)
        framed = frame_draft(problem, assumptions, recommendation)
        note_rel = self._save_note(f"{session_id}.md", note_text(session, framed, self._now()))
        if turns is None:
            turns = session.turns
        framed_session = IdeaSession(
            id=session.id,
            idea=session.idea,
            turns=turns,
            state="framed",
            framed=framed,
            note_rel=note_rel,
            request_rel="",
        )
        self._write(framed_session)
        return framed_session

    def frame(self, session_id: str) -> IdeaSession:
        """Frame the idea now and save its note.

        Asks the model with :func:`frame_messages`, reads it with :func:`parse_frame`, renders
        ``framed`` with ``idea_frame.frame_draft``, calls ``save_note(f"{id}.md",
        note_text(...))`` and saves the session as ``"framed"`` with ``framed`` and
        ``note_rel``. A session already ``"framed"`` is framed again (the Owner kept editing).

        Args:
            session_id: The session.

        Returns:
            The framed session.

        Raises:
            KeyError: As :meth:`get`.
            ValueError: The session is ``"confirmed"``, or the reply can't be parsed (the
                session is left unchanged).
        """  # noqa: DOC503 self.get() can raise KeyError
        session = self.get(session_id)
        if session.state == "confirmed":
            raise ValueError("session is confirmed")
        messages = frame_messages(session.idea, session.turns)
        return self._frame_session(session, session_id, messages, session.turns)

    def revise(self, session_id: str, text: str) -> IdeaSession:
        """Frame a framed idea again with the Owner's change.

        The new turns are the old ones, a planner turn holding the present ``framed`` text and an
        owner turn holding ``text``. Asks the model with :func:`frame_messages` of those turns,
        its system text replaced by :data:`REVISE_PROMPT`, then parses, renders, saves the note
        and saves the session as :meth:`frame` does, with the new turns. Nothing is saved if the
        model call or the parse raises.

        Args:
            session_id: The session.
            text: What the Owner wants changed.

        Returns:
            The session, framed again.

        Raises:
            KeyError: As :meth:`get`.
            ValueError: Blank text, a session that is not ``"framed"``, or a reply that can't be
                parsed.
        """  # noqa: DOC503 self.get() can raise KeyError
        session = self.get(session_id)
        if not text.strip():
            raise ValueError("text is blank")
        if session.state != "framed":
            raise ValueError("session is not framed")
        new_turns = (
            *session.turns,
            IdeaTurn(role="planner", text=session.framed),
            IdeaTurn(role="owner", text=text),
        )
        messages = frame_messages(session.idea, new_turns)
        # Replace the system message with REVISE_PROMPT
        messages[0] = {"role": "system", "content": REVISE_PROMPT}
        return self._frame_session(session, session_id, messages, new_turns)

    def confirm(self, session_id: str) -> IdeaSession:
        """Send the framed idea to the factory.

        Calls ``write_request(id, idea_chat.request_text(id, framed))`` and saves the session
        as ``"confirmed"`` with ``request_rel``. A second confirm raises instead of writing a
        second request.

        Args:
            session_id: The session.

        Returns:
            The confirmed session.

        Raises:
            KeyError: As :meth:`get`.
            ValueError: The session is not ``"framed"``.
        """  # noqa: DOC503 self.get() can raise KeyError
        session = self.get(session_id)
        if session.state != "framed":
            raise ValueError("session is not framed")
        request_text_str = idea_chat.request_text(session.framed, session.id)
        request_rel = self._write_request(session.id, request_text_str)
        confirmed = IdeaSession(
            id=session.id,
            idea=session.idea,
            turns=session.turns,
            state="confirmed",
            framed=session.framed,
            note_rel=session.note_rel,
            request_rel=request_rel,
        )
        self._write(confirmed)
        return confirmed
