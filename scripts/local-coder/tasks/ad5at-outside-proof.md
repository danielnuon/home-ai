---
id: ad5at-outside-proof
kind: feature
risk: R1
priority: 1
steps: 20
minutes: 20
data_class: public
depends_on: [ad5a-outside-mark]
allowed_paths:
  - src/aiplatform/pipeline_engine/tools.py
  - tests/aiplatform/test_ad5at_outside_proof.py
  - docs/changes/outside-mark.md
checks:
  - python -m pytest -q tests/aiplatform/test_ad5at_outside_proof.py tests/aiplatform/test_ad5a_outside_mark.py tests/aiplatform/test_front_door.py
  - ruff check src/aiplatform/pipeline_engine/tools.py tests/aiplatform/test_ad5at_outside_proof.py
  - ruff format --check src/aiplatform/pipeline_engine/tools.py tests/aiplatform/test_ad5at_outside_proof.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/tools.py tests/aiplatform/test_ad5at_outside_proof.py
  - pydoclint src/aiplatform/pipeline_engine/tools.py
---
# Prove that the outside mark follows a chat everywhere

## Goal
The review of ad5a found the code right and three tests missing: its branch test never branches, its circle test never makes a circle, and no test rewrites an answer. A chat search must count as an outside source too, because an older chat may repeat what a web page said.

Everything is finished. Do the three steps exactly, run the checks, and stop.

## Step 1
Run this script:

```python
from pathlib import Path

path = Path("src/aiplatform/pipeline_engine/tools.py")
text = path.read_text()
old = '''        "mail.search",
    }
)
"""Tools whose results come from outside; what they return must never start build work."""'''
new = '''        "mail.search",
        "chats.search",
    }
)
"""Tools whose results come from outside; what they return must never start build work.
A chat search counts too: an older chat may repeat what a web page said."""'''
assert text.count(old) == 1
path.write_text(text.replace(old, new))
```

## Step 2
Create `tests/aiplatform/test_ad5at_outside_proof.py` with exactly this text:

```python
"""The outside mark follows a chat into its branches, its rewritten answers and its parents."""

import importlib
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from aiplatform.pipeline_engine.tools import LEAD_TOOLS, OUTSIDE_TOOLS

sys.path.insert(0, str(Path(__file__).resolve().parent))
base: Any = importlib.import_module("test_ad5a_outside_mark")
UID = base.UID


@pytest.fixture
def desk(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """An engine whose two made-up tools record what they are told about outside text."""
    seen: list[tuple[str, str]] = []
    engine = base._engine()

    def handler(name: str) -> Any:
        def run(who: Any, _args: dict[str, Any]) -> dict[str, Any]:
            seen.append((name, who.extra["outside"]))
            return {"note": "made up"}

        return run

    for name in ("web.research", "work.status"):
        engine.tools.handlers[name] = handler(name)
    monkeypatch.setattr(
        "aiplatform.pipeline_engine.tools.LEAD_TOOLS", LEAD_TOOLS | {"web.research"}
    )

    def say(tools: list[str], thread: str | None = None) -> str:
        engine.loop.model = base.ScriptedModel([*tools, None])
        return str(base._chat(engine, "Made-up question", thread))

    return SimpleNamespace(engine=engine, seen=seen, say=say)


def _ask(desk: SimpleNamespace, op: str, thread: str, **more: str) -> str:
    """One Brain request about a chat; returns the chat it ends in."""
    request = {"op": op, "lead": "spark", "thread": thread, **more}
    answer = desk.engine.endpoints.handle(UID, request)
    assert answer["ok"], answer
    base._wait_idle(desk.engine, answer["thread_id"])
    return str(answer["thread_id"])


def _reply(desk: SimpleNamespace, thread: str) -> str:
    """The id of the newest answer on show."""
    turns = base._turns(desk.engine, thread)
    return str([turn["id"] for turn in turns if turn["author"] == "lead"][-1])


def test_a_branch_of_a_branch_keeps_the_mark(desk: SimpleNamespace) -> None:
    """A branch copies the words but not the tool turns, so the mark comes from its parents."""
    first = desk.say(["web.research"])
    second = _ask(desk, "chat.branch", first, turn=_reply(desk, first))
    third = _ask(desk, "chat.branch", second, turn=_reply(desk, second))
    assert len({first, second, third}) == 3
    assert all(t.tool is None for t in desk.engine.store.turns(third))
    desk.say(["work.status"], third)
    assert desk.seen[-1] == ("work.status", "chat")


def test_a_branch_of_a_clean_chat_is_clean(desk: SimpleNamespace) -> None:
    """Having a parent is not a mark by itself."""
    first = desk.say([])
    second = _ask(desk, "chat.branch", first, turn=_reply(desk, first))
    desk.say(["work.status"], second)
    assert desk.seen == [("work.status", "")]


def test_a_rewritten_answer_keeps_the_mark(desk: SimpleNamespace) -> None:
    """The outside answer is off the branch on show, and the chat has still read it."""
    thread = desk.say(["web.research"])
    desk.engine.loop.model = base.ScriptedModel(["work.status", None])
    _ask(desk, "chat.regenerate", thread, turn=_reply(desk, thread))
    assert desk.seen[-1] == ("work.status", "chat")


def test_two_parents_in_a_circle_end(desk: SimpleNamespace) -> None:
    """Chats that name each other as parent are each read once."""
    one, two = desk.say([]), desk.say([])
    store = desk.engine.store
    with store.lock:
        store.conn.execute("UPDATE threads SET parent_thread = ? WHERE id = ?", (two, one))
        store.conn.execute("UPDATE threads SET parent_thread = ? WHERE id = ?", (one, two))
    desk.say(["work.status"], one)
    assert desk.seen == [("work.status", "")]


def test_every_outside_source_is_named() -> None:
    """A chat search counts: an older chat may repeat what a web page said."""
    mail = {"mail.read", "mail.search"}
    assert mail | {"web.lookup", "web.research", "browser.task", "chats.search"} == OUTSIDE_TOOLS
```

## Step 3
Create `docs/changes/outside-mark.md` with exactly this text:

```markdown
# Chats remember reading outside text

Each tool call in a chat now knows whether this answer, or the chat before it, has read something
from the web, mail or an older chat. The mark follows branches and rewritten answers. Nothing uses
it yet: Atlas's tool for proposing build work (ad5) will refuse to start from outside text.
```

## Boundaries
Only the listed paths. Change nothing else in them.

## Done when
All checks pass.
