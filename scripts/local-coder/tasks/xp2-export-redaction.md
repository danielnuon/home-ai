---
id: xp2-export-redaction
kind: feature
risk: R2
priority: 4
steps: 100
minutes: 60
data_class: public
depends_on: [xp1-private-ids]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_xp2_export_redaction.py
checks:
  - python -m pytest -q tests/aiplatform/test_xp2_export_redaction.py tests/aiplatform/test_local_queue.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_xp2_export_redaction.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_xp2_export_redaction.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue export: leave private jobs' words out of queue.json

## Goal
`export_view` in scripts/local-coder/task_queue.py writes Brain's `queue.json`. A restricted or unknown-class job's id, title, notes, waiting reason and branch go into the file today; Brain only hides them on screen. Make the export itself leave them out, using scripts/local-coder/export_privacy.py (already written: `is_private`, `load_salt`, `neutral_id`, `private_words`, `redact`). Add `import export_privacy` next to `import run_export`. This handles private data: an independent reviewer reads every line. Change only `export_view`, `export_task`, `recent_events`, `review_lists` and `Queue.write_status`'s export call.

1. `export_view(q, tasks, by_id, counts)`: first `salt = export_privacy.load_salt(q.root)` and `words = export_privacy.private_words(tasks, salt)`. Let `load_salt`'s `OSError` propagate: `write_status` already catches export errors; check that it logs the failure and writes no `queue.json` (fix it if it doesn't). Pass `words` to `export_task`, `recent_events` and `review_lists` as a new keyword argument `words`.
2. `export_task(task, by_id, q, *, words)`: apply `export_privacy.redact(raw_text, words)` to every free-text field BEFORE `clean`/`clean_note` (title, waiting, note, last_attempt.note), and map every id in `depends_on` and `replaced_by` through `words` (an id that is a key becomes its value). When `export_privacy.is_private(task)`: `id` is `words[task["id"]]`, `title` is `export_privacy.PRIVATE_TITLE`, `persona` is None, `waiting` is `"Waiting"` when there is a reason (else None), `branch` is None, `note` is `""`, and `last_attempt.note` is `""`. Every other field (state, job, data_class, counts, times, attempts) stays as today.
3. `recent_events(path, count, *, words)`: an event whose `id` is a key in `words` gets that value as its id and an empty note; every other event's note is `clean_note(redact(raw_note, words))`.
4. `review_lists(root, *, words)`: each list's text is `clean(redact(text, words), EXPORT_REVIEW_CAP)`.

Create tests/aiplatform/test_xp2_export_redaction.py. Import the module as tests/aiplatform/test_local_queue.py does (read its first 60 lines to see how it builds a `Queue` in `tmp_path` and writes task files and events). Use made-up words that never occur elsewhere: a restricted task `"zq-private-7"` titled `"Zebra quartz ledger review"` whose note is `"failed on zebra quartz secret"` and whose history's last note is `"zebra quartz attempt"`; a public task `"pub-2"` that `depends_on: ["zq-private-7"]`, is pending (so it has a waiting reason naming its dependency), and whose note mentions `"zq-private-7"`; events for both (including `"pid 5 on refs/heads/local/zq-private-7"` as a note); and a `REVIEW-x.md` file that mentions `"zq-private-7"` and the private title. Tests:
- The whole `json.dumps(export_view(...))` contains none of `"zq-private-7"`, `"Zebra quartz"`, `"zebra quartz"`. This is the main test: write it first.
- The private task's entry has the neutral id (`export_privacy.neutral_id("zq-private-7", salt)` with the salt from `q.root / ".export-salt"`), title `"Private task"`, empty notes, no branch, no persona, and its real state and data class.
- `pub-2`'s `depends_on` holds the neutral id, and its waiting text and note show the neutral id where the real one was.
- The neutral id is the same across two `export_view` calls.
- An unknown data class (`"secretish"`) is treated as private too.
- A task with no `data_class` key is public and keeps its words.
- When `load_salt` raises OSError (monkeypatch it), `write_status` with an export folder writes no `queue.json` and does not raise.

## Read only these
- `sed -n 70,80p scripts/local-coder/task_queue.py`
- `sed -n '/^def clean(/,/^def read_plain(/p' scripts/local-coder/task_queue.py`
- `sed -n '/^def review_lists(/,/^def export_status(/p' scripts/local-coder/task_queue.py`
- `sed -n '/    def write_status(/,+18p' scripts/local-coder/task_queue.py`
- `grep -n "^def \|^PRIVATE\|^[A-Z_]* =" scripts/local-coder/export_privacy.py`
- `sed -n 1,60p tests/aiplatform/test_local_queue.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass, and no private word from the test data appears anywhere in the exported JSON.
