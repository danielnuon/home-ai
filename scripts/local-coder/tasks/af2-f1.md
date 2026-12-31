---
id: af2-f1
kind: feature
risk: R2
priority: 14
steps: 50
minutes: 35
data_class: public
depends_on: [af2-read-files]
allowed_paths:
  - src/aiplatform/chat_files/read.py
  - tests/aiplatform/test_af2f_pick_faults.py
checks:
  - python -m pytest -q tests/aiplatform/test_af2f_pick_faults.py tests/aiplatform/test_factory_contracts.py tests/aiplatform/test_af2_read_files.py
  - ruff check src/aiplatform/chat_files/read.py tests/aiplatform/test_af2f_pick_faults.py
  - ruff format --check src/aiplatform/chat_files/read.py tests/aiplatform/test_af2f_pick_faults.py
  - mypy --follow-imports=silent src/aiplatform/chat_files/read.py
  - pydoclint src/aiplatform/chat_files/read.py
---
# Files in chat: which parts are read, and their names

## Goal
`read.py` breaks its docstrings in two places. Fix them:
1. `pick`, when there are more parts than `most`: keep the first part of each file first (the first `most` of them if there are more files). Fill the places left with the other parts by `(-shared, index)`. Return the kept parts **in the order of `parts`**: collect indexes in a set, then `[p for i, p in enumerate(parts) if i in kept]`.
2. `_sift_group` titles a page with the file's number. The title is `"<name>, page <n>"` with `Source.name`. Give `_run_sifts` and `_sift_group` the files; the name of part `p` is `files[p.file - 1].name`.

## Tests
Create tests/aiplatform/test_af2f_pick_faults.py.
- Parts (file, page, text): (1,1,"zzz"), (1,2,"apple pear"), (2,1,"qqq"), (2,2,"apple"), (2,3,"apple pear plum"). `pick(parts, "apple pear plum", 3)` gives pages (1,1), (2,1), (2,3) in that order; with 4 also (1,2), in its old place.
- Three files of two parts each and `most` 2: the first parts of files 1 and 2.
- "tax" in the question doesn't count for a part that says "taxi".
- At most `most` parts: all of them.
- `read_files` with a file named `lease.pdf` of two pages: the messages `ask` gets hold "lease.pdf, page 1" and "lease.pdf, page 2". With a second file `notes.txt`, also "notes.txt, page 1". `ask` is a made-up function that records its messages and answers JSON as in tests/aiplatform/test_af2_read_files.py.

## Read only these
- `sed -n '/^def pick/,/^def read_files/p' src/aiplatform/chat_files/read.py`
- `sed -n '/start_time = clock/,/^def _gather_answers/p' src/aiplatform/chat_files/read.py`
- `sed -n '1,45p' tests/aiplatform/test_af2_read_files.py`

## Boundaries
Only the two listed paths. Change nothing the goal doesn't name; keep every docstring. No network, no new packages, only made-up values.

## Done when
All checks pass.
