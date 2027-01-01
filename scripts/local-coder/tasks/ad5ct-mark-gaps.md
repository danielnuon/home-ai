---
id: ad5ct-mark-gaps
kind: feature
risk: R1
priority: 1
steps: 20
minutes: 20
data_class: public
depends_on: [ad5at-outside-proof]
gates: [done:ad5at-outside-proof]
allowed_paths:
  - src/aiplatform/pipeline_engine/tools.py
  - src/aiplatform/pipeline_engine/lead_loop.py
  - src/aiplatform/pipeline_engine/endpoints.py
  - tests/aiplatform/test_ad5at_outside_proof.py
  - tests/aiplatform/test_ad5ct_mark_gaps.py
  - docs/changes/outside-mark-gaps.md
checks:
  - python -m pytest -q tests/aiplatform/test_ad5ct_mark_gaps.py tests/aiplatform/test_ad5at_outside_proof.py tests/aiplatform/test_ad5a_outside_mark.py tests/aiplatform/test_front_door.py
  - ruff check src/aiplatform/pipeline_engine/ tests/aiplatform/test_ad5at_outside_proof.py tests/aiplatform/test_ad5ct_mark_gaps.py
  - ruff format --check src/aiplatform/pipeline_engine/ tests/aiplatform/test_ad5at_outside_proof.py tests/aiplatform/test_ad5ct_mark_gaps.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/tools.py src/aiplatform/pipeline_engine/lead_loop.py src/aiplatform/pipeline_engine/endpoints.py tests/aiplatform/test_ad5ct_mark_gaps.py
  - pydoclint src/aiplatform/pipeline_engine/tools.py src/aiplatform/pipeline_engine/lead_loop.py src/aiplatform/pipeline_engine/endpoints.py
---
# Keep the outside mark when a chat is deleted or a lookup is stopped

## Goal
Two ways a chat loses its mark. A branch takes it from its first chat, so deleting that chat removes it. And when the Owner stops an answer during a lookup, no tool turn is stored, while its searches and sources stand under the answer.

Everything is finished. Do the three steps exactly, run the checks, and stop.

## Step 1
Run this script once, from the repo's folder:

```python
from pathlib import Path

folder = Path("src/aiplatform/pipeline_engine")
proof = "../../../tests/aiplatform/test_ad5at_outside_proof.py"


def swap(name: str, old: str, new: str) -> None:
    path = folder / name
    text = path.read_text()
    assert text.count(old) == 1, (name, old)
    path.write_text(text.replace(old, new))


swap(
    "tools.py",
    '        "chats.search",\n    }',
    '        "chats.search",\n        BRANCH_MARK,\n    }',
)
swap(
    "tools.py",
    "OUTSIDE_TOOLS = frozenset(",
    '''BRANCH_MARK = "branch.outside"
"""The name of the empty tool turn a branch gets when its chat had read outside text. No tool has
it. The mark must stay when the first chat is deleted for good."""
OUTSIDE_TOOLS = frozenset(''',
)
swap(
    "lead_loop.py",
    """            if not stream.cancel.is_set():  # a stopped answer's result would look like the next's
                self.store.add_turn(session, reply.parent_id, "tool", text, tool=answer.tool)
""",
    """            if not stream.cancel.is_set():  # a stopped answer's result would look like the next's
                self.store.add_turn(session, reply.parent_id, "tool", text, tool=answer.tool)
            elif answer.tool in OUTSIDE_TOOLS:  # its searches stand under the reply: keep the mark
                self.store.add_turn(session, reply.parent_id, "tool", "", tool=answer.tool)
""",
)
swap("lead_loop.py", "self._read_outside(thread)", "self.read_outside(thread)")
swap("lead_loop.py", "def _read_outside(", "def read_outside(")
swap(
    "endpoints.py",
    """        parent = None
        for turn in path[-CARRIED_TURNS:]:
""",
    """        if self.loop.read_outside(source):
            self.store.add_turn(session, None, "tool", "", tool=BRANCH_MARK)
        parent = None
        for turn in path[-CARRIED_TURNS:]:
""",
)
swap("endpoints.py", "tools import LEADS\n", "tools import BRANCH_MARK, LEADS\n")
swap(proof, "store.turns(third))", 'store.turns(third) if t.author != "tool")')
swap(
    proof,
    '    assert mail | {"web.lookup", "web.research", "browser.task", "chats.search"} == OUTSIDE_TOOLS',
    '    names = {"web.lookup", "web.research", "browser.task", "chats.search", "branch.outside"}\n'
    "    assert mail | names == OUTSIDE_TOOLS",
)
```

## Step 2
Create `tests/aiplatform/test_ad5ct_mark_gaps.py` with exactly this text:

```python
"""The outside mark survives a deleted first chat and a lookup the Owner stopped."""

import importlib
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from aiplatform.pipeline_engine.model import ModelReply, StandInModel
from aiplatform.pipeline_engine.tools import BRANCH_MARK, LEAD_TOOLS, OUTSIDE_TOOLS

sys.path.insert(0, str(Path(__file__).resolve().parent))
base: Any = importlib.import_module("test_ad5a_outside_mark")


class Calls(StandInModel):
    """A model that calls the given tools in order and then answers."""

    def __init__(self, *tools: str) -> None:
        """Keep the tools to call."""
        super().__init__()
        self.todo = list(tools)

    def reply(self, prompt: Any, stream: Any = None) -> ModelReply:
        """The next call, or the answer."""
        del prompt, stream
        return ModelReply("", tool=self.todo.pop(0)) if self.todo else ModelReply("Done.")


@pytest.fixture
def desk(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """An engine whose work.status records what it is told; web.research can be stopped."""
    engine = base._engine()
    seen: list[dict[str, str]] = []
    made = SimpleNamespace(engine=engine, seen=seen, stop=False)

    def web(who: Any, _args: dict[str, Any]) -> dict[str, Any]:
        if made.stop:
            engine.loop.halt(who.extra["thread"])
        return {"page": "made-up words"}

    def status(who: Any, _args: dict[str, Any]) -> dict[str, Any]:
        seen.append(dict(who.extra))
        return {}

    engine.tools.handlers["web.research"] = web
    engine.tools.handlers["work.status"] = status
    monkeypatch.setattr(
        "aiplatform.pipeline_engine.tools.LEAD_TOOLS", LEAD_TOOLS | {"web.research"}
    )
    return made


def _say(desk: SimpleNamespace, tools: list[str], thread: str | None = None) -> str:
    """One message whose answer calls ``tools``; returns the chat."""
    desk.engine.loop.model = Calls(*tools)
    return str(base._chat(desk.engine, "Made-up question", thread))


def _branch(desk: SimpleNamespace, thread: str) -> str:
    """Branch a chat at its newest answer."""
    lead = [t for t in desk.engine.store.turns(thread) if t.author == "lead"][-1]
    request = {"op": "chat.branch", "lead": "spark", "thread": thread, "turn": lead.id}
    answer = desk.engine.endpoints.handle(base.UID, request)
    assert answer["ok"], answer
    return str(answer["thread_id"])


def _forget_parent(desk: SimpleNamespace, thread: str) -> None:
    """What deleting the first chat for good does to its branch."""
    with desk.engine.store.lock:
        desk.engine.store.conn.execute(
            "UPDATE threads SET parent_thread = NULL WHERE id = ?", (thread,)
        )


def test_the_mark_outlives_the_first_chat(desk: SimpleNamespace) -> None:
    """A branch of a branch keeps the mark when the chats before it are gone."""
    second = _branch(desk, _say(desk, ["web.research"]))
    _forget_parent(desk, second)
    third = _branch(desk, second)
    _forget_parent(desk, third)
    _say(desk, ["work.status"], third)
    assert desk.seen[-1]["outside"] == "chat"


def test_a_clean_branch_gets_no_mark(desk: SimpleNamespace) -> None:
    """Only a chat that read outside text marks its branch."""
    branch = _branch(desk, _say(desk, []))
    assert all(t.author != "tool" for t in desk.engine.store.turns(branch))


def test_the_mark_is_not_shown(desk: SimpleNamespace) -> None:
    """The Owner sees the same messages and steps in a branch as without the mark."""
    branch = _branch(desk, _say(desk, ["web.research"]))
    turns = base._turns(desk.engine, branch)
    assert [t["author"] for t in turns] == ["owner", "lead"]
    assert BRANCH_MARK not in str(turns)


def test_a_stopped_lookup_leaves_the_mark(desk: SimpleNamespace) -> None:
    """Its searches stand under the stopped answer, so the chat has read outside text."""
    desk.stop = True
    thread = _say(desk, ["web.research"])
    tools = [t for t in desk.engine.store.turns(thread) if t.author == "tool"]
    assert [(t.tool, t.text) for t in tools] == [("web.research", "")]
    _say(desk, ["work.status"], thread)
    assert desk.seen[-1]["outside"] == "chat"


def test_reply_is_the_answer_being_written(desk: SimpleNamespace) -> None:
    """Not the Owner's message it answers."""
    thread = _say(desk, ["work.status"])
    lead = [t.id for t in desk.engine.store.turns(thread) if t.author == "lead"]
    assert [desk.seen[-1]["reply"]] == lead


def test_no_tool_has_the_name_of_the_mark() -> None:
    """A model can't call it, and it counts as outside text."""
    assert BRANCH_MARK in OUTSIDE_TOOLS
    assert BRANCH_MARK not in LEAD_TOOLS
```

## Step 3
Create `docs/changes/outside-mark-gaps.md` with exactly this text:

```markdown
# The outside mark lasts

A branch of a chat that read the web, mail or an older chat keeps its mark when the first chat is
deleted for good, and so does a chat whose lookup the Owner stopped.
```

## Boundaries
Only the listed paths. Change nothing else in them.

## Done when
All checks pass.
