---
id: rq5u-live-not-built
kind: test
risk: R1
priority: 3
steps: 15
minutes: 15
data_class: public
depends_on: [rq5t-request-routes]
allowed_paths:
  - tests/control_center/test_rq5_request_routes.py
checks:
  - python -m pytest -q tests/control_center/test_rq5_request_routes.py
  - ruff check tests/control_center/test_rq5_request_routes.py
  - ruff format --check tests/control_center/test_rq5_request_routes.py
  - '! grep -n "blocked(" tests/control_center/test_rq5_request_routes.py'
---
# Factory requests: the "not built" test always checks

## Goal
Two findings from the review of rq5t-request-routes. The live test asserts nothing for a route that isn't blocked, so it would pass if a route opened by mistake. The wrong-digest test doesn't check that the request still waits. The edit below is finished and tested: apply it exactly and change nothing else.

## Step
Save this as /tmp/edit.py and run `python3 /tmp/edit.py` once from the repository's top folder. It prints nothing.
```python
"""Apply the finished edit once."""

from pathlib import Path

EDITS = [
    (
        r"""    resp = client.post(f"{API}/requests/idea-mock-a/approve", json={"digest": wrong_digest})
    assert resp.status_code == 409
""",
        r"""    resp = client.post(f"{API}/requests/idea-mock-a/approve", json={"digest": wrong_digest})
    assert resp.status_code == 409
    assert client.get(f"{API}/requests/idea-mock-a").json()["state"] == "wait_owner"
""",
    ),
    (
        r"""    states = live.app.state.page_states  # type: ignore[attr-defined]
    routes = [
        ("GET", "/requests"),
        ("GET", "/requests/{request_id}"),
        ("POST", "/requests/{request_id}/approve"),
        ("POST", "/requests/{request_id}/cancel"),
    ]
    for method, path in routes:
        if states.blocked(method, path) is not None:
            resp = live.request(method, f"{API}{path}")
            assert resp.status_code == 404, path
            assert resp.json()["error"] == "not_built", path
""",
        r"""    routes = [
        ("GET", "/requests"),
        ("GET", "/requests/idea-mock-a"),
        ("POST", "/requests/idea-mock-a/approve"),
        ("POST", "/requests/idea-mock-a/cancel"),
    ]
    for method, path in routes:
        resp = live.request(method, f"{API}{path}")
        assert (resp.status_code, resp.json()["error"]) == (404, "not_built"), path
""",
    ),
]
path = Path("tests/control_center/test_rq5_request_routes.py")
text = path.read_text(encoding="utf-8")
for old, new in EDITS:
    assert text.count(old) == 1, old
    text = text.replace(old, new)
path.write_text(text, encoding="utf-8")
```

## Boundaries
Only the listed path. No network, no new packages, only made-up values.

## Done when
All checks pass. Then submit.
