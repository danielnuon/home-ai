---
id: rfw3-engine-guide
kind: feature
risk: R1
priority: 65
steps: 80
minutes: 50
data_class: public
gates: [done:rfw1-guide-docs, done:rfw2-guide-messages, done:rfi1-idea-ask]
allowed_paths:
  - src/control_center/backends/engine/guide.py
  - src/control_center/wiring.py
  - tests/control_center/test_rfw3_engine_guide.py
checks:
  - python -m pytest -q tests/control_center/test_rfw3_engine_guide.py tests/control_center/test_page_sources.py
  - ruff check src/control_center/backends/engine/guide.py src/control_center/wiring.py tests/control_center/test_rfw3_engine_guide.py
  - ruff format --check src/control_center/backends/engine/guide.py src/control_center/wiring.py tests/control_center/test_rfw3_engine_guide.py
  - mypy --follow-imports=silent src/control_center/backends/engine/guide.py src/control_center/wiring.py
  - pydoclint src/control_center/backends/engine/guide.py src/control_center/wiring.py
---
# Wayfinder: answer in Brain's Guide panel

## Goal
The panel is built; today only the mock answers it.
1. Create src/control_center/backends/engine/guide.py with `class EngineGuide`, in front of the current pipeline backend like `EngineMaintenance` (`__getattr__` forwards everything else to `_inner`). `__init__(self, inner: PipelineEngine, library: GuideLibrary, ask: Callable[[list[dict[str, str]]], str])`.
   - `guide_ask(self, question: GuideQuestion) -> GuideAnswer`. A blank question raises `ConflictError("Type a question first.")`; one over MAX_QUESTION raises `ConflictError("Keep the question under 1,000 characters.")`. Search with the question plus the context, build `guide_messages` and ask.
   - With no hits, do not call the model: answer "I couldn't find that in the platform's documents. Try naming the page or feature.", without sources.
   - `ModelStopped`, `Deferred`, `EngineUnavailable`, `EngineFailed`, `NotLoaded`, `SwitchRefused` and `ContextTooLong` become `ConflictError("Wayfinder isn't available right now. Try again in a minute.")`.
   - The id is "GA-" and 6 random hex characters. The answer is cut to 4,000 characters.
   - The panel shows each source as a link inside Brain, but the document pages were dropped. `HREFS = {"Status": "/build-progress", "Build spec": "/build-progress", "Pivot plan": "/build-progress", "Infrastructure": "/system"}`; a source is `GuideSource(title=label, href=HREFS[label])`, a label without an entry is left out, and only the first source per href is kept, because the panel uses the href as its key.
2. In src/control_center/wiring.py, for `engine == "local"`, wrap the pipeline last: `EngineGuide(pipeline, GuideLibrary(<release root>), router_ask(local.router, "Wayfinder"))`, with the `cast` its neighbours use. The release root is `Path("/opt/aiplatform/current/src")` when that is a folder, else the repository root.

## Tests
Create tests/control_center/test_rfw3_engine_guide.py:
Use a fake library and a fake ask.
- An answer with two labels has two sources; two labels with one href have one; a label without an entry has none.
- No hits: the fixed answer, and `ask` was not called. Blank and long questions: ConflictError.
- Each of the seven model errors gives the plain ConflictError.
- The role table has "Wayfinder": `HELPER_ROLES` in pipeline_engine/local.py.
- Another method (`maintenance`) still reaches the inner backend.
- `defining_class` in page_sources names EngineGuide for `engine.guide_ask` on a composed object, and `is_real` is True for it (use the helpers as tests/control_center/test_page_sources.py does).

## Read only these
- `sed -n '/^class EngineMaintenance/,$p' src/control_center/backends/engine/maintenance.py`
- `sed -n 84,112p src/control_center/wiring.py`
- `sed -n 12,42p src/control_center/contract/shell.py`
- `grep -n '^def \|^class \|    def ' src/aiplatform/jobs/guide_docs.py src/aiplatform/jobs/guide_ask.py src/aiplatform/jobs/idea_ask.py`
- `sed -n '/^def defining_class/,/^def route_sources/p' src/control_center/page_sources.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
