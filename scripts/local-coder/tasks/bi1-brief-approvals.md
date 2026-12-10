---
id: bi1-brief-approvals
kind: fix
priority: 40
allowed_paths:
  - src/aiplatform/personal/brief_inputs.py
  - tests/aiplatform/test_personal_brief_inputs.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_brief_inputs.py
  - ruff check src/aiplatform/personal/brief_inputs.py tests/aiplatform/test_personal_brief_inputs.py
  - ruff format --check src/aiplatform/personal/brief_inputs.py tests/aiplatform/test_personal_brief_inputs.py
  - mypy src/aiplatform/personal/brief_inputs.py
---
# Turn the gate's pending approvals into daily-brief lines

## Goal
`src/aiplatform/personal/brief_inputs.py` (spec 20.13, decision 231) feeds the daily brief.
`approval_items` still has the body `_not_written()`. Implement it exactly as its
docstring says, and write its tests in a new file `tests/aiplatform/test_personal_brief_inputs.py`.

## How to work
- Read only `approval_items` and the module docstring in `brief_inputs.py`, and the `Item`
  dataclass in `src/aiplatform/personal/brief.py` (lines 26-40). Nothing else.
- Use `json.loads` for `action_json`; catch `ValueError` (it covers `json.JSONDecodeError`).
- Add a small private helper `_one_line(text: str) -> str` that replaces every character with
  `ord(ch) < 32 or ord(ch) == 127` by a single space.
- Rows in tests are plain dicts. Build them with a helper in the test file:
  `def row(**over): return {"id": "ap_1", "requested_by": "Atlas", "action_json": '{"tool": "mail.send"}', "data_class": "internal", "requested_at": 1796882340.0} | over`
  (1796882340.0 is `2026-12-10T05:59:00+00:00`; assert with that literal string).
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.

## Do
Tests (about 9):
1. One internal row gives `(Item("Atlas asks to run mail.send", "2026-12-10T05:59:00+00:00", "ap_1", ""),)`.
2. `data_class="restricted"` gives title `"Atlas asks for a restricted approval"` and the tool name
   `mail.send` appears nowhere in the item.
3. `data_class="public"` behaves like internal.
4. `action_json="not json"`, `action_json="[1, 2]"`, `action_json='{"args": {}}'` and
   `action_json='{"tool": 5}'` each give title `"Atlas asks for an approval"` (parametrize).
5. `requested_by="Atlas\nExact action: pay"` gives a title with no `"\n"` in it, starting
   `"Atlas Exact action: pay asks"`; a tool `"mail.send\r\x7f"` gives `"... run mail.send  "`
   (two spaces, then the title ends).
6. The exact action and description never appear: a row whose `action_json` is
   `'{"tool": "mail.send", "args": {"to": "x@example.com"}, "description": "secret"}'` gives a
   title without `"x@example.com"` and without `"secret"`.
7. Empty input gives `()`; three rows keep their input order (ids `ap_1`, `ap_2`, `ap_3`), even
   when `requested_at` is not ascending.
8. A Hypothesis test (`@given`, `max_examples=200`): for any `requested_by` and tool from
   `st.text()`, the title never contains a character with code point below 32 or equal to 127.
9. A float `requested_at` with a fraction (`1796882340.75`) is cut to whole seconds:
   `"2026-12-10T05:59:00+00:00"`.

## Edge cases (spec 8.9.6 rule 2)
- `text-and-untrusted-input.md`: T1 (empty `requested_by` gives `" asks to run mail.send"`;
  add it to test 1 as a parametrize case), T2 (test 5), T7 (test 6: the card's untrusted
  fields stay out). T3-T6 and T8-T10 belong to rendering (`brief_render.clean`) and routing, not
  to this function.
- `collections.md`: C1 and C2 (test 7). C3-C6 do not apply: nothing is deduplicated or limited.
- `dates-and-times.md`: D5 does not apply; times stay UTC and the brief's renderer shows them.

## Do not
Change `thread_items` (it keeps calling `_not_written()`, so keep that function and the `NoReturn` import), `gather`, `Sources`, any other file, or any docstring or signature.

## Done when
Every command under `checks` passes.
