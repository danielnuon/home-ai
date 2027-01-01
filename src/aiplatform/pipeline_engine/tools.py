"""The leads' tools: platform tools only, each call through the tool server (spec 10.3, 14.4).

A lead's loop offers exactly the tools in ``LEAD_TOOLS`` that its profile and the policy ceiling
also allow, so there is no shell, file, browser, scheduler or skill-marketplace tool to disable:
a name outside that list is answered "no such tool" by the loop and never reaches the tool server.
Every offered call goes through ``ToolServer.call``, which decides, audits and runs it, exactly as
for a sub-agent. In Phase 5 the leads answer on test data with read-only platform tools (24),
plus ``work.propose_resolution``, which the engine checks before it resolves anything (15.8.7).
Atlas also reads the Owner's public and internal notes through the vault service (`lead_notes`).
"""

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from aiplatform.pipeline_engine.build_view import BuildReport, answer
from aiplatform.pipeline_engine.calc import work_out
from aiplatform.pipeline_engine.detail import render_threads, thread_label
from aiplatform.pipeline_engine.store import WorkStore
from aiplatform.tool_server.identity import DataClass, Identity
from aiplatform.tool_server.server import ToolServer

LEAD_TOOLS = frozenset(
    {
        "platform.describe",
        "platform.status",
        "directory.search",
        "directory.profile",
        "work.status",
        "pipeline.status",
        "cost.status",
        "work.propose_resolution",
        "web.lookup",
        "notes.list",
        "notes.read",
        "notes.search",
        "calc.run",
        "chats.search",
    }
)
"""Everything a lead may call. File, Git, exec and other personal tools are absent. The notes tools
only read, and only Atlas's profile has them.
``web.lookup`` is the only web tool, for Atlas and Spark, and takes no arguments."""

BRANCH_MARK = "branch.outside"
"""The name of the empty tool turn a branch gets when its chat had read outside text. No tool has
it. The mark must stay when the first chat is deleted for good."""
OUTSIDE_TOOLS = frozenset(
    {
        "web.lookup",
        "web.research",
        "browser.task",
        "mail.read",
        "mail.search",
        "chats.search",
        BRANCH_MARK,
    }
)
"""Tools whose results come from outside; what they return must never start build work.
A chat search counts too: an older chat may repeat what a web page said."""


def _schema(description: str, **properties: str) -> dict[str, Any]:
    """A tool definition in the chat template's ``tools`` form; every argument is a string."""
    return {
        "description": description,
        "parameters": {
            "type": "object",
            "properties": {k: {"type": "string", "description": v} for k, v in properties.items()},
            "required": [],
        },
    }


TOOL_SCHEMAS: dict[str, dict[str, Any]] = {
    "platform.describe": _schema(
        "Facts about how this platform is set up: the model pool, cloud use, Discord, the build "
        "phase.",
        topic="Optional: pool, cloud, discord or phase.",
    ),
    "platform.status": _schema("The model pool now: its mode, the loaded models, the engine."),
    "directory.search": _schema(
        "Find people on the AI team by name or title.", query="Words to look for."
    ),
    "directory.profile": _schema("One team member's profile.", id="Their id, such as atlas."),
    "work.status": _schema("Open conversation threads and how many are in each state."),
    "pipeline.status": _schema(
        "The build of this platform: what the coding agents are doing, what waits, "
        "what is stuck, what needs the Owner, and the plan. Call it for every question "
        "about the build that the last result here doesn't answer. "
        "To say what one task is, how it stands or why it failed, call it with view item "
        "and the task's id, even for an id you don't know.",
        view="overview; running (what the agents are building now); waiting; review; problems "
        "(stuck work); requests; plan (the steps ahead, not what is being built); or item (one "
        "task or request).",
        item="The id, such as ab1-short-name, for the view item.",
    ),
    "cost.status": _schema("This month's cloud spend and its cap."),
    "work.propose_resolution": _schema(
        "Propose closing this conversation thread once the Owner's question is answered.",
        outcome="answered, lapsed or promoted.",
    ),
    "web.lookup": _schema(
        "Look up something public or current on the web for the Owner's last message: weather, "
        "news, opening hours, prices, scores, facts. It can also read a page the Owner gives a "
        "link to. Use it whenever the answer may have changed or you are not sure, and again for "
        "each follow-up question. It takes no arguments: it reads the Owner's own words. Once per "
        "message.",
    ),
    "notes.list": _schema("What is due soon, overdue or waiting in the Owner's notes."),
    "notes.search": _schema(
        "Find the Owner's notes by words in them.", query="One or two words to look for."
    ),
    "notes.read": _schema(
        "Read one of the Owner's notes.", path="The path that notes.list or notes.search gave."
    ),
    "calc.run": _schema(
        "Work out a sum or a date exactly. Use it for every calculation, also an easy one. "
        "It knows + - * / // % **, round, abs, min, max, sqrt, days(from, to), add_days(date, "
        "n) and weekday(date). Write 15% of 80 as 0.15 * 80.",
        line='One line, such as 0.18 * 64.50 or days("2026-12-31", "2027-04-15").',
    ),
    "chats.search": _schema(
        "Find what you and the Owner said in earlier chats. Use it when they refer to "
        "something from before that isn't in this chat.",
        words="One to three words to look for.",
    ),
}
"""What the model is told about each lead tool (R-42); the tool server still decides each call."""


@dataclass(frozen=True)
class Lead:
    """A lead the Owner talks to: its id in Chat, name, title and permission profile (14.2).

    ``persona`` names the ``personas/<id>.md`` whose prompt the lead speaks from in chat; a lead
    without one gets the short built-in prompt. Its grants don't apply here: ``LEAD_TOOLS`` does.
    """

    id: str
    name: str
    title: str
    profile: str
    persona: str = ""


LEADS: dict[str, Lead] = {
    lead.id: lead
    for lead in (
        Lead("atlas", "Atlas", "Chief of Staff", "P01", "po-1-atlas"),
        Lead("spark", "Spark", "Ideation Lead", "P02", "idea-1-spark"),
        Lead("foreman", "Foreman", "Development Lead", "P03", "gov-3-foreman"),
        Lead("custodian", "Custodian", "Maintenance Lead", "P04", "mnt-1-custodian"),
        Lead("wayfinder", "Wayfinder", "Platform Guide", "P05", "gov-6-wayfinder"),
    )
}

PLATFORM_FACTS = {
    "pool": "The model pool holds the conversation model and embeddings; 42GB at most (8.3).",
    "cloud": "Every call runs locally; cloud providers are off and spend is $0 (3.6, 9.3).",
    "front_end": "Brain is the only front end, on the phone and at the desk.",
    "approvals": "Writes and outside actions wait for the Owner's approval in Brain; "
    "irreversible ones need a passkey.",
    "jobs": "Coding jobs run a few at a time on the local model in a container "
    "without a network, and show on the Jobs page.",
    "updates": "The Owner installs new versions from the Updates page with a passkey.",
    "status": "What is built and what comes next is on the System build page.",
}
"""Fixed facts for ``platform.describe``; live values come from ``platform.status``."""


def identity_for(
    lead: Lead, session: dict[str, Any], thread: dict[str, Any], turn: str = ""
) -> Identity:
    """The tool server identity of a lead session: its profile, cut down to platform tools.

    Args:
        lead: The lead.
        session: Its session's row.
        thread: The thread's row.
        turn: The Owner's message being answered; a web lookup reads the chat up to it.

    Returns:
        The identity.
    """
    restricted = thread["data_class"] == "restricted"
    return Identity(
        agent=lead.name,
        profile=lead.profile,
        workspace="/var/aiplatform/data/work/.leads",
        workspace_class=DataClass.RESTRICTED if restricted else DataClass.INTERNAL,
        clearance=DataClass.RESTRICTED if lead.id == "atlas" else DataClass.INTERNAL,
        principals=frozenset({"owner"}),
        tools=LEAD_TOOLS,
        task=session["id"],
        lane="operations",
        seen_restricted=restricted,
        extra={"thread": thread["id"], "detail_level": session["detail_level"], "turn": turn},
    )


class PlatformTools:
    """The handlers for ``LEAD_TOOLS``, registered on the tool server, answering from test data.

    Each result is rendered at the calling session's detail level before the lead sees it, so a
    session whose replies go to Discord never receives content above its level (15.8.8).
    """

    def __init__(
        self,
        store: WorkStore,
        status: Callable[[], dict[str, Any]],
        build: Callable[[], BuildReport] | None = None,
    ) -> None:
        """Answer from ``store``, from ``status``, and from ``build``."""
        self.store = store
        self.status = status
        self.build = build

    def register(self, server: ToolServer) -> None:
        """Add the handlers to ``server``; it still decides and audits every call."""
        server.handlers.update(
            {
                "platform.describe": self._describe,
                "platform.status": self._status,
                "directory.search": self._directory,
                "directory.profile": self._profile,
                "work.status": self._work_status,
                "pipeline.status": self._build_status,
                "cost.status": self._cost,
                "work.propose_resolution": self._propose,
                "calc.run": self._calc,
            }
        )

    @staticmethod
    def _level(who: Identity) -> str:
        return who.extra.get("detail_level", "full")

    def _describe(self, _who: Identity, args: dict[str, Any]) -> dict[str, Any]:
        topic = str(args.get("topic", "")).lower()
        hits = {
            k: v
            for k, v in PLATFORM_FACTS.items()
            if not topic or k.replace("_", " ") in topic or (len(topic) >= 3 and topic in k)
        }
        return {"facts": list(hits.values()) or list(PLATFORM_FACTS.values())}

    def _status(self, _who: Identity, _args: dict[str, Any]) -> dict[str, Any]:
        return self.status()

    def _build_status(self, who: Identity, args: dict[str, Any]) -> dict[str, Any]:
        if self.build is None:
            raise ValueError("there is no build report here")
        result = answer(
            self.build(),
            str(args.get("view") or "overview"),
            str(args.get("item") or ""),
        )
        if self._level(who) != "full":
            return {"counts": result.get("counts", {})}
        return result

    def _directory(self, _who: Identity, args: dict[str, Any]) -> dict[str, Any]:
        query = str(args.get("query", "")).lower()
        found = [
            {"name": lead.name, "title": lead.title}
            for lead in LEADS.values()
            if not query or query in f"{lead.name} {lead.title}".lower()
        ]
        return {"employees": found}

    def _profile(self, _who: Identity, args: dict[str, Any]) -> dict[str, Any]:
        lead = LEADS.get(str(args.get("id", "")).lower())
        if lead is None:
            raise ValueError("no such employee")
        return {"name": lead.name, "title": lead.title, "profile": lead.profile}

    def _work_status(self, who: Identity, _args: dict[str, Any]) -> dict[str, Any]:
        level = self._level(who)
        threads = [t for t in self.store.threads() if t["state"] not in ("resolved", "archived")]
        counts = Counter(t["state"] for t in threads)
        return {"counts": dict(counts), "threads": render_threads(threads, level)}

    def _cost(self, _who: Identity, _args: dict[str, Any]) -> dict[str, Any]:
        return {"month_usd": 0, "cap_usd": 0, "cloud": "off"}

    def _propose(self, who: Identity, args: dict[str, Any]) -> dict[str, Any]:
        """Record the lead's proposal; the engine applies it after the turn (15.8.7)."""
        thread = self.store.thread(who.extra["thread"])
        if thread is None:
            raise ValueError("no such thread")
        outcome = str(args.get("outcome", "answered"))
        if outcome not in ("answered", "lapsed", "promoted"):
            raise ValueError(f"{outcome} is not an outcome of a conversation thread")
        return {"proposed": outcome, "thread": thread_label(thread, self._level(who))}

    def _calc(self, _who: Identity, args: dict[str, Any]) -> dict[str, Any]:
        return {"result": work_out(str(args.get("line", "")))}
