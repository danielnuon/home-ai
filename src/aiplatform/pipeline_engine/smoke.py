"""The on-Mac check that chat reaches the real model (R-28, R-42), run by the installer's Phase 2.

It sends two lead calls through the same router, client and worker service Brain uses: a plain
question, which must come back as words, and one that needs a tool, which must come back as a
``work.status`` call parsed from the model's chat template. Nothing is written but an in-memory
ledger. Exit 0 when both pass, 1 with the reason otherwise::

    python -m aiplatform.pipeline_engine.smoke --token-file /var/lib/aiplatform/portal/worker.token
"""

import argparse
import sys
import time
from pathlib import Path

from aiplatform.inference import lock as lockfile
from aiplatform.inference.client import RemoteWorker
from aiplatform.inference.ledger import Ledger
from aiplatform.inference.router import Router
from aiplatform.inference.service import PORT
from aiplatform.inference.worker import EngineUnavailable
from aiplatform.pipeline_engine.engine_model import EngineModel
from aiplatform.pipeline_engine.lead_loop import role_prompt
from aiplatform.pipeline_engine.model import Prompt
from aiplatform.pipeline_engine.standin import LEAD_ROLES
from aiplatform.pipeline_engine.tools import LEAD_TOOLS


def _prompt(session: str, turns: list[tuple[str, str]]) -> Prompt:
    return Prompt(
        lead="Atlas",
        session_id=session,
        role_prompt=role_prompt("Atlas", "Chief of Staff"),
        tools=sorted(LEAD_TOOLS),
        recent_turns=turns,
    )


def check(model: EngineModel) -> list[str]:
    """Problems found; empty when chat works end to end."""
    problems = []
    start = time.monotonic()
    # Both calls share one session, so the second reuses the first's prompt cache from another
    # request thread, as a real chat's second turn does.
    session = f"smoke-{time.time_ns()}"
    hello = "Say hello in one short sentence."
    words = model.reply(_prompt(session, [("owner", hello)]))
    seconds = time.monotonic() - start
    if words.tool is not None or not words.text.strip():
        problems.append(f"a plain question got no words back ({words})")
    else:
        sys.stdout.write(f"  words in {seconds:.1f} s: {words.text[:80]!r}\n")
    ask = "Which conversation threads are open right now? Check, don't guess."
    tool = model.reply(_prompt(session, [("owner", hello), ("lead", words.text), ("owner", ask)]))
    if tool.tool != "work.status":
        problems.append(f"a question that needs work.status got {tool.tool or tool.text[:80]!r}")
    else:
        sys.stdout.write("  tool call parsed: work.status\n")
    return problems


def main(argv: list[str] | None = None) -> int:
    """Wait for the worker to answer, then run the two calls."""
    parser = argparse.ArgumentParser(prog="python -m aiplatform.pipeline_engine.smoke")
    parser.add_argument("--token-file", type=Path, required=True)
    parser.add_argument("--lock", type=Path, default=Path("/etc/aiplatform/models.lock"))
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--wait", type=float, default=180.0, help="seconds to wait for the worker")
    args = parser.parse_args(argv)
    worker = RemoteWorker(lockfile.load(args.lock), args.token_file.read_text().strip(), args.port)
    deadline = time.monotonic() + args.wait
    while True:
        try:
            status = worker.status()
            break
        except EngineUnavailable as exc:
            if time.monotonic() > deadline:
                sys.stderr.write(f"the MLX worker did not answer: {exc}\n")
                return 1
            time.sleep(2)
    sys.stdout.write(f"  worker: mode {status['mode']}, loaded {', '.join(status['loaded'])}\n")
    problems = check(EngineModel(Router(worker, Ledger(":memory:"), LEAD_ROLES)))
    for problem in problems:
        sys.stderr.write(f"  {problem}\n")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
