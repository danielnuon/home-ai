---
id: ag15b-suggest-ids
kind: fix
risk: R2
priority: 70
steps: 25
minutes: 20
data_class: public
depends_on: [ag15-suggest-times]
allowed_paths:
  - scripts/local-coder/suggest_schedule.py
  - tests/aiplatform/test_ag15_suggest_times.py
checks:
  - python -m pytest -q tests/aiplatform/test_ag15_suggest_times.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/suggest_schedule.py tests/aiplatform/test_ag15_suggest_times.py
  - ruff format --check scripts/local-coder/suggest_schedule.py tests/aiplatform/test_ag15_suggest_times.py
  - mypy --follow-imports=silent scripts/local-coder/suggest_schedule.py
  - pydoclint scripts/local-coder/suggest_schedule.py
---
# Queue: a look for suggestions has its own kind of id

## Goal
Review finding on ag15: `due` makes ids that start with `atlas-`. That prefix is kept for work the Owner sent through Atlas (`PREFIX` in scripts/local-coder/directed.py), so every look would count as such work. The ids must start with `suggest-`.

There is no git in this sandbox. Make these edits in place; never rewrite a file.
1. In the body of `due`: `sed -i 's/id_ = f"atlas-/id_ = f"suggest-/' scripts/local-coder/suggest_schedule.py`. Change nothing else in that file. If the docstring of `due` still says `atlas-`, leave it: it is pinned, and main already has the new text.
2. In the tests: `sed -i 's/atlas-2026/suggest-2026/g; s/give_atlas_2026/give_suggest_2026/g; s/gives_atlas_2026/gives_suggest_2026/g' tests/aiplatform/test_ag15_suggest_times.py`. The persona `po-1-atlas` stays.

## Tests
Add one test at the end of tests/aiplatform/test_ag15_suggest_times.py, exactly this, with two blank lines before it:

```python
def test_a_look_is_not_work_sent_through_atlas(tmp_path: Path) -> None:
    """No id starts with the prefix that marks work the Owner sent through Atlas."""
    path = _DIR / "scripts" / "local-coder" / "directed.py"
    spec = importlib.util.spec_from_file_location("directed", path)
    assert spec is not None and spec.loader is not None
    directed = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(directed)
    root = _queue(tmp_path)
    ids = [ss.due(root, datetime(2026, 12, 23, hour, minute)) for hour, minute in ss.TIMES]
    assert ids == ["suggest-2026-12-23-0600", "suggest-2026-12-23-1230", "suggest-2026-12-23-1730"]
    assert not any(i.startswith(directed.PREFIX) for i in ids)
    assert sorted(p.stem for p in (root / "inbox").iterdir()) == ids
```

## Read only these
- `sed -n '/^def due/,$p' scripts/local-coder/suggest_schedule.py`
- `sed -n 1,45p tests/aiplatform/test_ag15_suggest_times.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are. This file is protected: an independent reviewer reads every line. No network, no new packages, only made-up values.

## Done when
Every check above passes in /work. Then submit.
