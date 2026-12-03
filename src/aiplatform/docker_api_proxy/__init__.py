"""The Docker API proxy (spec C13, 10.5, 5.4).

The tool server reaches Docker only through this proxy's socket, which forwards an allowlist of
Docker API calls to Colima's socket and refuses privileged containers, host networking, device
access, mounts outside ``work/`` and ``cache/``, and every container that does not carry its
class's limits and lane. `rules` holds the decisions as pure functions; `proxy` is the server.
"""
