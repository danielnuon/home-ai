---
id: ad4a-order-text
kind: feature
risk: R1
priority: 30
steps: 60
minutes: 40
data_class: public
allowed_paths:
  - src/aiplatform/pipeline_engine/build_orders.py
  - tests/aiplatform/test_ad4a_order_text.py
checks:
  - python -m pytest -q tests/aiplatform/test_ad4a_order_text.py tests/aiplatform/test_pivot_contracts.py
  - ruff check src/aiplatform/pipeline_engine/build_orders.py tests/aiplatform/test_ad4a_order_text.py
  - ruff format --check src/aiplatform/pipeline_engine/build_orders.py tests/aiplatform/test_ad4a_order_text.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/build_orders.py
  - pydoclint src/aiplatform/pipeline_engine/build_orders.py
---
# Atlas: ids, digests and the text of a build order

## Goal
In src/aiplatform/pipeline_engine/build_orders.py write the bodies of `new_id`, `digest_of` and `request_text` exactly as their docstrings say. `new_id` uses `secrets.token_hex(3)`. Leave the class and `_not_written` alone.

## Tests
Create tests/aiplatform/test_ad4a_order_text.py:
- `new_id` for both kinds fully matches ORDER_ID, starts with "atlas-" or "stop-", and two calls at the same time differ.
- `digest_of` equals a SHA-256 you compute in the test, and changes when the kind, the item or the text changes.
- `request_text(" Dark mode ", " Add it.\n\nDone when it shows. ")` is "# Dark mode\n\nAdd it.\n\nDone when it shows.\n".
- Refused with OrderError, and the message never holds the words: a blank title or text; 81 and 4,001 characters (80 and 4,000 pass); a title with a newline; each of U+0000, U+202E, U+200B, U+2028, U+00AD, a tab and "\r" in the title and in the text.

## Read only these
- `sed -n '1,/^class BuildOrders/p' src/aiplatform/pipeline_engine/build_orders.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and UPPERCASE names stay as they are. Change an existing file only with a short python3 script that replaces or inserts the few lines named here, never by writing the whole file again. No network, no new packages, only made-up values. This decides what the Owner approves: an independent reviewer reads every line.

## Done when
All checks pass.
