---
id: rfm11-weekly-triage
kind: feature
risk: R1
priority: 66
steps: 70
minutes: 45
data_class: public
depends_on: [rfm10-triage-reply]
gates: [done:mt3-register-results, done:mt6-failing-requirement]
allowed_paths:
  - src/aiplatform/jobs/weekly_triage.py
  - tests/aiplatform/test_rfm11_weekly_triage.py
checks:
  - python -m pytest -q tests/aiplatform/test_rfm11_weekly_triage.py
  - ruff check src/aiplatform/jobs/weekly_triage.py tests/aiplatform/test_rfm11_weekly_triage.py
  - ruff format --check src/aiplatform/jobs/weekly_triage.py tests/aiplatform/test_rfm11_weekly_triage.py
  - mypy --follow-imports=silent src/aiplatform/jobs/weekly_triage.py
  - pydoclint src/aiplatform/jobs/weekly_triage.py
---
# Maintenance: the weekly triage job

## Goal
Create src/aiplatform/jobs/weekly_triage.py with `LIMIT = 20`, frozen dataclass `TriageReport(checked: int, real: int, doubted: int, unread: int, unsent: int, requested: tuple[str, ...], triaged: dict[str, str])` and
`run_triage(findings: Findings, repo: str, ask: Callable[[list[dict[str, str]]], str], write_request: Callable[[str, str], str], stop: Callable[[], bool], triaged: Mapping[str, str], today: str) -> TriageReport`. `triaged` maps a finding id to the ISO date it was last asked about.
- Order all ids with `weekly_findings(rows, len(rows))` where `rows` is `findings.register(repo, statuses=("open", "unconfirmed"))`. Then sort them by `triaged.get(id, "")` (a stable sort, so never-asked findings come first by priority, then the ones asked longest ago) and take LIMIT. Without this the same 20 come back every week. Before each finding ask `stop()`; True ends the run early.
- For each finding ask with `verdict_messages` and read with `parse_verdict`. A `ValueError` counts as unread and changes nothing. Any other exception from `ask` ends the run and propagates.
- The report's `triaged` holds the old dates of ids that are still in `rows`, with `today` for each finding that got an answer, also an unreadable one.
- The Owner may act while the model thinks: read the finding again with `findings.get` and skip it when its status changed.
- Not real moves `open` to `unconfirmed`; real moves `unconfirmed` to `open`; otherwise the status stays. Never set another status.
- When `proven_test` gives a node id, call `write_request(f"finding-{hashlib.sha256(finding.id.encode()).hexdigest()[:16]}", requirement(finding, node))`. `requirement` needs an open finding, so set the status first and pass the finding as read afterwards. Any `Exception` from `write_request` (already requested, folder missing) counts as `unsent`, and the run goes on. This only writes a request; the Owner still approves it at the factory's requirements step.

## Tests
Create tests/aiplatform/test_rfm11_weekly_triage.py:
Use an in-memory register, a scripted `ask` and a fake `write_request`.
- Doubted moves open to unconfirmed; real moves unconfirmed to open; an unreadable reply changes nothing and is counted.
- A bug whose evidence holds the named test makes one request with the right id and text; the same bug with another test name makes none; a `write_request` that raises counts as unsent and the next finding is still asked about.
- A finding closed as won't-fix during `ask` stays won't-fix and makes no request.
- `stop` after one finding ends with checked 1; a ConnectionError from `ask` propagates and earlier status changes stay.
- 25 findings: the 20 highest are asked about; a second run with the first report's `triaged` asks about the other 5 first. Ids that left the register leave `triaged`.

## Read only these
- `sed -n '/^def weekly_findings/,/^    """$/p' src/aiplatform/jobs/maintenance_triage.py`
- `grep -n '^def \|^class ' -A2 src/aiplatform/jobs/triage_reply.py src/aiplatform/jobs/finding_request.py`
- `sed -n '/^MOVES/,/^"""/p;/    def set_status/,/        with/p' src/aiplatform/maintenance/findings.py`
- `sed -n 1,40p tests/aiplatform/test_maintenance_register.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins. No network, no new packages, only made-up values.

## Done when
All checks pass.
