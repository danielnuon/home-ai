---
id: ig38b-main-patterns-tests
kind: tests
risk: R2
priority: 5
steps: 50
minutes: 35
data_class: public
depends_on: [ig38a-main-patterns]
replaces: [ig38-main-rules-read]
allowed_paths:
  - tests/aiplatform/test_ig38_main_rules.py
checks:
  - python -m pytest -q tests/aiplatform/test_ig38_main_rules.py
  - ruff check tests/aiplatform/test_ig38_main_rules.py
  - ruff format --check tests/aiplatform/test_ig38_main_rules.py
---
# Test how the GitHub client reads the protected list from main

## Goal
Create tests/aiplatform/test_ig38_main_rules.py. It tests `GitHub._main_patterns(base)`, which the previous task added. Start the file with a one-line docstring, `import base64`, `import pytest`, then `from tests.aiplatform.test_remote_merge_guard import BASE, Remote, client, ghc`. `Remote` serves `remote.rules` (bytes) as the file, or `remote.policy` (a dict) as the whole reply when it is set. Keep docstrings to one line without byte strings in them.

Write these tests. Each makes `remote = Remote()`, changes it, then calls `client(remote)._main_patterns(BASE)`.
1. Rules b"config/\nMakefile\n" return ["config/", "Makefile"]. `remote.calls` has exactly one call: a GET whose URL ends with "?ref=" + BASE.
2. A policy whose base64 text has "\n" after every 4 characters returns ["config/"].
3. Rules b"a/\n" + b"#" * 65533 (65536 bytes) return ["a/"]. With 65534 instead, `ghc.GitHubError` is raised.
4. Parametrized: rules b"", b"# only\n", b"**", b"../x" and b"\xff" each raise `ghc.GitHubError`.
5. Parametrized over (key, value): start from a valid policy and change one key. type "symlink", path "x", encoding "utf8", content "!!!!", content None, size True, size 9. Each raises `ghc.GitHubError`.
Use a helper `_policy() -> dict` for the valid policy: type "file", path "config/factory/protected_paths.txt", encoding "base64", size 8, content the base64 text of b"config/\n".

## Read only these
- `sed -n 1,56p tests/aiplatform/test_remote_merge_guard.py`
- `sed -n '/    def _main_patterns(/,/^def _review_target/p' scripts/local-coder/github_client.py`

## Boundaries
Only the listed path. No network, no new packages, only made-up values. If a test fails because the method is wrong, stop and say so; do not weaken the test.

## Done when
All checks pass.
