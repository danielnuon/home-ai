---
id: vg1-notes-grants
kind: feature
priority: 31
steps: 90
minutes: 40
data_class: public
gates: [done:vt1-vault-tools]
allowed_paths:
  - src/aiplatform/tool_server/identity.py
  - config/policy.yaml
  - personas/po-1-atlas.md
  - personas/po-2-chrono.md
  - personas/po-4-hearth.md
  - personas/po-5-mentor.md
  - personas/po-6-milestone.md
  - personas/po-7-pitch.md
  - personas/po-8-pulse.md
  - personas/po-9-ledger.md
  - personas/po-10-quant.md
  - personas/po-11-taxonomy.md
  - personas/po-12-keystone.md
  - personas/po-13-tally.md
  - personas/po-14-zeldenrust.md
  - personas/idea-1-spark.md
  - tests/aiplatform/test_notes_grants.py
checks:
  - python -m pytest -q tests/aiplatform/test_notes_grants.py tests/aiplatform/test_personas.py tests/aiplatform/test_personas_fuzz.py tests/aiplatform/test_isolation_tool_server.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/tool_server/identity.py tests/aiplatform/test_notes_grants.py
  - python -c "import json; json.load(open('config/policy.yaml'))"
---
# Grant the notes.* tools to the personal personas

## Goal
The four vault tools are `("notes.read", "notes.list", "notes.search", "notes.draft")`
(`aiplatform.tool_server.vault_tools.TOOLS`). A tool is callable only when it is in the policy
ceiling, in the caller's profile and in the persona's grants. Add them in all three places, for
the personal-assistant profiles only:

1. `src/aiplatform/tool_server/identity.py`: add the four names to the `_PERSONAL` frozenset
   (so profiles P01, P16 and P17 get them). Write them as string literals; do not import
   vault_tools (it would be a cycle).
2. `config/policy.yaml` (JSON syntax): add the four names to `ceiling.tools`, after
   `"market.quotes"` on the same line style. Keep the file valid JSON.
3. Each persona file listed in allowed_paths whose `profile:` is P01, P16 or P17: add the four
   names to its `grants: [...]` list, keeping the list in sorted order. Leave any other persona
   file unchanged (check its `profile:` line first with `grep -n "^profile" personas/<f>`).

NEVER edit `tests/aiplatform/test_pivot_contracts.py` or any other persona file.

## Read only these
- `grep -n "_PERSONAL = " -A20 src/aiplatform/tool_server/identity.py`
- `sed -n 1,20p config/policy.yaml`
- `grep -n "^profile\|^grants" personas/po-*.md personas/idea-1-spark.md`

## Tests (`tests/aiplatform/test_notes_grants.py`, about 5)
1. Every name in `vault_tools.TOOLS` is in `PROFILES["P01"].tools`, `P16` and `P17`.
2. No other profile has any `notes.*` tool (loop over PROFILES).
3. `config/policy.yaml` loaded with `aiplatform.policy.load_policy` has all four in its tools.
4. Every persona in `personas/` whose profile is P01, P16 or P17 grants all four; no other
   persona grants any `notes.*` tool (load with `aiplatform.personas.load`).
