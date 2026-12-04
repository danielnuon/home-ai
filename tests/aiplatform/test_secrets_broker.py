"""Secrets broker: a service gets only its own secrets (spec 10.9; Phase 1 exit, 24.1)."""

import json
import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from aiplatform.ipc import JsonLineServer
from aiplatform.secrets_broker.broker import SecretsBroker
from aiplatform.secrets_broker.client import SecretUnavailableError, get_secret, resolve
from aiplatform.secrets_broker.policy import holders
from aiplatform.secrets_broker.store import MemoryStore
from tests.aiplatform.conftest import RecordingAudit

SECRETS = {
    "assistant.discord_token": "assistant-token-value",
    "gate.totp_secret": "totp-value",
    "mlx.router_token": "mlx-value",
}
NOBODY = 65534


def _serve(sock_dir: Path, accounts: dict[int, str], audit: RecordingAudit) -> Path:
    path = sock_dir / "secrets.sock"
    broker = SecretsBroker(
        MemoryStore(SECRETS),
        owner_account="danny",
        audit=audit,
        user_of=lambda uid: accounts.get(uid, str(uid)),
    )
    server = JsonLineServer(path, broker.handle)
    server.start_in_thread()
    return path


@pytest.fixture
def as_aiagent(sock_dir: Path, audit: RecordingAudit) -> Iterator[Path]:
    """A broker that sees this test process as the Assistant bot's account."""
    yield _serve(sock_dir, {os.getuid(): "aiagent"}, audit)


def test_a_service_gets_its_own_secret_over_the_socket(as_aiagent: Path) -> None:
    """10.9: the holder named for a secret receives it, checked by the socket's peer user ID."""
    assert get_secret("assistant.discord_token", as_aiagent) == "assistant-token-value"


def test_a_service_is_refused_another_services_secret(as_aiagent: Path) -> None:
    """10.9: aiagent asking for the gate's TOTP secret is denied."""
    with pytest.raises(SecretUnavailableError, match="denied"):
        get_secret("gate.totp_secret", as_aiagent)


def test_a_refusal_does_not_reveal_whether_the_secret_exists(as_aiagent: Path) -> None:
    """C10: a non-holder gets the same answer for a missing secret as for an existing one."""
    with pytest.raises(SecretUnavailableError, match="denied"):
        get_secret("gate.no_such_secret", as_aiagent)


def test_every_request_is_audited_without_the_value(
    as_aiagent: Path, audit: RecordingAudit
) -> None:
    """10.10: reads and refusals are recorded by name and decision; values never appear."""
    get_secret("assistant.discord_token", as_aiagent)
    with pytest.raises(SecretUnavailableError):
        get_secret("gate.totp_secret", as_aiagent)

    decisions = [(e["target"], e["decision"]) for e in audit.events]
    assert decisions == [("assistant.discord_token", "allow"), ("gate.totp_secret", "deny")]
    assert all(value not in json.dumps(audit.events) for value in SECRETS.values())


def test_secret_references_in_config_resolve_in_memory(as_aiagent: Path) -> None:
    """10.9: a config value ``secret://<name>`` becomes the secret; other values pass through."""
    assert resolve("secret://assistant.discord_token", as_aiagent) == "assistant-token-value"
    assert resolve("plain value", as_aiagent) == "plain value"


def test_an_unknown_account_and_a_malformed_name_get_nothing() -> None:
    """10.9: only the holders in the policy table, and only well-formed names, are served."""
    broker = SecretsBroker(MemoryStore(SECRETS), user_of=lambda _uid: "stranger")

    assert broker.handle(1, {"op": "get", "name": "assistant.discord_token"})["error"] == "denied"
    assert broker.handle(1, {"op": "get", "name": "../etc"})["error"] == "denied"
    assert broker.handle(1, {"op": "list"})["error"] == "bad_request"


def test_the_policy_matches_the_holder_table_in_10_9() -> None:
    """10.9: each namespace's holders, with the MLX token shared by the router and the Owner."""
    assert holders("gate.signing_key", "danny") == {"aigate"}
    assert holders("egress.anthropic_key", "danny") == {"aiegress"}
    assert holders("mlx.router_token", "danny") == {"aiegress", "danny"}
    assert holders("root.heartbeat_url", "danny") == {"root"}
    assert holders("unknown.thing", "danny") == frozenset()


@pytest.mark.skipif(os.geteuid() != 0, reason="switching user needs root")
def test_two_real_accounts_each_get_only_their_own_secret(
    sock_dir: Path, audit: RecordingAudit
) -> None:
    """Phase 1 exit (peer-ID test): a process running as another user is told apart by uid."""
    path = _serve(sock_dir, {os.getuid(): "aiagent", NOBODY: "aigate"}, audit)
    sock_dir.chmod(0o755)
    src = str(Path(__file__).resolve().parents[2] / "src")
    script = (
        "import sys; from pathlib import Path\n"
        "from aiplatform.secrets_broker.client import get_secret, SecretUnavailableError\n"
        "p = Path(sys.argv[1]); print(get_secret('gate.totp_secret', p))\n"
        "try:\n    get_secret('assistant.discord_token', p)\nexcept SecretUnavailableError as e:"
        "\n    print(e)\n"
    )
    child = subprocess.run(
        [sys.executable, "-c", script, str(path)],
        user=NOBODY,
        env={"PYTHONPATH": src},
        # The installer runs the suite from a root-only temp folder; Python as nobody cannot
        # search an unreadable working directory and fails on import, so start it from /.
        cwd="/",
        capture_output=True,
        text=True,
    )

    assert child.returncode == 0, child.stderr
    assert child.stdout.split() == ["totp-value", "denied"]
    assert get_secret("assistant.discord_token", path) == "assistant-token-value"
