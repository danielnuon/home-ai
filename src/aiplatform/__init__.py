"""The platform's core services (spec 24.1, Phase 1).

These run as LaunchDaemons on the Mac (spec 5.4) and use only the standard library (the gate,
below, is the one exception), so the controls have almost no third-party code to audit:

- `aiplatform.secrets_broker`: hands each secret only to its holder (spec 10.9, C10).
- `aiplatform.audit_logger`: the hash-chained audit log and its query socket (spec 10.10, C11).
- `aiplatform.watchdog`: service checks and the crash-loop breaker (spec 12.4).
- `aiplatform.task_store`: the `tasks.db` schema, threads and sessions included (spec 23.1, 15.8).
- `aiplatform.mount_wrapper`: waits for the working drive instead of crash-looping (spec 5.5).
- `aiplatform.inference`: arbiter, MLX worker, model router and model selector (spec 8, Phase 2).

Phase 3, the isolation layer (written and tested, installed after Phase 0a):

- `aiplatform.policy`: ``policy.yaml``, the hard limits (spec 22.2).
- `aiplatform.isolation`: the data root, held paths and the Colima config (spec 10.5, 22.11).
- `aiplatform.docker_api_proxy`: the filtering Docker API proxy (spec C13).
- `aiplatform.egress_proxy`: per-profile outbound allowlists (spec C9).
- `aiplatform.web_lookup`: Atlas's web searches and forecasts (spec v2 section 17).
- `aiplatform.chat_files`: the text of files attached in chat (spec v2 section 21). Its PDF reader
  is third-party (`pypdf`) and runs only in a child process.
- `aiplatform.tool_server`: the tool server, policy engine, lanes and scratch folders (spec C2).

Phase 4, the approval gate (written and tested, installed after Phase 0a):

- `aiplatform.approval_gate`: approvals, passkeys, TOTP, settings and the kill switch
  (spec 11, C8). It is the one package with a third-party dependency, `cryptography`, for its
  signature checks (decision 216).
- `aiplatform.control_records`: gate-signed instructions for the watchdog (spec 12.4).
"""
