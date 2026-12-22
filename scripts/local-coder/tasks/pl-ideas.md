---
id: pl-ideas
kind: docs
priority: 8
steps: 90
minutes: 60
data_class: public
allowed_paths:
  - scripts/local-coder/tasks/drafts/ideas/
  - src/aiplatform/jobs/idea_chat.py
checks:
  - ls scripts/local-coder/tasks/drafts/ideas/*.md
  - python -c "import glob, sys; sys.path.insert(0, 'scripts/local-coder'); import task_queue; [task_queue.parse_front(open(f).read())['allowed_paths'] for f in glob.glob('scripts/local-coder/tasks/drafts/ideas/*.md')]"
  - python -c "import aiplatform.jobs.idea_chat"
  - ruff check src/aiplatform/jobs/idea_chat.py
  - ruff format --check src/aiplatform/jobs/idea_chat.py
---
# Plan: from a loose idea to a factory request (spec v2 §14 ideation, first iteration)

## Goal
You are the factory's planner. Create the new folder `scripts/local-coder/tasks/drafts/ideas/`
and the new file `src/aiplatform/jobs/idea_chat.py`. Turn the brief below into (1) that
interface stub, with full docstrings and `_not_written("<task id>")` bodies, and (2) 4 to 6 task
specs in `scripts/local-coder/tasks/drafts/ideas/<task-id>.md` that a coding agent with a 32k
context can each finish alone. A reviewer checks your drafts before they are queued. Be precise
rather than long. Do not write any function bodies, and do not edit any other file.

## Brief
The Owner writes a loose idea in Brain. The planner persona asks at most 3 clarifying questions
per round, for at most 3 rounds. The Owner may answer, or say "frame it" at any time. The idea
is then framed with the existing `aiplatform.jobs.idea_frame.framing_messages` and
`frame_draft` (queued tasks ii1 and ii2). It is saved as an internal vault note
`type: idea` through the aivault client (never by opening vault files), and shown to the Owner.
The Owner confirms it, which writes a factory request `queue/work/<wi>/request.md`
(spec v2 §9.3.1 step 1), or keeps editing.

Stub these in `src/aiplatform/jobs/idea_chat.py`:
- `MAX_QUESTIONS = 3` and `MAX_ROUNDS = 3`.
- A dataclass `IdeaTurn(role: str, text: str)`.
- `question_messages(idea_text: str, turns: Sequence[IdeaTurn]) -> list[dict[str, str]]`. It
  builds the system and user messages that ask for at most MAX_QUESTIONS numbered questions. The
  idea and the answers are passed as untrusted JSON data, and tools and promotion are forbidden.
- `parse_questions(reply: str) -> list[str]`. It returns at most MAX_QUESTIONS numbered lines,
  and raises ValueError when there are none.
- `wants_frame(text: str) -> bool`. It is true for "frame it" (any case or spacing).
- `request_text(framed: str, idea_id: str) -> str`. It renders `request.md`: a heading, the
  idea id and the framed text. It raises ValueError on a blank field.
Write one spec per function above, each with its own new test file. Then write one spec for the
Brain part, under a `brain/` prefix id. It adds the idea conversation to the existing Jobs
"New work" flow against routes that exist: read `ls src/control_center/backends` and
`grep -n "new.work\|new_work\|ideas" -ri src/control_center/*.py | head` first. Give that spec
`risk: R2` because it writes a request.

## Read only these
- `cat scripts/local-coder/tasks/ii1-idea-questions.md` (a model task spec: copy its layout and front matter keys).
- A model interface stub: `grep -rln "_not_written" src/aiplatform | head -3`, then `sed -n '1,60p'` of the first file it lists.
- `sed -n '/^| \*\*Ideation/p' docs/spec/build-spec-v2.md` and `sed -n '/^| 1 | \*\*Request/p' docs/spec/build-spec-v2.md`.

## Rules for the specs you write
- One function, or about 10 tests, per spec. Ids are lowercase and use the prefix `ic`. Chain
  specs with `depends_on: [ii2-idea-draft]` when they use idea_frame, and add
  `depends_on` between specs that edit the same file.
- Front matter keys exactly as the model. `allowed_paths` lists the stub file and the new test
  file only. `checks` run that test file, `tests/aiplatform/test_pivot_contracts.py`, and ruff
  check plus format on both files.
- Every test is concrete, with exact inputs and expected outputs. No network. Use made-up values only.

## Done when
Every command under `checks` passes.
