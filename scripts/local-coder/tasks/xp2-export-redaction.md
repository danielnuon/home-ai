---
id: xp2-export-redaction
kind: feature
risk: R2
priority: 4
steps: 110
minutes: 65
data_class: public
depends_on: [xp1b-redact]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_xp2_export_redaction.py
  - tests/aiplatform/test_local_queue_metrics.py
  - tests/aiplatform/test_local_queue_split.py
  - tests/control_center/test_local_queue.py
checks:
  - python -m pytest -q tests/aiplatform/test_xp2_export_redaction.py tests/aiplatform/test_local_queue.py tests/aiplatform/test_local_queue_metrics.py tests/aiplatform/test_local_queue_split.py tests/control_center/test_local_queue.py tests/aiplatform/test_local_queue_timeline.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_xp2_export_redaction.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_xp2_export_redaction.py
  - mypy --follow-imports=silent scripts/local-coder/task_queue.py
---
# Queue export: leave private jobs' words out of queue.json

## Goal
`export_view` in scripts/local-coder/task_queue.py writes Brain's `queue.json`. A restricted or unknown-class job's id, title, notes, waiting reason and branch go into the file today; Brain only hides them on screen. Make the export itself leave them out, using scripts/local-coder/export_privacy.py (already written: `is_private`, `private_ids`, `load_salt`, `neutral_id`, `export_id`, `private_words`, `redact`, `redact_lines`, `PRIVATE_TITLE`). Add `import export_privacy` next to `import run_export`. This handles private data: an independent reviewer reads every line. Change only `new_task`, `export_view`, `export_task`, `recent_events`, `review_lists`, `share_timeline` and `Queue.write_status`'s export block. Note: `internal` jobs now count as private too, so Brain shows less than the spec allows; that is the safe side.

1. `new_task(task_id, meta, old)`: add `"was_private": bool(old and old.get("was_private")) or meta.get("data_class") != "public"`. It follows the spec's own value, not the stored default: a spec with no `data_class` (or front matter that could not be read, so `meta` is empty) is private, even though `data_class` is still stored as `public` for the code-job rules. A job once queued as private stays private when re-queued as public.
2. `export_view(q, tasks, by_id, counts)`: first `salt = export_privacy.load_salt(q.root)`, `private = export_privacy.private_ids(tasks)` and `words = export_privacy.private_words(tasks, private, salt)`. Pass `by_id`, `private`, `salt` and `words` on as keyword arguments. Let `load_salt`'s `OSError` propagate.
3. `Queue.write_status`: when the export raises, log it as today AND remove the old file: `(self.export_dir / "queue.json").unlink(missing_ok=True)` inside its own `try`/`except OSError`. Brain then shows no report instead of an old one with private words.
4. `export_task(task, by_id, q, *, private, salt, words)`: run every free-text field through `export_privacy.redact(raw, words)` BEFORE `clean`/`clean_note` (title, waiting, note, last_attempt.note), and map every id in `depends_on` and `replaced_by` with `export_privacy.export_id(d, by_id, private, salt)`. When `task["id"] in private`: `id` is `export_privacy.export_id(task["id"], by_id, private, salt)`, `title` is `export_privacy.PRIVATE_TITLE`, `persona` None, `waiting` `"Waiting"` when there is a reason (else None), `branch` None, `note` `""`, `last_attempt.note` `""`, `last_attempt.exit_status` None, and `data_class` `"restricted"` (a job private by dependency, history or replacement must not say public, or Brain asks for a timeline that is not there). Every other field (state, job, counts, times, attempts) stays.
5. `recent_events(path, count, *, by_id, private, salt, words)`: each event's id becomes `export_id(raw_id, by_id, private, salt)`; when the raw id is private or has no task record, the note is `""`; otherwise it is `clean_note(redact(raw_note, words))`.
6. `share_timeline(q, task, trail, *, running)`: return without exporting when `task["id"] in export_privacy.private_ids(q.tasks())` (Brain's timelines and its Decisions page would otherwise show the real id of a job that is private by dependency, history or class, internal included). Keep the existing best-effort `try`/`except`.
7. `review_lists(root, *, words)`: each list's `name` is `clean(redact(path.stem, words), 64)` and its text is `clean(redact_lines(text, words), EXPORT_REVIEW_CAP)`.

Update the existing callers of `export_task` and `review_lists` in tests/aiplatform/test_local_queue_metrics.py, tests/aiplatform/test_local_queue_split.py and tests/control_center/test_local_queue.py to pass the new keyword arguments (build them with `export_privacy.private_ids`, `load_salt(q.root)` and `private_words`). Also, because jobs without `data_class: public` are now private in the export, make these existing tests use public specs (add `data_class: public` to the specs they queue) so they still test what they were written for: `test_job_persona_and_class_reach_the_export`, `test_export_carries_the_link`, `test_queue_export_round_trips_and_leaks_nothing_else` and `test_export_cuts_paths_and_agent_output`; and in `test_unknown_job_or_class_is_marked_unknown` expect `"restricted"` as the exported class. Change nothing else in those files.

Create tests/aiplatform/test_xp2_export_redaction.py. Import the module as tests/aiplatform/test_local_queue.py does (read its first 60 lines to see how it builds a `Queue` in `tmp_path` and writes task files and events). Use made-up words that never occur elsewhere. Build: a restricted task `"zq-private-7"` titled `"Zebra quartz ledger review"` whose note is `"failed on zebra quartz secret"` and last history note `"zebra quartz attempt"`; a restricted task `"zq-bare-2"` with no heading (title equal to its id); a public task `"pub-2"` that depends on `"zq-private-7"`; a public task `"pub-3"` that depends on `"zq-unqueued-9"` (no record); a public task `"pub-4"` with no private links whose note is `"ordinary note"`; events for each, including note `"pid 5 on refs/heads/local/zq-private-7"` and an event for `"zq-gone-5"` (no record) with note `"zq-gone-5 secret"`; a file `REVIEW-zq-private-7.md` whose lines mention `"zq-private-7"`, `"ZEBRA QUARTZ LEDGER REVIEW"` and one harmless line; and an old `queue.json` in the export folder containing `"zq-private-7"`. Tests:
- The whole `json.dumps(export_view(...))` contains none of (lowercased) `"zq-private-7"`, `"zq-bare-2"`, `"zq-unqueued-9"`, `"zq-gone-5"`, `"zebra quartz"`. Write this test first.
- `zq-private-7`'s entry has id `export_privacy.neutral_id("zq-private-7", salt)` (salt read from `q.root / ".export-salt"`), title `"Private task"`, empty notes, no branch, no persona, no exit status, and its real state and data class. `zq-bare-2`'s id is its own neutral id, not `"Private task"`.
- `pub-2` and `pub-3` are private too (they depend on a private and an unknown job): their titles are `"Private task"`. `pub-4` keeps its id, title and `"ordinary note"`.
- The review list keeps only the harmless line, and its name has no private id.
- Re-queueing `zq-private-7` as `data_class: public` (call `new_task` with the old record) keeps `was_private` true, and the export still hides it.
- The neutral ids are the same across two `export_view` calls.
- Every private entry (zq-private-7, zq-bare-2, pub-2, pub-3) exports `data_class` `"restricted"`; pub-4 exports `"public"`.
- A public task `"zq-private-7-docs"` that a private task's `replaced_by` names is exported as private.
- A spec with no `data_class` line given to `new_task` gives `was_private` true, and the job is exported as private.
- `share_timeline` for pub-2 (private by dependency) does not call `run_export.export_run` (monkeypatch it to record calls); for pub-4 it does.
- When `load_salt` raises OSError (monkeypatch `export_privacy.load_salt`), `write_status` with the export folder removes the old `queue.json`, does not raise, and logs the failure.

## Read only these
- `sed -n 70,80p scripts/local-coder/task_queue.py`
- `sed -n '/^def new_task(/,/^def render_status(/p' scripts/local-coder/task_queue.py`
- `sed -n '/^def clean(/,/^def read_plain(/p' scripts/local-coder/task_queue.py`
- `sed -n '/^def review_lists(/,/^def export_status(/p' scripts/local-coder/task_queue.py`
- `sed -n '/    def write_status(/,+18p' scripts/local-coder/task_queue.py`
- `grep -n "^def \|^[A-Z_]* =" scripts/local-coder/export_privacy.py`
- `sed -n 1,60p tests/aiplatform/test_local_queue.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass, and no private word from the test data appears anywhere in the exported JSON.
