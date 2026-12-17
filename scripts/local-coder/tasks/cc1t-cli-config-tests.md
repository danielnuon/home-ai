---
id: cc1t-cli-config-tests
kind: test
priority: 44
steps: 70
minutes: 30
data_class: public
allowed_paths:
  - tests/aiplatform/test_cli_config.py
checks:
  - python -m pytest -q tests/aiplatform/test_cli_config.py tests/aiplatform/test_pivot_contracts.py
  - ruff check tests/aiplatform/test_cli_config.py
  - ruff format --check tests/aiplatform/test_cli_config.py
---
# CLI config check: tests

## Goal
Spec v2 §4.6: a job whose CLI config differs from the one generated from policy refuses to
start. `src/aiplatform/isolation/cli_config.py` is written (by Claude). Write tests in a NEW
file `tests/aiplatform/test_cli_config.py`. Do not change anything under `src/`.

## Read
`sed -n 1,100p src/aiplatform/isolation/cli_config.py` (the whole module, about 90 lines).

## Tests (one-line docstring, `-> None`, exact values)
1. `generate("opencode", model_endpoint="http://shim:9/v1", model="q", grants=["b", "a", "a"])`
   equals exactly
   `'{"cli":"opencode","format":1,"mcp":{"tool-server":{"grants":["a","b"]}},"model":{"endpoint":"http://shim:9/v1","name":"q"},"permissions":{"host_install":false,"listen":false,"network":false},"plugins":[],"skills":[]}\n'`.
2. Unknown cli, empty endpoint and empty model each raise `ValueError`.
3. Both CLIs in `CLIS` generate; the only MCP server key is `TOOL_SERVER`; plugins and skills
   are empty lists; every permission is False (parse with `json.loads`).
4. `check(text, text)` returns `digest(text)`, a 64-character lower-case hex string.
5. Hypothesis: for any grants list (`st.lists(st.sampled_from(["a.b", "c.d", "e"]))`) the
   text is the same for the list, its reverse and its sorted copy.
6. Hypothesis: changing any one character of a generated text (pick an index with
   `st.data()`, replace it with a different printable character) makes `check` raise
   `ConfigMismatchError` whose message contains "does not start".
7. Appending a trailing space, or removing the final newline, also raises.
Run `ruff format` on the file before finishing.
