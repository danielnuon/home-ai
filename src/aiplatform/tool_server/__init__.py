"""The tool server and policy engine (spec C2, 10.4, 10.5, 8.11.2).

- `identity`: callers and the 14.2 profile table.
- `policy_engine`: allow, deny or ask the gate.
- `lanes`: admission and queues for the ``development`` and ``operations`` lanes.
- `scratch`: per-task scratch folders for personal-data jobs.
- `containers`: the container body, the Docker client and the runner.
- `server`: the MCP endpoint, auditing and the Phase 3 handlers (``fs.*`` and ``exec.run``).
"""
