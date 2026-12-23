---
id: at4-alerts-on-today
kind: feature
risk: R2
priority: 7
steps: 75
minutes: 50
data_class: public
depends_on: [at3-queue-alerts]
gates: [done:at2-attention-export]
allowed_paths:
  - src/control_center/backends/gate/bridge.py
  - src/control_center/build.py
  - tests/control_center/test_at4_alerts_on_today.py
  - tests/control_center/test_page_sources.py
  - docs/STATUS.md
checks:
  - python -m pytest -q tests/control_center/test_at4_alerts_on_today.py tests/control_center/test_page_sources.py tests/control_center/test_gate_bridge.py tests/control_center/test_gate_bridge_cards.py tests/control_center/test_shell_routes.py
  - ruff check src/control_center/backends/gate/bridge.py src/control_center/build.py tests/control_center/test_at4_alerts_on_today.py tests/control_center/test_page_sources.py
  - ruff format --check src/control_center/backends/gate/bridge.py src/control_center/build.py tests/control_center/test_at4_alerts_on_today.py tests/control_center/test_page_sources.py
  - mypy --follow-imports=silent src/control_center/backends/gate/bridge.py src/control_center/build.py
  - pydoclint src/control_center/backends/gate/bridge.py src/control_center/build.py
---
# Brain: show the alerts on Today

## Goal
The installed Brain's Today page already draws alerts, but `GateBridge` has none of its own.
1. In src/control_center/backends/gate/bridge.py give `GateBridge.__init__` a keyword parameter `alerts: QueueAlerts | None = None`. When it is None, make `QueueAlerts(EXPORT_PATH, STORE, world.clock)` (`EXPORT_PATH` from control_center.backends.local_queue, `STORE` from control_center.backends.queue_alerts). Add two methods: `alerts()` returns its `alerts()`; `alert_action(alert_id, action)` returns its `act(alert_id, action)` after `self._world.bus.changed("today")`. Never call `super()` for them.
2. In src/control_center/build.py remove the lines `"gate.alerts"` and `"gate.alert_action"` from Today's `no_phase`: they have a real source now.
3. In tests/control_center/test_page_sources.py change only what that makes untrue. The assertion that "the alerts" is not in Today's note stays, because a real source is not named either.
4. Update the line about Today's alerts in docs/STATUS.md if there is one; otherwise add one short sentence to the row about Brain's Today page.

## Tests
Create tests/control_center/test_at4_alerts_on_today.py.
Build the bridge as the `bridge` fixture in tests/control_center/test_gate_bridge_cards.py does, with a `QueueAlerts` on tmp_path files.
- `alerts()` shows the export's rows, and `alert_action` with "acknowledge" hides one and tells the bus that "today" changed.
- An id nobody reports: NotFoundError, and through the route `/alerts/<id>/action` a 404.
- `page_sources.is_real(installed, "gate.alerts")` and the same for "gate.alert_action" are True (build the installed composition the way tests/control_center/test_page_sources.py does).
- `build.derive(installed)` refuses neither `POST /alerts/x/action` nor `GET /today`.

## Read only these
- `sed -n '/^class GateBridge/,/    # Plumbing/p' src/control_center/backends/gate/bridge.py`
- `sed -n 1,58p src/control_center/backends/gate/bridge.py`
- `sed -n '/^AREAS/,/^    Area(\$/p' src/control_center/build.py | head -25`
- `sed -n 1,125p tests/control_center/test_page_sources.py`
- `sed -n 55,72p tests/control_center/test_gate_bridge_cards.py`
- `sed -n '/^class QueueAlerts/,/^    def alerts/p' src/control_center/backends/queue_alerts.py`
- `grep -n 'Today' docs/STATUS.md | cut -c1-300`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and constants stay as they are. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
