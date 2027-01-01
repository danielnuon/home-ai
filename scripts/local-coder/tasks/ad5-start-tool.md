---
id: ad5-start-tool
kind: feature
risk: R2
priority: 30
steps: 80
minutes: 50
data_class: public
depends_on: [ad5at-outside-proof, ad4bf-one-card]
allowed_paths:
  - src/aiplatform/pipeline_engine/tools.py
  - src/aiplatform/pipeline_engine/standin.py
  - personas/po-1-atlas.md
  - tests/aiplatform/test_personas.py
  - tests/aiplatform/test_front_door.py
  - tests/aiplatform/test_ad5_start_tool.py
checks:
  - python -m pytest -q tests/aiplatform/test_ad5_start_tool.py tests/aiplatform/test_front_door.py tests/aiplatform/test_personas.py
  - ruff check src/aiplatform/pipeline_engine/tools.py src/aiplatform/pipeline_engine/standin.py tests/aiplatform/test_personas.py tests/aiplatform/test_front_door.py tests/aiplatform/test_ad5_start_tool.py
  - ruff format --check src/aiplatform/pipeline_engine/tools.py src/aiplatform/pipeline_engine/standin.py tests/aiplatform/test_personas.py tests/aiplatform/test_front_door.py tests/aiplatform/test_ad5_start_tool.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/tools.py src/aiplatform/pipeline_engine/standin.py tests/aiplatform/test_personas.py tests/aiplatform/test_front_door.py
  - pydoclint src/aiplatform/pipeline_engine/tools.py src/aiplatform/pipeline_engine/standin.py tests/aiplatform/test_personas.py tests/aiplatform/test_front_door.py
---
# Atlas: propose build work from chat

## Goal
Atlas gets `pipeline.start`, which only puts a card in front of the Owner.
1. src/aiplatform/pipeline_engine/tools.py: add `ATLAS_TOOLS = frozenset({"pipeline.start"})` with a docstring line. In `identity_for`, `tools` is `LEAD_TOOLS | ATLAS_TOOLS` for the lead "atlas" and `LEAD_TOOLS` for any other.
2. Its schema: description "Put a card in front of the Owner to give the build agents new work, or to stop work sent this way. It starts nothing: only the Owner's tap on Send does. Use it only when the Owner asks for something to be built or stopped.", with `kind="new or stop."`, `title="For new: a few words."`, `text="For new: what to build and how the Owner will know it works. For stop: why."`, `item="For stop: the id of the request."`.
3. `PlatformTools.__init__` gets a last argument `orders: BuildOrders | None = None`. The handler `_start` raises ValueError when: there are no orders; `who.agent` is not "Atlas"; `who.seen_restricted`; `self._level(who)` is not "full"; the chat (`self.store.thread(who.extra["thread"])`) is missing, `temporary` or `restricted`; or `who.extra.get("outside")` is "turn", with the words "You read something from outside in this answer. Tell the Owner what you would build and let them ask for it." Add `"pipeline.start": self._start` to the handlers in `register`. After those checks `_start` calls `orders.propose(...)` with `reply_id=who.extra["reply"]` and `outside=who.extra.get("outside") == "chat"`, and returns {"card": "shown to the Owner", "started": False, "note": "Nothing starts until the Owner taps Send. Say so."}.
4. src/aiplatform/pipeline_engine/standin.py, in `assemble`: make `BuildOrders(store.conn, store.lock, store.clock)`, pass it to PlatformTools and keep it on EngineParts as `orders`.
5. personas/po-1-atlas.md: add `pipeline.start` to `grants`, in alphabetical order. tests/aiplatform/test_personas.py: add it to `READ_OR_ASK`. tests/aiplatform/test_front_door.py: `test_every_lead_is_offered_platform_tools_only` allows ATLAS_TOOLS for atlas only.

## Tests
Create tests/aiplatform/test_ad5_start_tool.py:
Build the engine as tests/aiplatform/test_front_door.py does.
- Only Atlas is offered `pipeline.start`, and it is not in `lead_web.AFTER_LOOKUP` (nor in `lead_loop.FOLLOW_UP_TOOLS`): once an answer has looked something up on the web, the tool is gone.
- A call stores one open order for the reply and returns `started` False; no file is written anywhere and no other table changes.
- Each refusal in step 3 stores nothing. For the first, build PlatformTools without orders.
- With `who.extra["outside"]` "turn" nothing is stored; with "chat" the order has `outside` True; with "" it is False.
- A regenerated reply can propose again; a second call in the same reply is refused.

## Read only these
- `cat src/aiplatform/pipeline_engine/tools.py`
- `sed -n '/^class EngineParts/,/^StandInEngine/p;/^def assemble/,/^def build_standin/p' src/aiplatform/pipeline_engine/standin.py`
- `sed -n '/^class BuildOrders/,/    def in_thread/p' src/aiplatform/pipeline_engine/build_orders.py`
- `sed -n 1,160p tests/aiplatform/test_front_door.py`
- `sed -n '/^READ_OR_ASK/,/^def test_the_code/p' tests/aiplatform/test_personas.py`
- `sed -n 1,10p personas/po-1-atlas.md`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are. Change an existing file only with a short python3 script that replaces or inserts the few lines named here, never by writing the whole file again. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
