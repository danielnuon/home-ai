"""Brain's start-up configuration, read once from the environment.

Fails closed: anything missing or contradictory stops the server at start-up with a plain reason,
rather than starting with a weaker default (spec 17.16, "Fail closed").
"""

import os
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8406
"""Brain's port from spec 7.6. `tailscale serve` publishes it to the tailnet; nothing else does."""

OWNER_TIME_ZONE = ZoneInfo("America/Los_Angeles")
"""The Owner's time zone for greetings and quiet hours. It mirrors `timezone` in schedule.yaml
(spec 22.6) until Brain reads that file, which arrives with the real scheduler."""

WEB_DIST = Path(__file__).parent / "web" / "dist"
"""Where `npm run build` puts the front end. Served as static files when present."""


class ConfigError(Exception):
    """The environment asks for something Brain cannot safely do."""


@dataclass(frozen=True)
class Config:
    """Validated start-up settings.

    Attributes:
        backends: "mock", or "gate" for the real approval gate with mocks for the rest
            (spec 24.1, Phase 4).
        dev_identity: When true, requests need no Tailscale identity header. Allowed only with
            mock backends on the loopback address, for local development and tests.
        owner_login: The Owner's Tailscale login. Requests must carry it in the
            `Tailscale-User-Login` header that `tailscale serve` sets (spec 6.2).
        host: Address to bind.
        port: Port to bind.
        web_dist: Directory of built front-end files.
        gate_socket: The real approval gate's socket, used when `backends` is "gate".
        engine: "mock"; "standin" to run web chat and the Models page on the pipeline engine
            in-process on the Phase 2 stand-in model (Phase 5, decision 217); or "local" for the
            installed Brain, whose chat runs on the real model through the MLX worker (R-28).
        data: "mock" for the fixture world (development, tests, the preview), or "live" for the
            installed Brain, which shows no fixture data and flags unbuilt pages (decision 222).
        engine_dir: Where the "local" engine keeps ``tasks.db``, ``ledger.db`` and the worker
            token.
        ops: "mock", or "socket" to read Schedule, Services, System and Backups from the
            scheduler daemon and the watchdog (Phase 8, decision 223).
        ops_socket: The scheduler daemon's socket, used when `ops` is "socket".
        queue_export: The local task queue's export for the Local agents page (decision 230).
        vault_socket: The ``aivault`` service's socket, for the vault pages on live data.
        build_export: Optional path to write a build export file at startup.
        build_commit_file: Path to the commit file for the current release.
    """

    backends: str
    dev_identity: bool
    owner_login: str | None
    host: str
    port: int
    web_dist: Path
    gate_socket: Path = Path("/var/aiplatform/run/gate/gate.sock")
    engine: str = "mock"
    data: str = "mock"
    engine_dir: Path = Path("/var/lib/aiplatform/portal")
    ops: str = "mock"
    ops_socket: Path = Path("/var/aiplatform/run/ops.sock")
    queue_export: Path = Path("/var/aiplatform/localqueue/queue.json")
    vault_socket: Path = Path("/var/aiplatform/aivault/aivault.sock")
    build_export: Path | None = None
    build_commit_file: Path = Path("/opt/aiplatform/current/COMMIT")


ENGINES = ("mock", "standin", "local")


def load_config(env: dict[str, str] | None = None) -> Config:
    """Read and check `BRAIN_*` variables.

    Args:
        env: The environment to read; defaults to `os.environ`.

    Returns:
        The checked configuration.

    Raises:
        ConfigError: A backend that is not built yet or an unknown engine was asked for, the
            dev identity was asked for outside the mock on loopback, or no Owner login was given
            without it.
    """
    env = dict(os.environ) if env is None else env
    config = Config(
        backends=env.get("BRAIN_BACKENDS", "mock"),
        dev_identity=env.get("BRAIN_DEV_IDENTITY", "0") == "1",
        owner_login=env.get("BRAIN_OWNER_LOGIN") or None,
        host=env.get("BRAIN_HOST", DEFAULT_HOST),
        port=int(env.get("BRAIN_PORT", str(DEFAULT_PORT))),
        web_dist=Path(env.get("BRAIN_WEB_DIST", str(WEB_DIST))),
        gate_socket=Path(env.get("BRAIN_GATE_SOCKET", "/var/aiplatform/run/gate/gate.sock")),
        engine=env.get("BRAIN_ENGINE", "mock"),
        data=env.get("BRAIN_DATA", "mock"),
        engine_dir=Path(env.get("BRAIN_ENGINE_DIR", "/var/lib/aiplatform/portal")),
        ops=env.get("BRAIN_OPS", "mock"),
        ops_socket=Path(env.get("BRAIN_OPS_SOCKET", "/var/aiplatform/run/ops.sock")),
        queue_export=Path(env.get("BRAIN_QUEUE_EXPORT", "/var/aiplatform/localqueue/queue.json")),
        vault_socket=Path(env.get("BRAIN_VAULT_SOCKET", "/var/aiplatform/aivault/aivault.sock")),
        build_export=Path(env["BRAIN_BUILD_EXPORT"]) if env.get("BRAIN_BUILD_EXPORT") else None,
        build_commit_file=Path(
            env.get("BRAIN_BUILD_COMMIT_FILE", "/opt/aiplatform/current/COMMIT"),
        ),
    )
    if config.ops not in ("mock", "socket"):
        raise ConfigError("BRAIN_OPS is mock, or socket for the scheduler daemon.")
    if config.data not in ("mock", "live"):
        raise ConfigError("BRAIN_DATA is mock, or live for the installed Brain.")
    if config.data == "live" and config.dev_identity:
        raise ConfigError("BRAIN_DEV_IDENTITY=1 is allowed only with mock data.")
    if config.engine not in ENGINES:
        raise ConfigError(f"BRAIN_ENGINE must be one of {', '.join(ENGINES)}.")
    if config.backends not in ("mock", "gate"):
        raise ConfigError(
            "BRAIN_BACKENDS is mock, or gate for the real approval gate. Other real backends "
            "arrive with their build phases (24.1)."
        )
    if config.dev_identity and config.host != DEFAULT_HOST:
        raise ConfigError("BRAIN_DEV_IDENTITY=1 is allowed only on 127.0.0.1.")
    if config.dev_identity and config.backends != "mock":
        raise ConfigError("BRAIN_DEV_IDENTITY=1 is allowed only with mock backends.")
    if not config.dev_identity and not config.owner_login:
        raise ConfigError("Set BRAIN_OWNER_LOGIN to the Owner's Tailscale login.")
    return config
