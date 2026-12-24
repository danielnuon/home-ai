---
id: wl13-lookup-daemon
kind: feature
risk: R2
priority: 12
steps: 90
minutes: 60
data_class: public
depends_on: [wl7-lookup-service]
gates: [done:wl10-lookup-grant, done:wl17-web-corpus]
allowed_paths:
  - src/aiplatform/web_lookup/__main__.py
  - src/aiplatform/egress_proxy/__main__.py
  - src/aiplatform/release/impact.py
  - launchd/com.aiplatform.web-lookup.plist
  - scripts/phase3/install-isolation.sh
  - scripts/install/install.sh
  - scripts/install/RUNBOOK.md
  - config/watchdog.json
  - docs/changes/wl-web-lookup.md
  - tests/aiplatform/test_wl13_lookup_daemon.py
checks:
  - python -m pytest -q tests/aiplatform/test_wl13_lookup_daemon.py tests/aiplatform/test_release.py tests/aiplatform/test_watchdog.py tests/aiplatform/test_isolation_egress.py
  - ruff check src/aiplatform/web_lookup/__main__.py src/aiplatform/egress_proxy/__main__.py src/aiplatform/release/impact.py tests/aiplatform/test_wl13_lookup_daemon.py
  - ruff format --check src/aiplatform/web_lookup/__main__.py src/aiplatform/egress_proxy/__main__.py src/aiplatform/release/impact.py tests/aiplatform/test_wl13_lookup_daemon.py
  - mypy --follow-imports=silent src/aiplatform/web_lookup/__main__.py src/aiplatform/egress_proxy/__main__.py src/aiplatform/release/impact.py
  - pydoclint src/aiplatform/web_lookup/__main__.py src/aiplatform/egress_proxy/__main__.py src/aiplatform/release/impact.py
---
# Install the web lookup daemon

## Goal
The daemon that runs `LookupService` as `aiegress`. Copy the shape of what exists.
1. src/aiplatform/web_lookup/__main__.py (new file): `main(argv)` with `--socket` (default `service.SOCKET`), `--config` (default `service.CONFIG`), `--audit-socket`, `--allow-user` (one name, default `aiportal`). It builds `LookupService(ProxyFetch(), AuditClient(...), frozenset({pwd.getpwnam(name).pw_uid}), date.today, home, search_on, town_in_searches)` from `load_config` and serves `JsonLineServer(socket, service.handle, limits=ConnectionLimits(idle_timeout=30.0, max_connections=4))` forever. The config is read at start only.
2. egress_proxy/__main__.py: the default of `--allow-user` becomes `["aitools", "aiegress"]`. The lookup daemon needs tokens, and its account already runs the proxy.
3. launchd/com.aiplatform.web-lookup.plist (new file): as com.aiplatform.egress-proxy.plist, with label `com.aiplatform.web-lookup`, module `aiplatform.web_lookup`, user and group `aiegress`, logs in `/var/log/aiplatform/web-lookup/`, and its own comment.
4. install-isolation.sh: `mkdirp /var/aiplatform/web aiegress aiegress 755`, `mkdirp /var/log/aiplatform/web-lookup aiegress aiegress 700`, and `web-lookup` in the daemon loop after `egress-proxy`.
5. install.sh: the label in `P3_LABELS` after the egress proxy.
6. impact.py: `Service("com.aiplatform.web-lookup", "Web lookups", "aiplatform.web_lookup", 3)` after the egress proxy. config/watchdog.json: `{"name": "web-lookup", "label": "com.aiplatform.web-lookup"}` after `egress-proxy`.
7. RUNBOOK.md: a short section "Web lookups for Atlas", for the desk, from deskadmin, each command on one line: compare `/etc/aiplatform/policy.yaml` with the release's `config/policy.yaml` and install the new one (root:wheel 644) only when the web lines are the only difference; write `/etc/aiplatform/web-lookup.json` (root:wheel 644) with `read -r -p "Home town: "` and python3's `json.dumps`, so the town never stands in the command, with a second question, "Send your town to the search company for questions about places near you? (y/N)", for `town_in_searches`; before switching it on, run the planted-instruction check (`python -m aiplatform.web_lookup.corpus_eval`) and go on only when every item passes; restart `egress-proxy`, `web-lookup` and `brain` with `launchctl kickstart -k system/<label>`; then ask Atlas for the weather, and for something in the news. To switch search off: `"search": false` and restart `web-lookup`.
8. docs/changes/wl-web-lookup.md (new file): what it does, that it needs the desk step, and that nothing is offered in chat before it.

## Tests
Create tests/aiplatform/test_wl13_lookup_daemon.py.
- `main` in a thread is not needed: patch `JsonLineServer`, `ProxyFetch` and `pwd.getpwnam`, and check what the server got.
- The plist parses with `plistlib`; label, user, group and module are right.
- The label is in install.sh's `P3_LABELS`, in `SERVICES` and in config/watchdog.json; the daemon loop of install-isolation.sh holds `web-lookup`.
- `python -m aiplatform.egress_proxy`'s parser default holds both users (patch what `main` starts).

## Read only these
- `cat src/aiplatform/egress_proxy/__main__.py`
- `cat launchd/com.aiplatform.egress-proxy.plist`
- `sed -n 21,32p scripts/phase3/install-isolation.sh`
- `grep -n "for daemon in" -A4 scripts/phase3/install-isolation.sh`
- `grep -n "^P3_LABELS" scripts/install/install.sh`
- `sed -n 38,60p src/aiplatform/release/impact.py`
- `cat config/watchdog.json`
- `sed -n 105,130p scripts/install/RUNBOOK.md`
- `sed -n '/^def load_config/,$p' src/aiplatform/web_lookup/service.py`

## Boundaries
Only the listed paths. Never edit tests/aiplatform/test_factory_contracts.py or anything it pins: docstrings, signatures and UPPERCASE names stay as they are. No network, no new packages, only made-up values. Never put a query, a place, an address or a page's words in an error message or a log. This is security code: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
