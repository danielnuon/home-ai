"""What Wayfinder knows about each page before anyone asks (spec v2 §14, stage W1).

The panel opens with these facts, and each question to the model carries them, so "What is this
page for?" is answered from the code and not from a guess. Three parts: what a person wrote here
(what the page is for and what can be done on it), whether the page is built (worked out by
`build.derive`), and what waits for the Owner there, as a count from the page's own source.

Nothing private is in them: no title, name or amount from a page, only how many things wait.

A button's name stands in “curly quotes”; `tests/control_center/test_guide_pages.py` checks that
the front end has it, so a renamed button can't leave a wrong instruction behind.
"""

from dataclasses import dataclass

from control_center.backends.errors import BackendError
from control_center.backends.protocols import Backends
from control_center.build import AREAS, Area, PageStates, Status
from control_center.contract.shell import GuidePage


@dataclass(frozen=True)
class _About:
    """What a person says about one page: its name, purpose and what can be done on it."""

    name: str
    purpose: str
    can: tuple[str, ...]
    area: str = ""
    """The `Area.path` whose build state counts, when it isn't the page's own path."""


PAGES: dict[str, _About] = {
    "/": _About(
        "Today",
        "Everything that matters now, in one place: approvals, your day, the agents' work and how "
        "the Mac is doing.",
        ("Press a widget to open the page behind it.",),
    ),
    "/approvals": _About(
        "Approvals",
        "Actions that wait for your yes. Nothing is approved by waiting.",
        ("Press a card to see exactly what will happen.", "“Approve” or “Deny” it."),
    ),
    "/chat": _About(
        "Chat",
        "Talk with Atlas and the other leads. They run on this Mac.",
        (
            "Start a “New chat”, or open an earlier one from the list.",
            "Press “Remember” on a message of yours to save it as a note.",
        ),
    ),
    "/areas": _About(
        "Areas",
        "Your notes by part of life: projects, tasks, what is due and what is waiting.",
        ("Open an area to see its notes, and a note to read it.",),
    ),
    "/notes": _About("Note", "One note from your vault.", (), area="/areas"),
    "/capture": _About(
        "Quick notes",
        "Write something down now and sort it later.",
        ("Type a note and save it.",),
    ),
    "/personal": _About(
        "Personal",
        "Your household's errands, appointments and paperwork, and the daily and weekly briefs.",
        ("Open a brief to read it.",),
    ),
    "/finance": _About(
        "Finance",
        "Accounts, statements and monthly figures. It only reads: it never pays or moves money.",
        ("Choose whose finances you see at the top.",),
    ),
    "/agents": _About(
        "Jobs",
        "What the coding agents are building, what they finished and what needs a look.",
        ("Press a job to see its steps.", "Press “New work” to describe something to build."),
    ),
    "/idea-chats": _About(
        "New work",
        "Turns a loose idea into a request the agents can build.",
        ("Describe the idea, answer a few questions, then confirm the framed version.",),
    ),
    "/build-progress": _About(
        "System build",
        "Where the build of this platform stands and what comes next.",
        ("Press a part to see its tasks.",),
        area="/agents",
    ),
    "/decisions": _About(
        "Decisions",
        "Why the agents did what they did: the reason each job step gave.",
        ("Search the reasons, or filter them by job.",),
    ),
    "/personas": _About(
        "Personas",
        "Who each AI role is, what it is told and what it may touch. It only reads.",
        ("Press a persona to read its instructions and its tools.",),
    ),
    "/system": _About(
        "System",
        "How the Mac is doing: memory, heat, drives and the loaded models.",
        (),
    ),
    "/services": _About(
        "Services",
        "The background programs the platform runs on, and whether each is up.",
        ("“Restart” one that is stuck.",),
    ),
    "/schedule": _About(
        "Schedule",
        "Jobs that run at set times, such as the daily brief and the backup.",
        ("Press “Run now” to run a job early.",),
    ),
    "/backups": _About(
        "Backups",
        "Whether your data was copied last night, and whether a test restore worked.",
        (),
    ),
    "/models": _About("Models", "The AI models on this Mac and what each is used for.", ()),
    "/media": _About("Media", "Pictures made on this Mac.", ("“Make a picture” from words.",)),
    "/connections": _About("Connections", "The accounts and apps Brain may use.", ()),
    "/maintenance": _About("Maintenance", "Faults found in what is already built.", ()),
    "/security": _About(
        "Security",
        "Who and what can act here: passkeys, signed-in devices, workspaces and refused calls.",
        ("“Add passkey” for another device.",),
    ),
    "/updates": _About(
        "Updates",
        "New versions of the platform that passed their checks.",
        ("Read what changed, then “Install” with your passkey.",),
    ),
    "/search": _About("Search", "Finds words in your past chats and notes.", ()),
    "/trash": _About("Recently deleted", "Deleted things, kept for 30 days.", ()),
    "/voice": _About("Voice", "Speak to Brain and hear replies, on this Mac only.", ()),
    "/settings": _About(
        "Settings",
        "How the platform behaves, and the hard limits that change only at the desk.",
        ("Find a setting by name.",),
    ),
    "/more": _About("More", "Every page that isn't in the bar at the bottom.", ()),
}
"""By page address. A page not here gets its name and state from `build.AREAS`."""


def _owner(path: str, known: list[str]) -> str:
    """The longest of `known` that is `path` or a parent of it, or blank."""
    fits = [k for k in known if path == k or (k != "/" and path.startswith(f"{k}/"))]
    return max(fits, key=len, default="")


def _count(number: int, one: str, many: str) -> str:
    """`number` things wait, in words; blank for none."""
    return "" if number == 0 else f"1 {one}" if number == 1 else f"{number} {many}"


def _approvals(backends: Backends) -> str:
    """The approval cards that wait."""
    waiting = sum(1 for card in backends.gate.list_approvals() if card.state == "pending")
    return _count(waiting, "approval waits for you.", "approvals wait for you.")


def _requests(backends: Backends) -> str:
    """The requests whose requirements wait for the Owner."""
    listed = backends.requests.overview()
    if not listed.available:
        raise BackendError(listed.problem)
    waiting = sum(1 for row in listed.requests if row.state == "wait_owner")
    return _count(
        waiting,
        "request waits for you to approve its requirements.",
        "requests wait for you to approve their requirements.",
    )


def _update(backends: Backends) -> str:
    """Whether a new version waits. A watcher that failed or never ran is not "none waits"."""
    found = backends.releases.overview()
    if found.available:
        if found.available.needs_desk:
            return "A new version waits. It has to be installed at the desk."
        return "A new version is ready to install."
    if found.check_error or found.checked_at is None:
        raise BackendError(found.check_error or "never checked")
    return ""


NOTHING = "Nothing here waits for you."
UNKNOWN = "Brain couldn't check what waits for you here."
IN_PART = "Brain couldn't check everything, so more may wait."


def _all_waits(backends: Backends) -> str:
    """Every count for Today. One source that fails is said and doesn't hide the others."""
    found: list[str] = []
    failed = 0
    sources = (_approvals, _requests, _update)
    for source in sources:
        try:
            found.append(source(backends))
        except (BackendError, OSError):
            failed += 1
    known = " ".join(part for part in found if part)
    if failed:
        return f"{known} {IN_PART}" if known else UNKNOWN
    return known or NOTHING


def _waits(page: str, backends: Backends) -> str | None:
    """What waits for the Owner on `page`, or None when Brain keeps no count for it."""
    try:
        if page == "/approvals":
            return _approvals(backends) or NOTHING
        if page in ("/agents", "/idea-chats"):
            return _requests(backends) or NOTHING
        if page == "/updates":
            return _update(backends) or NOTHING
        if page == "/":
            return _all_waits(backends)
    except (BackendError, OSError):
        return UNKNOWN
    return None


def _missing(area: Area, note: str) -> str:
    """What `build.derive` added to a partly built page's note."""
    return note.removeprefix(area.note).strip()


def guide_page(path: str, states: PageStates | None, backends: Backends) -> GuidePage:
    """What is true about the page at `path` now.

    Args:
        path: The address on screen, such as `/areas/home`.
        states: Every page's build state, or None on sample data, where all count as built.
        backends: Where the counts come from.

    Returns:
        The facts, in words the panel shows as they are.
    """
    page = _owner(path, list(PAGES))
    about = PAGES.get(page)
    area_path = (about.area if about else "") or _owner(path, [a.path for a in AREAS]) or page
    area = next((a for a in AREAS if a.path == area_path), None)
    status: Status = "built"
    note = ""
    if states is not None and area is not None:
        status, note = states.statuses[area.path]
    name = about.name if about else area.name if area else "This page"
    return GuidePage(
        page=path,
        name=name,
        status=status,
        about=about.purpose if about else area.note if area else "",
        missing=_missing(area, note) if area and status == "partial" else "",
        can=list(about.can) if about and status != "not_built" else [],
        waits=_waits(page, backends) if status != "not_built" else None,
        can_ask=states is None or states.blocked("POST", "/guide/ask") is None,
    )
