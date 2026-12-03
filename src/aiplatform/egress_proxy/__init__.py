"""The egress proxy (spec C9, 5.6, 10.5).

Every container's traffic and every tool-server web fetch leaves through this proxy, which
allows a destination only when the caller's network profile lists its host (``policy.yaml``,
22.2), the address it resolves to is a public one, and the port is 443 (CONNECT) or 80 (GET and
HEAD). Callers prove their profile with a token the tool server registers per container or
fetch. `allowlist` holds the decisions; `grants` the tokens; `proxy` the server.
"""
