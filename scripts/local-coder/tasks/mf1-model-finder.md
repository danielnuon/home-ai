---
id: mf1-model-finder
kind: feature
risk: R1
priority: 40
steps: 60
minutes: 45
data_class: public
depends_on: []
allowed_paths:
  - src/control_center/backends/model_finder.py
  - tests/control_center/test_mf1_model_finder.py
checks:
  - python -m pytest -q tests/control_center/test_mf1_model_finder.py
  - ruff check src/control_center/backends/model_finder.py tests/control_center/test_mf1_model_finder.py
  - ruff format --check src/control_center/backends/model_finder.py tests/control_center/test_mf1_model_finder.py
  - mypy --follow-imports=silent src/control_center/backends/model_finder.py
  - pydoclint src/control_center/backends/model_finder.py
---
# Brain: read the last test run of other models

## Goal
Create src/control_center/backends/model_finder.py with `class FileFinder`, which follows the `Finder` protocol: it turns the selector's report file into `ModelFinder`. It only reads. Don't wire it: that comes in the review.

`__init__(self, path: Path, lock: ModelsLock)`, with `ModelsLock` from `aiplatform.inference.lock`.

`latest()`:
- Read the file with `read_export` from `control_center.backends.local_queue` and `json.loads`. A missing file gives `available=False` with `problem="No other models have been tested yet."`. Any other OSError, ValueError, KeyError, TypeError or AttributeError, also while reading the parts below, gives `available=False` with `problem="The last test run can't be read."`. In both cases `started` and `finished` are None, `complete` False, `tested` 0 and the lists empty.
- The report is `{"version": 1, "started", "finished", "complete", "measured": [[model, family, score], ...], "refused": {model: [reason, ...]}, "plan"}`. Another version than 1 can't be read.
- `plan` is None when the run stopped early. A run that found no pick has `{"status": "no_plan", "problems": [...]}`. Otherwise `plan["families"]` maps a family to `{"model", "score", "decode_tps", ...}`.
- `tested` is the number of different models in `measured`. `refused` is sorted by name.
- One row per family in `lock.assignments` or in the plan, in the order of `Family` (`aiplatform.inference.families`), without EMBED. `family` is the name in capitals. `current` is `lock.assignments[family].model`, or "" when the lock has none. `current_score` is its score in `measured` for that family, else None: never the lock's own score, which comes from another run. `current_tps` is the lock's `decode_tps`, None when it is 0. `found`, `found_score` and `found_tps` come from the plan, or are "", None and None.
- `better` is true only when the run is complete, `found` isn't "" or `current`, both scores are known, and `found_score > current_score`.
- A name or reason keeps its printable characters only, at most 200. At most 20 reasons per model and 200 refused models. A score must be a finite number from 0 to 1 and a speed a finite number of 0 or more, and not a bool; otherwise the report can't be read. `json.loads` accepts NaN, so check with `math.isfinite`.
- `started` and `finished` must be readable by `datetime.fromisoformat`; otherwise the report can't be read.

## Tests
Create tests/control_center/test_mf1_model_finder.py. Build the lock with `standin_lock()` from `aiplatform.pipeline_engine.standin` and write reports to tmp_path.
- A full report: a better model, the same model (not better), a higher score for a family where the current model wasn't measured (not better), an equal score (not better).
- An unfinished run (`complete` false, plan None) keeps `tested` and `refused`, and no row is better.
- A "no_plan" report gives rows without a pick.
- No file, broken JSON, `[]`, version 2, a missing "measured", a NaN score, a score of true, a score of 2, a bad time, a symlink to a good report: each gives `available=False` with the right sentence and raises nothing.
- A name with a control character loses it; a reason of 5,000 characters is cut to 200.
- No EMBED row.

## Read only these
- `cat src/control_center/contract/finder.py`
- `sed -n 60,96p src/control_center/backends/local_queue.py`
- `sed -n 42,90p src/aiplatform/inference/lock.py`
- `sed -n 22,36p src/aiplatform/inference/families.py`
- `grep -n "def standin_lock" -A30 src/aiplatform/pipeline_engine/standin.py`

## Boundaries
Change existing files in place with small replacements; never rewrite one you have only partly read. Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
