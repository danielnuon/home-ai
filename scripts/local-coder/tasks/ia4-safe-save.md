---
id: ia4-safe-save
kind: fix
risk: R2
priority: 20
steps: 20
minutes: 20
data_class: public
depends_on: []
allowed_paths:
  - src/aiplatform/jobs/idea_sessions.py
  - src/control_center/backends/ideas.py
  - tests/control_center/test_ia4_safe_save.py
checks:
  - python -m pytest -q tests/control_center/test_ia4_safe_save.py tests/control_center/test_ia1_session_ideas.py tests/control_center/test_live_ideas.py tests/aiplatform/test_is4_answer.py tests/aiplatform/test_is8_revise.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/jobs/idea_sessions.py src/control_center/backends/ideas.py tests/control_center/test_ia4_safe_save.py
  - ruff format --check src/aiplatform/jobs/idea_sessions.py src/control_center/backends/ideas.py tests/control_center/test_ia4_safe_save.py
  - mypy --follow-imports=silent src/aiplatform/jobs/idea_sessions.py src/control_center/backends/ideas.py
  - pydoclint src/aiplatform/jobs/idea_sessions.py src/control_center/backends/ideas.py
---
# Idea chat: store in one step, and say so when a file is damaged

## Goal
An idea chat's file is written in place with the usual mode, so a crash half way leaves a broken file that then shows an error page. The work below is finished and tested: apply it exactly and change nothing else. Never write a file named in the script as a whole.

## Step 1
Save this as /tmp/edit.py and run `python3 /tmp/edit.py` once from the repository's top folder. It prints nothing.
```python
"""Apply the finished edit once."""

import re
from pathlib import Path

path = Path("src/aiplatform/jobs/idea_sessions.py")
text = path.read_text()
text, count = re.subn(
    r"        self\._store\.mkdir\(parents=True, exist_ok=True\)\n"
    r"        path = self\._store / f\"[^\n]*\n"
    r"        path\.write_text\(to_json\((\w+)\), encoding=\"utf-8\"\)\n",
    r"        self._write(\1)\n",
    text,
)
assert count == 4, count
old = "    def recent(self, limit: int)"
assert text.count(old) == 1
new = '''    def _write(self, session: IdeaSession) -> None:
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

'''
text = text.replace(old, new + old)
text = text.replace(
    "import hashlib\nimport json\nimport re\n",
    "import contextlib\nimport hashlib\nimport json\nimport os\nimport re\nimport tempfile\n",
)
path.write_text(text)

path = Path("src/control_center/backends/ideas.py")
text = path.read_text()
assert "self._sessions.get(idea_id)" in text
text = text.replace("self._sessions.get(idea_id)", "self._stored(idea_id)")
old = "    def recent(self) -> IdeaList:"
assert text.count(old) == 1
new = '''    def _stored(self, idea_id: str) -> IdeaSession:
        """The stored session; a damaged file is a plain message, not a crash.

        Args:
            idea_id: The conversation.

        Returns:
            The session.

        Raises:
            ConflictError: The file can't be read.
        """
        try:
            return self._sessions.get(idea_id)
        except (OSError, ValueError):
            raise ConflictError("This idea's file is damaged and can't be opened.") from None

'''
path.write_text(text.replace(old, new + old))
```

## Step 2
Save this as tests/control_center/test_ia4_safe_save.py:
```python
"""Idea chats are stored in one step and privately; a damaged file is a plain message."""

import os
import stat
from datetime import UTC, datetime
from pathlib import Path

import pytest

from aiplatform.jobs.idea_sessions import IdeaSessions
from control_center.backends.errors import ConflictError
from control_center.backends.ideas import SessionIdeas

QUESTION = "1. Who is it for?"
NEXT = "1. How often?"
FRAME = (
    "PROBLEM: Plants die.\nASSUMPTION: People forget. | TEST: Ask five.\nRECOMMENDATION: Try it."
)


def _sessions(store: Path, *replies: str) -> IdeaSessions:
    """Sessions whose planner gives the replies in order."""
    left = list(replies)
    return IdeaSessions(
        store,
        lambda _messages: left.pop(0),
        lambda name, _text: f"ideas/{name}",
        lambda _id, _text: "sent",
        lambda: datetime(2026, 1, 2, tzinfo=UTC),
    )


def test_every_state_is_stored_privately_with_nothing_left_over(tmp_path: Path) -> None:
    """After each step the folder holds the one file, readable by this account only."""
    store = tmp_path / "ideas"
    sessions = _sessions(store, QUESTION, NEXT, FRAME)
    made = sessions.start("Water my plants")
    steps = [
        lambda: sessions.answer(made.id, "For me"),
        lambda: sessions.frame(made.id),
        lambda: sessions.confirm(made.id),
    ]
    assert stat.S_IMODE(store.stat().st_mode) == 0o700
    for step in [lambda: made, *steps]:
        stored = step()
        assert [p.name for p in store.iterdir()] == [f"{made.id}.json"]
        assert stat.S_IMODE((store / f"{made.id}.json").stat().st_mode) == 0o600
        assert sessions.get(made.id) == stored


def test_a_failed_write_keeps_the_old_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """When the disk refuses, the conversation is as it was and no half file stays."""
    sessions = _sessions(tmp_path, QUESTION, NEXT)
    made = sessions.start("Water my plants")

    def full(_fd: int) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(os, "fsync", full)
    with pytest.raises(OSError, match="disk full"):
        sessions.answer(made.id, "For me")
    assert sessions.get(made.id) == made
    assert [p.name for p in tmp_path.iterdir()] == [f"{made.id}.json"]


@pytest.mark.parametrize("damage", [b"", b"{", b"[]", b"\xff\xfe"])
def test_a_damaged_file_is_a_plain_message(tmp_path: Path, damage: bytes) -> None:
    """Opening it and changing it both say so, and the message holds nothing of the file."""
    sessions = _sessions(tmp_path, QUESTION)
    made = sessions.start("Water my plants")
    (tmp_path / f"{made.id}.json").write_bytes(damage)
    ideas = SessionIdeas(sessions)
    calls = [
        lambda: ideas.get(made.id),
        lambda: ideas.answer(made.id, "For me"),
        lambda: ideas.frame(made.id),
        lambda: ideas.revise(made.id, "Shorter"),
        lambda: ideas.confirm(made.id),
    ]
    for call in calls:
        with pytest.raises(ConflictError, match="damaged"):
            call()
```

## Tests
The file of step 2 is the test. Run the checks.

## Read only these
- `grep -n "def _write" -A22 src/aiplatform/jobs/idea_sessions.py`

## Boundaries
Only the listed paths. Never edit a pin test. No network, no new packages, only made-up values.

## Done when
All checks pass.
