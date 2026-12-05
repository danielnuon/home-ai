"""Command line: ``serve`` runs the daemon, ``verify`` checks a log, ``repair`` cuts a torn tail."""

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from aiplatform.audit_logger.chain import Anchor, verify_file
from aiplatform.audit_logger.log import AuditLog, RepairRefusedError, repair_torn_tail
from aiplatform.audit_logger.server import AuditQuery, AuditWriter, default_paths
from aiplatform.ipc import JsonLineServer


def _serve(args: argparse.Namespace) -> int:
    log = AuditLog(args.log)
    query = JsonLineServer(args.query_socket, AuditQuery(log).handle)
    query.start_in_thread()
    JsonLineServer(args.write_socket, AuditWriter(log).handle).serve_forever()
    return 0


def _verify(args: argparse.Namespace) -> int:
    anchor = Anchor.parse(args.anchor) if args.anchor else None
    result = verify_file(args.log, anchor)
    sys.stdout.write(json.dumps(asdict(result)) + "\n")
    return 0 if result.ok else 1


def _repair(args: argparse.Namespace) -> int:
    try:
        record = repair_torn_tail(args.log)
    except RepairRefusedError as exc:
        sys.stderr.write(f"repair refused: {exc}\n")
        return 1
    sys.stdout.write(json.dumps(record) + "\n")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Parse the command line and run it; the exit code is 1 when a log does not verify."""
    log, write_socket, query_socket = default_paths()
    parser = argparse.ArgumentParser(prog="aiplatform.audit_logger")
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve")
    serve.add_argument("--log", type=Path, default=log)
    serve.add_argument("--write-socket", type=Path, default=write_socket)
    serve.add_argument("--query-socket", type=Path, default=query_socket)
    verify = commands.add_parser("verify")
    verify.add_argument("log", type=Path)
    verify.add_argument("--anchor", help="SEQ:SHA256 posted off the Mac")
    repair = commands.add_parser("repair", help="cut a torn last line (logger stopped, as root)")
    repair.add_argument("log", type=Path, nargs="?", default=log)
    args = parser.parse_args(argv)
    handlers = {"serve": _serve, "verify": _verify, "repair": _repair}
    return handlers[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
