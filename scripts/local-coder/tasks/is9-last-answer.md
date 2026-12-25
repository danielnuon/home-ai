---
id: is9-last-answer
kind: fix
risk: R1
priority: 3
steps: 30
minutes: 25
data_class: public
depends_on: [is8-revise]
allowed_paths:
  - src/aiplatform/jobs/idea_sessions.py
  - tests/aiplatform/test_is4_answer.py
  - tests/aiplatform/test_is9_last_answer.py
checks:
  - python -m pytest -q tests/aiplatform/test_is4_answer.py tests/aiplatform/test_is9_last_answer.py tests/aiplatform/test_is3_start_get.py tests/aiplatform/test_is5_frame.py tests/aiplatform/test_is6_confirm.py tests/aiplatform/test_is7_recent.py tests/aiplatform/test_is8_revise.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/jobs/idea_sessions.py tests/aiplatform/test_is4_answer.py tests/aiplatform/test_is9_last_answer.py
  - ruff format --check src/aiplatform/jobs/idea_sessions.py tests/aiplatform/test_is4_answer.py tests/aiplatform/test_is9_last_answer.py
  - mypy --follow-imports=silent src/aiplatform/jobs/idea_sessions.py
  - pydoclint src/aiplatform/jobs/idea_sessions.py
---
# Idea chat sessions: keep the Owner's last answer

## Goal
The review of is3b to is8 found that `IdeaSessions.answer` drops the Owner's last answer: it hands over to `frame`, which reads the stored session, and that one does not hold the new answer yet. So neither the planner nor the stored session gets it. The first script fixes that in src/aiplatform/jobs/idea_sessions.py, and also: `recent` accepts only ASCII digits and no trailing line break, session files are read and written as UTF-8, and dead code goes. The second script moves the override in tests/aiplatform/test_is4_answer.py to the method that `answer` calls now. Run both:
```python
from pathlib import Path

path = Path("src/aiplatform/jobs/idea_sessions.py")
text = path.read_text()
old = """from typing import NoReturn
"""
new = """"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """def _not_written(task: str) -> NoReturn:
    \"\"\"Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    \"\"\"
    raise NotImplementedError(f"written by queue task {task}")


"""
new = """"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """re.compile(r"^idea-\\d{8}-\\d{6}-[a-f0-9]{6}\\.json$")"""
new = """re.compile(r"idea-[0-9]{8}-[0-9]{6}-[a-f0-9]{6}[.]json")"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """if not id_re.match(name.name):"""
new = """if not id_re.fullmatch(name.name):"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """return from_json(path.read_text())"""
new = """return from_json(path.read_text(encoding="utf-8"))"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """reply with no numbered question.
        \"\"\"
"""
new = """reply with no numbered question.
        \"\"\"  # noqa: DOC502 question_messages and parse_questions raise it
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """        try:
            messages = question_messages(idea, [])
        except ValueError:
            raise
        reply = self._ask(messages)
        try:
            questions = parse_questions(reply)
        except ValueError:
            raise
"""
new = """        questions = parse_questions(self._ask(question_messages(idea, [])))
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """        try:
            messages = question_messages(session.idea, new_turns)
        except ValueError:
            raise
        reply = self._ask(messages)
        try:
            questions = parse_questions(reply)
        except ValueError:
            raise
"""
new = """        questions = parse_questions(self._ask(question_messages(session.idea, new_turns)))
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """            return self.frame(session_id)
"""
new = """            # Not ``frame``: it reads the stored turns, which lack this answer.
            messages = frame_messages(session.idea, new_turns)
            return self._frame_session(session, session_id, messages, new_turns)
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """path.write_text(to_json(framed_session))"""
new = """path.write_text(to_json(framed_session), encoding="utf-8")"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """path.write_text(to_json(confirmed))"""
new = """path.write_text(to_json(confirmed), encoding="utf-8")"""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = "path.write_text(to_json(session))"
assert text.count(old) == 2
text = text.replace(old, 'path.write_text(to_json(session), encoding="utf-8")')
path.write_text(text)
```

```python
from pathlib import Path

path = Path("tests/aiplatform/test_is4_answer.py")
text = path.read_text()
old = """    \"\"\"Marker returned by an overridden frame.\"\"\""""
new = """    \"\"\"Marker returned by an overridden framing step.\"\"\""""
assert text.count(old) == 1, old
text = text.replace(old, new)
old = """    \"\"\"Subclass that overrides frame to return a marker session.\"\"\"

    def frame(self, session_id: str) -> IdeaSession:
"""
new = """    \"\"\"Subclass that overrides the framing step to return a marker session.\"\"\"

    def _frame_session(
        self,
        session: IdeaSession,
        session_id: str,
        messages: list[dict[str, str]],
        turns: tuple[IdeaTurn, ...] | None = None,
    ) -> IdeaSession:
"""
assert text.count(old) == 1, old
text = text.replace(old, new)
path.write_text(text)
```

## How to work
- Save each script below as a file in /tmp and run it from /work with `python3`. Each stops with an error when its old text is not found exactly once. Change a listed file only this way: never write an existing file out again with `cat >`, because you have not read all of it.
- A docstring's first line is one whole sentence on that line. When ruff names D205, shorten the sentence.
- After each step run the checks. When all pass, submit.

## Tests
Create tests/aiplatform/test_is9_last_answer.py with exactly this, without the first line, which only names the file:
```python
# FILE tests/aiplatform/test_is9_last_answer.py
"""Tests that framing sees and keeps the Owner's last answer, and how sessions are stored."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from aiplatform.jobs.idea_chat import IdeaTurn
from aiplatform.jobs.idea_sessions import IdeaSession, IdeaSessions, to_json

GOOD = "PROBLEM: p\nASSUMPTION: a | TEST: t\nRECOMMENDATION: r"


class Bench:
    """Sessions with a planner that gives the queued replies and remembers what it was sent."""

    def __init__(self, store: Path) -> None:
        """No replies yet."""
        self.store = store
        self.replies: list[str] = []
        self.sent: list[str] = []
        self.sessions = IdeaSessions(
            store=store,
            ask=self.ask,
            save_note=lambda _name, _text: "drafts/x.md",
            write_request=lambda _sid, _text: "requests/x.md",
            now=lambda: datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC),
        )

    def ask(self, messages: list[dict[str, str]]) -> str:
        """The next reply."""
        self.sent.append(messages[1]["content"])
        return self.replies.pop(0)

    def asked_twice(self) -> IdeaSession:
        """A session whose third round of questions waits for an answer."""
        self.replies = ["1. One?", "1. Two?", "1. Three?"]
        session = self.sessions.start("A made-up idea")
        session = self.sessions.answer(session.id, "first")
        return self.sessions.answer(session.id, "second")


@pytest.fixture
def bench(tmp_path: Path) -> Bench:
    """An empty store."""
    return Bench(tmp_path)


def test_the_last_answer_is_framed_and_kept(bench: Bench) -> None:
    """The planner reads it, and it is stored."""
    session = bench.asked_twice()
    bench.replies = [GOOD]
    framed = bench.sessions.answer(session.id, "third")
    assert framed.state == "framed"
    assert "third" in bench.sent[-1]
    assert framed.turns == (*session.turns, IdeaTurn("owner", "third"))
    assert bench.sessions.get(session.id) == framed


def test_frame_it_is_kept_too(bench: Bench) -> None:
    """Asking for the frame is an answer like any other."""
    bench.replies = ["1. One?", GOOD]
    session = bench.sessions.start("A made-up idea")
    framed = bench.sessions.answer(session.id, "frame it")
    assert framed.turns[-1] == IdeaTurn("owner", "frame it")


def test_a_failed_frame_can_be_answered_again(bench: Bench) -> None:
    """Nothing is stored, so the answer is not there twice."""
    session = bench.asked_twice()
    path = bench.store / f"{session.id}.json"
    before = path.read_bytes()
    bench.replies = ["nonsense", GOOD]
    with pytest.raises(ValueError, match="PROBLEM"):
        bench.sessions.answer(session.id, "third")
    assert path.read_bytes() == before
    framed = bench.sessions.answer(session.id, "third")
    assert [turn.text for turn in framed.turns].count("third") == 1


@pytest.mark.parametrize("name", ["idea-2026010{}-030405-abcdef.json", "{}.json\n"])
def test_recent_reads_only_names_this_module_makes(bench: Bench, name: str) -> None:
    """Not another alphabet's digit, nor a line break at the end."""
    good = "idea-20260102-030405-abcdef"
    session = IdeaSession(good, "A made-up idea")
    (bench.store / f"{good}.json").write_text(to_json(session))
    odd = bench.store / name.format("\u0661" if "2026" in name else "idea-20260103-030405-abcdef")
    odd.write_text(to_json(IdeaSession(odd.stem, "A made-up idea")))
    assert bench.sessions.recent(9) == [session]


def test_sessions_are_stored_as_utf8(bench: Bench) -> None:
    """Whatever the machine's own encoding is."""
    bench.replies = ["1. Où?", "1. Où?", GOOD]
    session = bench.sessions.start("Un café \U0001f600")
    bench.sessions.answer(session.id, "là")
    framed = bench.sessions.answer(session.id, "frame it")
    assert bench.sessions.confirm(session.id).idea == framed.idea == "Un café \U0001f600"
    assert "Un café \U0001f600" in (bench.store / f"{session.id}.json").read_bytes().decode()
```

## Read only these
- `sed -n '/def recent/,/def frame/p' src/aiplatform/jobs/idea_sessions.py`

## Boundaries
Only the listed paths. An independent reviewer reads every line. Never edit tests/aiplatform/test_pivot_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
