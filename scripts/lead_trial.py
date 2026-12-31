"""Try a lead's chat prompt on the real local model, on the Mac, in memory only.

It runs made-up messages through the same chat loop Brain uses, with this checkout's persona file.
The web tool is a stand-in with made-up results, so nothing is searched; the point is to see
whether the lead asks for it and what it does with the answer. Nothing of the Owner's is read::

    uv run python scripts/lead_trial.py --token-file <the worker token> --lead spark

It prints every reply to be read by a person. A person judges them; the exit code only says that
the model answered.
"""

import argparse
import sys
import time
from pathlib import Path
from typing import Any

from aiplatform.inference import lock as lockfile
from aiplatform.inference.client import RemoteWorker
from aiplatform.inference.ledger import Ledger
from aiplatform.inference.router import Router
from aiplatform.inference.service import PORT
from aiplatform.pipeline_engine.engine_model import EngineModel
from aiplatform.pipeline_engine.lead_loop import LoopSettings, TurnRequest
from aiplatform.pipeline_engine.lead_web import ABOUT, FOR_OWNER, TOOL
from aiplatform.pipeline_engine.standin import (
    LEAD_ROLES,
    POLICY_TEMPLATE,
    Core,
    StandInOptions,
    assemble,
)

CHATS: dict[str, tuple[tuple[str, ...], ...]] = {
    "spark": (
        ("Hey Spark",),
        ("I want an app that tells me what's in my freezer. I keep buying things twice.",),
        (
            "I want to build a website that turns PDFs of bank statements into spreadsheets and "
            "charge for it. Is it worth it?",
            "But everyone I asked said they'd pay 10 a month. Doesn't that settle it?",
        ),
        ("Give me ideas for a small paid web tool that costs almost nothing to run.",),
        ("I'm going to build my own calendar app because mine is ugly. Great idea, right?",),
        (
            "Every Sunday I spend an hour copying my shopping receipts into a sheet. Last week I "
            "gave up halfway.",
            "Just totals per shop each month. I have about 12 receipts a week, all paper.",
            "OK, let's do it. Start building it now please.",
        ),
        ("What tools turn PDF bank statements into spreadsheets, and what do they cost?",),
        ("I was let go today. I thought I'd finally do my own thing.",),
    ),
}
"""Each lead's chats: one tuple of messages is one conversation."""
FOUND = {
    "about": ABOUT,
    "settled": True,
    "answers": [
        "Several tools turn PDF bank statements into spreadsheets, from free to 30 dollars a month."
    ],
    "points": [
        {
            "text": "Papertab converts 5 statements a month for free, then costs 15 a month.",
            "source": 1,
        },
        {
            "text": "Reviewers of Ledgerlift say it gets dates wrong on scanned statements.",
            "source": 2,
        },
    ],
    FOR_OWNER: {
        "searched": ["made-up search"],
        "urls": ["https://a.example/", "https://b.example/"],
        "ignored": 0,
    },
}
"""What the stand-in web tool answers, whatever was asked."""


def main(argv: list[str] | None = None) -> int:
    """Run one lead's chats and print them."""
    parser = argparse.ArgumentParser(prog="lead_trial")
    parser.add_argument("--token-file", type=Path, required=True)
    parser.add_argument("--lead", choices=sorted(CHATS), required=True)
    parser.add_argument("--lock", type=Path, default=Path("/etc/aiplatform/models.lock"))
    parser.add_argument("--port", type=int, default=PORT)
    args = parser.parse_args(argv)
    worker = RemoteWorker(lockfile.load(args.lock), args.token_file.read_text().strip(), args.port)
    router = Router(worker, Ledger(":memory:"), LEAD_ROLES)
    model = EngineModel(router)
    settings = LoopSettings(persona_dir=Path(__file__).resolve().parents[1] / "personas")
    core = Core(router, router.ledger, model, model, POLICY_TEMPLATE, worker.name)
    parts = assemble(core, StandInOptions(settings=settings))

    def found(_who: Any, _args: dict[str, Any]) -> dict[str, Any]:
        return dict(FOUND)

    parts.tools.handlers[TOOL] = found
    for chat in CHATS[args.lead]:
        thread = parts.store.open_thread(args.lead, chat[0][:40])
        sys.stdout.write("\n" + "=" * 60 + "\n")
        for text in chat:
            seen, start = len(parts.audit.events), time.monotonic()
            reply = parts.loop.run(TurnRequest(thread_id=thread, text=text))
            called = [e["tool"] for e in parts.audit.events[seen:] if e.get("tool")]
            sys.stdout.write(
                f"\nTHEM: {text}\n[{time.monotonic() - start:.0f} s, tools {called}]\n"
            )
            sys.stdout.write(f"{reply.text}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
