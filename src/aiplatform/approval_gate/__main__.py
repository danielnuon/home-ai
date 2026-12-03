"""`aigate`: the gate daemon and the desk commands (spec 7.4, 11.7, 13.6).

`serve` runs the daemon as `aigate`. Every other command runs at the desk with `sudo`, so macOS
asks for the administrator password, and talks to the running gate as root:

- `desk-code`: print the one-time code that enrolls the first passkey (OI-10).
- `step-up-reset`: forget every passkey and the authenticator, when both factors are lost.
- `totp-enroll`: make a new authenticator secret, store it in the keychain, print its URI.
- `keys-init`: make the gate's signing key; the public half goes to `/etc/aiplatform`.
- `stop-all`, `resume-all`, `approve <id>`, `deny <id>`: the desk's own front end.
"""

import argparse
import sys
import time
from pathlib import Path

from aiplatform import control_records
from aiplatform.approval_gate import totp
from aiplatform.approval_gate.client import DEFAULT_SOCKET, GateClient, GateRefusedError
from aiplatform.approval_gate.gate import SIGNING_KEY_NAME, Gate, GateParts
from aiplatform.approval_gate.server import GateServer
from aiplatform.approval_gate.settings import HardLimits, load_specs
from aiplatform.approval_gate.store import open_db
from aiplatform.approval_gate.webauthn import RelyingParty
from aiplatform.audit_logger.client import DEFAULT_SOCKET as AUDIT_SOCKET
from aiplatform.audit_logger.client import AuditClient
from aiplatform.ipc import JsonLineServer
from aiplatform.policy import DEFAULT_PATH as POLICY_PATH
from aiplatform.policy import load_policy
from aiplatform.secrets_broker.client import SecretUnavailableError, get_secret
from aiplatform.secrets_broker.store import KeychainStore

PUBLIC_KEY_PATH = Path("/etc/aiplatform/gate-signing.pub")


class BrokerSecrets:
    """The gate's secrets, read through the broker."""

    def get(self, name: str) -> str | None:
        """The secret, or None when the broker does not have it."""
        try:
            return get_secret(name)
        except SecretUnavailableError:
            return None


def _serve(args: argparse.Namespace) -> int:
    parts = GateParts(
        db=open_db(args.db),
        rp=RelyingParty(rp_id=args.rp_id, origin=f"https://{args.rp_id}"),
        specs=load_specs(args.settings),
        limits=HardLimits.from_policy(load_policy(args.policy).raw),
        secrets=BrokerSecrets(),
        audit=AuditClient(AUDIT_SOCKET),
        control_dir=args.control_dir,
        clock=time.time,
    )
    JsonLineServer(args.socket, GateServer(Gate(parts)).handle).serve_forever()
    return 0


def _print(text: str) -> None:
    sys.stdout.write(text + "\n")


def _desk(args: argparse.Namespace) -> int:
    client = GateClient(args.socket)
    command = args.command
    if command == "desk-code":
        _print(f"Desk code (15 minutes, one use): {client.call('desk_code')}")
    elif command == "step-up-reset":
        client.call("reset_step_up")
        _print("Every passkey and the authenticator are forgotten. Enroll them again.")
    elif command == "totp-enroll":
        secret = totp.new_secret()
        KeychainStore().put(totp.SECRET_NAME, secret)
        client.call("enroll_totp")
        _print(f"Scan this in your authenticator app:\n{totp.provisioning_uri(secret)}")
    elif command == "keys-init":
        private, public = control_records.new_signing_key()
        KeychainStore().put(SIGNING_KEY_NAME, private)
        PUBLIC_KEY_PATH.write_text(public + "\n")
        PUBLIC_KEY_PATH.chmod(0o644)
        _print(f"Signing key stored; public key written to {PUBLIC_KEY_PATH}.")
    elif command == "stop-all":
        client.call("stop")
        _print("Stopped.")
    elif command == "resume-all":
        client.call("resume")
        _print("Resumed.")
    else:
        result = client.call("decide", id=args.id, approve=command == "approve")
        _print(f"{args.id}: {result['status']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Parse the command line and run it."""
    parser = argparse.ArgumentParser(prog="aigate")
    parser.add_argument("--socket", type=Path, default=DEFAULT_SOCKET)
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve")
    serve.add_argument("--db", type=Path, default=Path("/var/aiplatform/gate/gate.db"))
    serve.add_argument(
        "--settings", type=Path, default=Path("/etc/aiplatform/settings.defaults.yaml")
    )
    serve.add_argument("--policy", type=Path, default=POLICY_PATH)
    serve.add_argument("--control-dir", type=Path, default=Path("/var/aiplatform/gate/control"))
    serve.add_argument("--rp-id", required=True, help="Brain's tailnet host name")
    for name in (
        "desk-code",
        "step-up-reset",
        "totp-enroll",
        "keys-init",
        "stop-all",
        "resume-all",
    ):
        commands.add_parser(name)
    for name in ("approve", "deny"):
        commands.add_parser(name).add_argument("id")
    args = parser.parse_args(argv)
    if args.command == "serve":
        return _serve(args)
    try:
        return _desk(args)
    except GateRefusedError as error:
        sys.stderr.write(f"aigate: {error}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
