---
id: ad2-build-tool
kind: feature
risk: R1
priority: 6
steps: 60
minutes: 40
data_class: public
depends_on: [ad1-build-view]
allowed_paths:
  - src/aiplatform/pipeline_engine/tools.py
  - src/aiplatform/pipeline_engine/standin.py
  - src/aiplatform/pipeline_engine/local.py
  - tests/aiplatform/test_ad2_build_tool.py
checks:
  - python -m pytest -q tests/aiplatform/test_ad2_build_tool.py tests/aiplatform/test_front_door.py
  - ruff check src/aiplatform/pipeline_engine/tools.py src/aiplatform/pipeline_engine/standin.py src/aiplatform/pipeline_engine/local.py tests/aiplatform/test_ad2_build_tool.py
  - ruff format --check src/aiplatform/pipeline_engine/tools.py src/aiplatform/pipeline_engine/standin.py src/aiplatform/pipeline_engine/local.py tests/aiplatform/test_ad2_build_tool.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/tools.py src/aiplatform/pipeline_engine/standin.py src/aiplatform/pipeline_engine/local.py
  - pydoclint src/aiplatform/pipeline_engine/tools.py src/aiplatform/pipeline_engine/standin.py src/aiplatform/pipeline_engine/local.py
---
# Atlas: pipeline.status answers from the build report

## Goal
1. src/aiplatform/pipeline_engine/tools.py: `PlatformTools.__init__` gets a third argument `build: Callable[[], BuildReport] | None = None`, kept as `self.build`. The handler of `pipeline.status` becomes a new method `_build_status(self, who, args)`: without `self.build` it raises ValueError("there is no build report here"); otherwise it returns `answer(self.build(), str(args.get("view") or "overview"), str(args.get("item") or ""))`. When `self._level(who)` is not "full" it returns only the `counts` of the overview (an empty dict when there are none).
2. The schema of `pipeline.status` becomes: description "The build of this platform: what the coding agents are doing, what waits, what is stuck, what needs the Owner, and the plan. Read it before you say anything about the build.", with `view="overview, running, waiting, review, problems, requests, plan or item."` and `item="The id, for the view item."`.
3. src/aiplatform/pipeline_engine/standin.py: `StandInOptions` gets `build: Callable[[], BuildReport] | None = None` and `assemble` passes `opts.build` to `PlatformTools`. src/aiplatform/pipeline_engine/local.py: `LocalOptions` gets the same field (add it to the class docstring) and `build_local` passes it on in `StandInOptions`.
Change nothing else.

## Tests
Create tests/aiplatform/test_ad2_build_tool.py:
Build the engine with `build_standin(StandInOptions(build=lambda: REPORT))` and call `parts.tools.call(who, "pipeline.status", args)`, with `who` from `identity_for(LEADS["atlas"], session, thread)` as tests/aiplatform/test_front_door.py gets a session and a thread.
- No arguments give the overview; view "item" with an id gives that task; an unknown view gives a status that is not "ok".
- A session at detail level "summary" gets counts and no title.
- Without `build` the call is not "ok" and the engine still starts.
- The report is read again on every call (a counter in the callable).
- `LocalOptions(data_dir=tmp_path).build` is None.

## Read only these
- `sed -n 1,75p src/aiplatform/pipeline_engine/tools.py`
- `sed -n '/^class PlatformTools/,/def _status/p' src/aiplatform/pipeline_engine/tools.py`
- `sed -n '/^class StandInOptions/,/^LEAD_ROLES/p;/^def assemble/,/^    loop = /p' src/aiplatform/pipeline_engine/standin.py`
- `sed -n '/^class LocalOptions/,$p' src/aiplatform/pipeline_engine/local.py`
- `sed -n '/^class BuildReport/,/^def _not/p' src/aiplatform/pipeline_engine/build_view.py`
- `sed -n 1,160p tests/aiplatform/test_front_door.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are. Change an existing file only with a short python3 script that replaces or inserts the few lines named here, never by writing the whole file again. No network, no new packages, only made-up values.

## Done when
All checks pass.
