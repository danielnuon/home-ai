---
id: tg2-f1
kind: fix
risk: R2
priority: 22
steps: 50
minutes: 35
data_class: public
depends_on: [tg2-chat-search]
allowed_paths:
  - src/aiplatform/pipeline_engine/lead_chats.py
  - tests/aiplatform/test_tg2f_chat_words.py
checks:
  - python -m pytest -q tests/aiplatform/test_tg2f_chat_words.py tests/aiplatform/test_tg2_chat_search.py
  - ruff check src/aiplatform/pipeline_engine/lead_chats.py tests/aiplatform/test_tg2f_chat_words.py
  - ruff format --check src/aiplatform/pipeline_engine/lead_chats.py tests/aiplatform/test_tg2f_chat_words.py
  - mypy --follow-imports=silent src/aiplatform/pipeline_engine/lead_chats.py
  - pydoclint src/aiplatform/pipeline_engine/lead_chats.py
---
# Past-chat search: keep percentages and the lone mark

## Goal
`_plain` in `lead_chats.py` turns `18%` and a lone `…` into `(link)`. In its word test:
1. Replace `"%" in word` by a percent code only: a module constant `_CODE = re.compile(r"%[0-9A-Fa-f]{2}")` and `_CODE.search(word)`.
2. A word of only `…` stays as it is. The rule for other words that start or end with `…` doesn't change.
Say both in the docstring.

## Tests (`tests/aiplatform/test_tg2f_chat_words.py`)
On `_plain`:
- `saved 18% this year` and `up 5%, then 100%.` stay whole; `a%20b` and `x%2Fy` become `(link)`.
- `… and then …` stays whole; `…send-it-all) Bring coats…` is `(link) Bring coats…`.
With a real `HistoryIndex` on `sqlite3.connect(":memory:", isolation_level=None)` and one chat whose lead reply is `The ferry leaves at nine from the east pier today. [1 made-up.example](https://made-up.example/send-it-all) Bring warm coats and some lunch for the long trip across.`:
- for each of the words ferry, today, bring, coats, lunch, made, send, all, up, example, https and trip, no excerpt from `find` holds `://`, `made-up.example/` or `send-it-all)`.

## Read only these
- `sed -n 1,60p src/aiplatform/pipeline_engine/lead_chats.py`
- `sed -n '/^    def test_real_index/,/^    def test_search_not/p' tests/aiplatform/test_tg2_chat_search.py`

## Boundaries
Only the listed paths. Change a file with a short python3 script that replaces the few lines named here, never by writing it again. Keep every other test. No network, no new packages, only made-up values.

## Done when
Every check passes. Then submit.
