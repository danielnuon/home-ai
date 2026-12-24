---
id: wl6-proxy-fetch
kind: feature
risk: R2
priority: 12
steps: 70
minutes: 45
data_class: public
allowed_paths:
  - src/aiplatform/web_lookup/transport.py
  - tests/aiplatform/test_wl6_transport.py
checks:
  - python -m pytest -q tests/aiplatform/test_wl6_transport.py tests/aiplatform/test_factory_contracts.py
  - ruff check src/aiplatform/web_lookup/transport.py tests/aiplatform/test_wl6_transport.py
  - ruff format --check src/aiplatform/web_lookup/transport.py tests/aiplatform/test_wl6_transport.py
  - mypy --follow-imports=silent src/aiplatform/web_lookup/transport.py
  - pydoclint src/aiplatform/web_lookup/transport.py
---
# Web lookup: one request through the egress proxy

## Goal
In src/aiplatform/web_lookup/transport.py write the bodies of `ProxyFetch.__call__`, exactly as their docstrings say. In each, delete the `_ = ...` line, the `_not_written(...)` line and, where present, the `# noqa: DOC502 ...` comment. Then delete `_not_written` and the `NoReturn` import. Private helpers may be added.

## Tests
Create tests/aiplatform/test_wl6_transport.py. Patch `transport.ipc.call` (import the module as `from aiplatform import ipc`) and `transport.http.client.HTTPSConnection` with fakes that record their calls. No real socket.
- A GET: the connection is made to 127.0.0.1 port 8405, never to the host; `set_tunnel` gets the host, 443 and the `Proxy-Authorization` header whose Base64 text is `<token>:x`; the token request is exactly the docstring's; the JSON comes back.
- A POST sends the body's JSON and `Content-Type`; a GET sends neither. The sent header names are exactly those of the docstring plus the extra ones. `HTTPS_PROXY` set in the environment changes nothing.
- Status 301 with a `Location`, 429 and 500 each raise FetchError with that status, and there is no second request.
- An answer of `MAX_BYTES` passes; one byte more raises "the answer was too long". A clock (patch `transport.time.monotonic`) that passes 20 seconds between two pieces raises "the site took too long".
- A refused token raises "the web proxy refused" and no connection is made. An OSError from the token call, from the connection, and an `http.client.IncompleteRead` raise "the site can't be reached". Bytes that aren't JSON or UTF-8 raise "the answer could not be read".
- On every one of these paths where a token was issued, it is revoked once and the connection closed; an OSError from the revoke changes nothing.
- No error's text holds the path, the host or the body, and `__cause__` is None.

## Read only these
- `cat src/aiplatform/web_lookup/transport.py`
- `sed -n '/^def call/,/^def /p' src/aiplatform/ipc.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py or anything it pins: docstrings, signatures and UPPERCASE names stay as they are. No network, no new packages, only made-up values. Never put a query, a place, an address or a page's words in an error message or a log. This is security code: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
