---
id: is9-last-answer
kind: feature
risk: R1
priority: 4
steps: 70
minutes: 45
data_class: public
depends_on: [is8-revise]
allowed_paths:
  - src/aiplatform/jobs/idea_sessions.py
  - tests/aiplatform/test_is4_answer.py
  - tests/aiplatform/test_is9_last_answer.py
checks:
  - python -m pytest -q tests/aiplatform/test_is9_last_answer.py tests/aiplatform/test_is4_answer.py tests/aiplatform/test_is5_frame.py tests/aiplatform/test_is7_recent.py tests/aiplatform/test_is8_revise.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/jobs/idea_sessions.py tests/aiplatform/test_is4_answer.py tests/aiplatform/test_is9_last_answer.py
  - ruff format --check src/aiplatform/jobs/idea_sessions.py tests/aiplatform/test_is4_answer.py tests/aiplatform/test_is9_last_answer.py
  - mypy --follow-imports=silent src/aiplatform/jobs/idea_sessions.py
  - pydoclint src/aiplatform/jobs/idea_sessions.py
---
# Idea chat sessions: keep the Owner's last answer

## Goal
A review of is3b to is8 found these faults in src/aiplatform/jobs/idea_sessions.py. Fix them there.
1. `IdeaSessions.answer` drops the last answer. When it hands over to framing, it calls `self.frame(session_id)`, which reads the stored session again, and that one doesn't hold the new owner turn. So the model frames the idea without the Owner's last answer, and the stored turns lack it too. In that branch, return `self._frame_session(...)` instead, with the messages of `frame_messages(session.idea, new_turns)` and `new_turns` as the turns to store. Nothing is saved when the model call or the parse raises.
2. `IdeaSessions.recent` promises ids of ASCII digits, but its `\d` also matches other digits and its `$` allows a line break at the end. Use `[0-9]` and `fullmatch`.
3. Every `read_text()` and `write_text(...)` of a session file names `encoding="utf-8"`.
4. `start` and `answer` have `try: ... except ValueError: raise` blocks, which do nothing. Remove the `try` and `except` lines and keep the call.
5. Delete `_not_written` and the `NoReturn` import; nothing uses them now.

## How to work
Make each edit with a small python3 replace script or `sed`. Never rewrite the whole file with `cat >`.

## Tests
In tests/aiplatform/test_is4_answer.py, `_FrameOverridingSessions` replaces `frame`, which `answer` no longer calls. Make it replace `_frame_session` instead, with the same parameters and the same marker as its result. Change nothing else in that file.

Create tests/aiplatform/test_is9_last_answer.py. Use made-up ideas, a clock that returns datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC), tmp_path for the store, an `ask` that pops canned replies and records the messages it got, and a `save_note` that returns "drafts/x.md". A good framing reply is "PROBLEM: p\nASSUMPTION: a | TEST: t\nRECOMMENDATION: r".
- Start, answer "first", answer "second", answer "third": the last call frames. "third" is in the second message of the last ask call. The returned session is "framed", its last turn is the owner's "third", and `get` returns an equal session.
- Start, then answer "frame it": the returned turns end with the owner turn "frame it".
- The framing reply is "nonsense": ValueError, the stored file is byte for byte as before, and answering "third" again with a good reply works and stores "third" once.
- `recent` skips a valid session file renamed so that one digit of its id is an Arabic-Indic digit ("\u0661"), and one whose name has a line break after ".json".
- An idea with "é" and an emoji: the stored file decodes as UTF-8 and `get` returns the same idea.

## Read only these
- `sed -n '/def recent/,/def revise/p' src/aiplatform/jobs/idea_sessions.py`
- `sed -n '/^import/,/^SESSION_VERSION/p' src/aiplatform/jobs/idea_sessions.py`
- `sed -n 1,60p tests/aiplatform/test_is4_answer.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_pivot_contracts.py, and never change a public docstring, signature or UPPERCASE constant. No network, no new packages, only made-up values.

## Done when
All checks pass.
