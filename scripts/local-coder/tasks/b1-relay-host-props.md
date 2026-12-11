---
id: b1-relay-host-props
kind: test
priority: 46
allowed_paths:
  - tests/aiplatform/test_browser_relay_props.py
checks:
  - python -m pytest -q tests/aiplatform/test_browser_relay_props.py tests/aiplatform/test_browser_relay.py
  - ruff check tests/aiplatform/test_browser_relay_props.py
  - ruff format --check tests/aiplatform/test_browser_relay_props.py
---
# Property tests for the browser relay guard

## Goal
Hypothesis tests for `host_of` and `check` in `src/aiplatform/tool_server/browser_relay.py`, in a
new file `tests/aiplatform/test_browser_relay_props.py`. Tests only: change no source file.

## How to work
- Read only: `sed -n` the whole of `src/aiplatform/tool_server/browser_relay.py` (about 170
  lines). Do not read other files.
- Use `from hypothesis import given, settings, strategies as st`; `@settings(max_examples=300)`.
- `from aiplatform.tool_server.browser_relay import Site, Verdict, check, host_of`.
- Every test needs a one-line docstring. Finish with `ruff format` and `ruff check --fix`.

## Do
Tests (about 8):
1. Any `st.text()` or `st.binary()` or `st.integers()` or `st.none()` given to `host_of`: it
   returns None or a `str`, never raises.
2. Whenever `host_of(u)` is a string `h`: `h == h.lower()`, `h.isascii()`, no `:`, `@`, `/`,
   `[`, or space in `h`, and `u.startswith("https://")`.
3. Any `st.text()` action and URL with `enabled=False`: verdict is DENY.
4. With `enabled=True` and `sites=()`: verdict is DENY for any action and URL.
5. Any host built from `st.from_regex(r"[a-z]{1,10}", fullmatch=True)` labels plus
   `".paypal.com"` or `".google.com"` with `accounts.`/`mail.` prefix: DENY even when that exact
   host is listed as `"shopping"`.
6. A listed `"shopping"` site `www.example-shop.com`: for any path from
   `st.from_regex(r"/[a-z0-9/]{0,20}", fullmatch=True)`, `"read"` is ALLOW and `"submit"` is ASK.
7. A listed site with category from `st.sampled_from(["banking", "brokerage", "payments",
   "primary_email"])` is DENY for every action.
8. Any action not in `{"open", "read", "scroll", "screenshot", "submit", "purchase", "send",
   "settings_change", "upload", "sign_in"}` is DENY on a listed shopping site.

## Do not
Change any source file.

## Done when
Every command under `checks` passes.
