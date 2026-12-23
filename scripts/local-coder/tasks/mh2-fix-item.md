---
id: mh2-fix-item
kind: feature
risk: R2
priority: 7
steps: 70
minutes: 45
data_class: public
depends_on: [mh1-next-step]
allowed_paths:
  - scripts/local-coder/main_heal.py
  - tests/aiplatform/test_mh2_fix_item.py
checks:
  - python -m pytest -q tests/aiplatform/test_mh2_fix_item.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/main_heal.py tests/aiplatform/test_mh2_fix_item.py
  - ruff format --check scripts/local-coder/main_heal.py tests/aiplatform/test_mh2_fix_item.py
  - mypy --follow-imports=silent scripts/local-coder/main_heal.py
  - pydoclint scripts/local-coder/main_heal.py
---
# Heal main: the work item that fixes it

## Goal
Write the bodies of `fix_item` and `drop_item` in scripts/local-coder/main_heal.py, exactly as their docstrings say. Import `work_items` and `work_plan` inside the functions and use `work_items.store_answer`, `work_items.write_file` and `work_plan.requirements_text`; the digest is the sha256 hex of the bytes of the stored `work_items.SHOWN`. The temporary folder is made with `tempfile.mkdtemp(prefix=".heal-", dir=<queue>/work)` and removed with `shutil.rmtree` when anything fails. Delete only each function's `_ = ...` and `_not_written(...)` lines and, where present, the `# noqa: DOC502 ...` comment; keep `_not_written` for the other stubs.

## Tests
Create tests/aiplatform/test_mh2_fix_item.py.
Import the module as tests/aiplatform/test_factory_contracts.py does: copy its `LOCAL_CODER` and `sys.path.insert` lines, then `import main_heal`. Also import work_items and work_plan. Use tmp_path with a `work` folder.
- jobs ["test", "lint"]: True, and the folder heal-<12 digits> exists with `request.md`. `work_items.approved(folder)` is True. The text of `requirements.md` names both commands from `work_plan.CI_JOBS`, lint first.
- The stored requirements pass the real parser: `work_plan.parse_requirements(<text of requirements.json>, lambda _: True)` equals the stored object.
- `work_plan.decide(work_items.facts(folder, {}, True))[0]` is "ask_plan": the Owner isn't asked.
- A second call: True, and the folder is unchanged. After `cancelled.json` was added, and with a `state.json` that says "merged", "parked" or "cancelled": False. With "building": True. A file, and a dangling symbolic link, of that name: False.
- `work` missing: it is made. `work` a symbolic link to another folder: False, and nothing is written there.
- `work_items.store_answer` patched to raise OSError: the error comes out and `work` holds nothing, no temporary folder either.
- ValueError for a short `first`, an uppercase one, jobs [] and jobs ["motion"].
- `drop_item`: a plan with one slice stored with `store_answer`, and status.json rows shaped as `chain` reads them. The last task of the chain "done": True, nothing is written. The planner task `heal-<12>-plan` done and the build tasks in "review": False. With no plan yet, with another item's done task, and with no or a broken status.json it is False, and `work_plan.decide(work_items.facts(folder, {}, True))` is ("none", "cancelled"). No folder: False, and none is made.

## Read only these
- `sed -n '/^def fix_item(/,/^def read_case(/p' scripts/local-coder/main_heal.py`
- `sed -n '/^def write_file/,/^def items/p;/^def approved/,/^def task_states/p;/^def store_answer/,/^def next_specs/p' scripts/local-coder/work_items.py`
- `sed -n '/^def requirements_text(/,/^def planner_spec(/p' scripts/local-coder/work_plan.py`
- `sed -n 1,25p tests/aiplatform/test_factory_contracts.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and constants stay as they are. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
