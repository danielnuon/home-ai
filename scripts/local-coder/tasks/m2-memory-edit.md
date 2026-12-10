---
id: m2-memory-edit
kind: fix
priority: 51
depends_on: [m1-memory-save]
allowed_paths:
  - src/aiplatform/personal/memory.py
  - tests/aiplatform/test_personal_memory_edit.py
checks:
  - python -m pytest -q tests/aiplatform/test_personal_memory_edit.py tests/aiplatform/test_personal_memory_save.py
  - ruff check src/aiplatform/personal/memory.py tests/aiplatform/test_personal_memory_edit.py
  - ruff format --check src/aiplatform/personal/memory.py tests/aiplatform/test_personal_memory_edit.py
  - mypy src/aiplatform/personal/memory.py
---
# Edit, pin and confirm memory items

## Goal
In `src/aiplatform/personal/memory.py` (spec 15.9.7), `edit`, `set_pinned` and `confirm`
still have the body `_not_written()`. Implement them exactly as their docstrings say and test
them in a new file `tests/aiplatform/test_personal_memory_edit.py`.

## How to work
- Read only `memory.py` (the constants, `_event`, `get`, `check_text`, `save`, and the three
  methods). Do not open the other memory test file.
- Keep `_not_written` and `NoReturn`: `forget` and `restore` still use them.
- Give each method you write a `Raises:` section in place of its "Refusals" line.
- Copy the `store()` and `save()` helpers from the top of
  `tests/aiplatform/test_personal_memory_save.py` (the first 20 lines only) into the new file.
- Never wrap lines by hand: finish with `ruff format` and `ruff check --fix`.

## Do
Tests (about 10):
1. `edit` changes the text and `updated`, and adds one `"edit"` event whose `before_sha256` and
   `after_sha256` are the old and new texts' hashes.
2. `edit` to the same text changes nothing: `updated` unchanged, no new event.
3. `edit` refusals: unknown id (`GONE_REASON`), empty text, a standing order, a secret, and a
   restricted topic (`"call the doctor"`), each leaving the row unchanged.
4. `set_pinned(id, True)` sets `pinned` 1 and adds a `"pin"` event with both hashes NULL;
   pinning again adds no event; unpinning sets 0.
5. With `PINNED_MAX` pinned active items in scope `owner`, pinning another raises; pinning an
   item in scope `lead` with `scope_id="custodian"` still works; unpinning one then lets the
   11th be pinned.
6. NULL `scope_id` matches NULL: ten pinned `owner` items with `scope_id=None` block an eleventh
   `owner` item with `scope_id=None`.
7. Pinning a `proposed` item raises `"Only active notes can be pinned."`.
8. `confirm` makes a proposed (`source="imported"`) item active with a `"confirm"` event.
9. `confirm` on an active item raises `"That note is not waiting for you."`; on an unknown id
   raises `GONE_REASON`.
10. Superseded items do not count toward the pin limit: set ten pinned items to
    `status = 'superseded'` with SQL, and pinning a new one works.

## Edge cases (spec 8.9.6 rule 2)
- `collections.md`: C4 (tests 5 and 6: exactly `PINNED_MAX`, then one more), C3 (test 4:
  pinning twice).
- `text-and-untrusted-input.md`: T1 (test 3). The others were covered by m1.

## Do not
Change `check_text`, `save`, `items`, `forget`, `restore`, any other file, or any signature.

## Done when
Every command under `checks` passes.
