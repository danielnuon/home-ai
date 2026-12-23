---
id: ct2-capture-specs
kind: feature
risk: R2
priority: 8
steps: 80
minutes: 50
data_class: public
allowed_paths:
  - scripts/local-coder/capture_triage.py
  - tests/aiplatform/test_ct2_capture_triage.py
checks:
  - python -m pytest -q tests/aiplatform/test_ct2_capture_triage.py
  - ruff check scripts/local-coder/capture_triage.py tests/aiplatform/test_ct2_capture_triage.py
  - ruff format --check scripts/local-coder/capture_triage.py tests/aiplatform/test_ct2_capture_triage.py
  - mypy --follow-imports=silent scripts/local-coder/capture_triage.py
  - pydoclint scripts/local-coder/capture_triage.py
---
# Queue: write the daily job that sorts captures

## Goal
Create the new file scripts/local-coder/capture_triage.py: once a day it puts one `triage` job per class in the queue's inbox for captures no earlier job has looked at. The job writes a draft note that proposes an area, a type and a next action for each. It never moves a note: the Owner files them. The module docstring says that. Standard library only, plus `shim` from the same folder.

Constants with docstrings: `STATE = "captures.json"` (in the queue's folder), `BATCH = 15` (most captures in one job), `KEEP = 2000` (names remembered per class), `CLASSES = ("public", "internal")`, `NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,120}\.md")`, `TIMEOUT_S = 60`.

1. `list_names() -> dict[str, list[str]] | None`: `subprocess.run([shim.PLATFORM_PY, "-I", "-m", "aiplatform.jobs.captures"], capture_output=True, text=True, timeout=TIMEOUT_S, env={"PATH": os.environ.get("PATH", "")})`. Returns the `names` of its one JSON line, or None when it can't run, times out, does not exit 0, or answers anything else than `{"ok": true, "names": {...}}`. Only names that fully match `NAME` are kept, for the two classes.
2. `spec_text(cls: str, names: list[str], day: str) -> str`: a job spec. Front matter lines in this order: `id: captures-<cls>-<day>`, `job: triage`, `persona: po-1-atlas`, `priority: 30`, `minutes: 15`, `data_class: <cls>`, `title: Sort new captures`. Then `# Sort new captures`, `## Instructions` with "These are quick notes the Owner saved. For each one, name the input's number, then propose an area, a note type and one next action, each on its own line.", and `## Inputs` with one line `- <cls>:captures/<name>` per name.
3. `run(root: Path, today: date, names: Callable[[], dict[str, list[str]] | None] = list_names) -> list[str]`: the ids written. State is `{"version": 1, "day": "YYYY-MM-DD", "seen": {"public": [...], "internal": [...]}}`; a missing, unreadable or odd state counts as empty. When `day` is today, return `[]` without asking for names. When `names()` is None, return `[]` and leave the state as it is, so the next pass tries again. For each class, the names not in `seen`, sorted (they start with a date, so oldest first), at most `BATCH`: when there are any, write the spec to `root/inbox/<id>.md` through a temporary file in `root` and `os.replace`, and add the names to `seen` (keep the newest `KEEP`, but never forget a name that is still in the folder). Then save the state the same way with today's day. `OSError` while writing a spec: that class's names are not added to `seen`.

## Tests
Create tests/aiplatform/test_ct2_capture_triage.py.
Load the module as tests/aiplatform/test_local_queue.py loads the queue. Use `tmp_path` with an `inbox` folder and a fake `names`.
- Two internal captures and none public: one spec, `captures-internal-<day>`, with both inputs in order; `aiplatform.jobs.__main__.parse_spec` reads it back with kind `triage`, that class and those inputs; `spec_check.problems` finds nothing.
- The same day again: `[]`, and `names` is not called. The next day with no new capture: no spec. The next day with one new: only that one.
- 20 captures: 15 today, the other 5 the next day.
- `names` gives None: no spec and no state file; the next call works.
- A state file with broken JSON, a list, or `seen` as text counts as empty and raises nothing.
- `list_names` with `subprocess.run` patched: a good answer; exit status 1; text that is not JSON; `ok` false; `TimeoutExpired`; `OSError`. All but the first give None. `restricted` names and `../x.md` in the answer are left out.
- With `KEEP` patched to 3 and 5 captures still in the folder, none is proposed twice.
- The inbox never holds a file that does not end in `.md`.

## Read only these
- `sed -n 1,60p scripts/local-coder/shim.py`
- `sed -n 1,33p tests/aiplatform/test_local_queue.py`
- `sed -n '/^def parse_spec/,/^    return JobSpec/p' src/aiplatform/jobs/__main__.py`

## Boundaries
Only the listed paths. Never edit a test_*contracts.py file, or a docstring or constant it pins. No network, no new packages, only made-up values. Never put a note's title, path or text, or a search query, in an error message or a log. This handles private notes: an independent reviewer reads every line.

## Done when
All checks pass.
