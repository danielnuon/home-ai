---
id: xp1h-redact-leaks
kind: fix
risk: R2
priority: 3
steps: 60
minutes: 40
data_class: public
depends_on: [xp1b-redact]
allowed_paths:
  - scripts/local-coder/export_privacy.py
  - tests/aiplatform/test_xp1b_redact.py
checks:
  - python -m pytest -q tests/aiplatform/test_xp1b_redact.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/export_privacy.py tests/aiplatform/test_xp1b_redact.py
  - ruff format --check scripts/local-coder/export_privacy.py tests/aiplatform/test_xp1b_redact.py
  - mypy --follow-imports=silent scripts/local-coder/export_privacy.py
  - pydoclint scripts/local-coder/export_privacy.py
---
# Export privacy: four ways a private word still gets out

## Goal
In scripts/local-coder/export_privacy.py the docstrings of `private_words` and `redact` are right and the bodies are not. Fix the code, not the docstrings.

1. `private_words` goes over `tasks` several times, but it accepts any iterable. With a generator every private title is missed. Start with `records = list(tasks)` and use `records` after that.
2. `private_words`: a job can say `data_class: public` and still be private (it was private once, or depends on a private job). Its own title then counts as a public title and is never hidden. `public_titles` must hold only the titles of tasks whose id is not in `private`.
3. `private_words`: apply `MIN_TITLE_REDACT` to the folded title too. A title of invisible characters folds to an empty word, which would match everywhere.
4. `redact`, cut rule: `text[start - 1] in "A-Za-z0-9_"` looks for one of those ten characters, not for a word character. So `review-zq-secr` is not hidden. Use a compiled `re.compile(f"[{WORD_CHARS}]")` and `.match(text[start - 1])`. Build the main pattern's two boundaries from `WORD_CHARS` as well. The `if len(prefix) < MIN_CUT: break` lines can never run: delete them.

## Tests
Change only tests/aiplatform/test_xp1b_redact.py. Remove nothing. Each new case must fail without its fix.
- `private_words(iter(tasks), ...)` gives the same words as with the list.
- A task `{"id": "zq-secret-1", "title": "Zebra quartz worksheet", "data_class": "public", "was_private": True}` with `private={"zq-secret-1"}`: the title is a key.
- A private title of nine zero-width spaces (`"\u200b" * 9`) gives no empty key, and `redact("plain words", words)` stays the same.
- Cut rule, with the words of `_make_words`: `"failed on zq-secr"` gives exactly `"failed on " + NEUTRAL_ZQ`; `"review-zq-secr"` gives `"review-" + NEUTRAL_ZQ`; `"zq-secr"` alone gives `NEUTRAL_ZQ`; `"failed on zq-se"` (5 characters), `"xzq-secr"`, `"9zq-secr"` and `"_zq-secr"` stay the same; `"see Zebra qua"` gives `"see Private task"`.
- Exact results where the tests now only look for a part: `"waiting on zq-secret-1."` gives `"waiting on " + NEUTRAL_ZQ + "."`, `"zq-secret-10"` and `"zq-secret-1_b"` stay the same, `"Zebra quartz worksheets"` gives `"Private tasks"`.

## Read only these
- `sed -n '/^def private_words(/,$p' scripts/local-coder/export_privacy.py`
- `sed -n 24,42p scripts/local-coder/export_privacy.py`
- `sed -n 1,150p tests/aiplatform/test_xp1b_redact.py`

## Boundaries
Only the listed paths. This file handles private data: an independent reviewer reads every line. Never edit tests/aiplatform/test_factory_contracts.py, and never change a docstring, signature or UPPERCASE constant it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
