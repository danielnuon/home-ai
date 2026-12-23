---
id: rfb2-relay-sites
kind: feature
risk: R2
priority: 67
steps: 70
minutes: 45
data_class: public
allowed_paths:
  - src/aiplatform/tool_server/relay_sites.py
  - tests/aiplatform/test_rfb2_relay_sites.py
checks:
  - python -m pytest -q tests/aiplatform/test_rfb2_relay_sites.py
  - ruff check src/aiplatform/tool_server/relay_sites.py tests/aiplatform/test_rfb2_relay_sites.py
  - ruff format --check src/aiplatform/tool_server/relay_sites.py tests/aiplatform/test_rfb2_relay_sites.py
  - mypy --follow-imports=silent src/aiplatform/tool_server/relay_sites.py
  - pydoclint src/aiplatform/tool_server/relay_sites.py
---
# Browser relay: read the Owner's site list

## Goal
Create src/aiplatform/tool_server/relay_sites.py. The relay's guard takes a tuple of `Site`; this reads that tuple from the Owner's file. It turns nothing on and no code calls it yet.
- `VERSION = 1`, `MAX_BYTES = 100_000`, `MAX_SITES = 200`, `class SiteListError(ValueError)`.
- `parse_sites(text: str) -> tuple[Site, ...]`: JSON `{"version": 1, "sites": [{"host", "category"}]}` with exactly those keys. Use an `object_pairs_hook` that refuses a repeated key, and check that `host` and `category` are text before `host_of` sees them. Raise `SiteListError` for any other shape, a version that is not the int 1 (True is refused), more than MAX_SITES, a category outside `CATEGORIES`, a repeated host, a host in an excluded category or for which `excluded_host` is True, and a host for which `host_of(f"https://{host}/") != host`, so only names the guard itself could match are accepted. One bad entry refuses the whole list.
- `load_sites(path: Path, owner_uid: int) -> tuple[Site, ...]`: open with `O_NOFOLLOW | O_NONBLOCK`; it must be a regular file with one link, owned by `owner_uid` or root, not writable by group or others, and at most MAX_BYTES. A missing file is an empty list. Any other problem raises `SiteListError`, and the caller then has no sites.

## Tests
Create tests/aiplatform/test_rfb2_relay_sites.py:
- A good list keeps its order; an empty list and a missing file give ().
- Refused: upper case, a port, a trailing dot, "xn--" labels, an IP address, a non-ASCII name, "mail.google.com", "a.paypal.com", category "banking", an unknown category, a repeated host, `{"host": "a.com", "host": "b.com", ...}`, a number as host, an extra key, version 2 and true, 201 sites, broken JSON, deep nesting.
- A symlink, a hard link, a FIFO (must not hang), a group-writable file and a wrong owner (pass another uid; skip when the tests run as root) are refused.
- For every accepted site and an enabled relay, `browser_relay.check` allows reading `https://<host>/`.
- Hypothesis (at most 150 examples): any text gives a tuple or SiteListError.

## Read only these
- `sed -n 18,114p src/aiplatform/tool_server/browser_relay.py`
- `sed -n '/^def check/,$p' src/aiplatform/tool_server/browser_relay.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
