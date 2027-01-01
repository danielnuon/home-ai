"""What a lead did to write a reply, as Brain shows it (decision 270).

Each tool call is one step. Its words come from the tables here and its result from counts alone:
nothing a tool returned is ever shown, so a note or a web page can't put words on the Owner's
screen. The docstrings and constants are the contract.
"""

import json
from typing import Any

from aiplatform.pipeline_engine.store import Turn

WORDS: dict[str, tuple[str, str]] = {
    "calc.run": ("Working it out", "Worked it out"),
    "chats.search": ("Searching your chats", "Searched your chats"),
    "cost.status": ("Checking the spend", "Checked the spend"),
    "directory.profile": ("Looking someone up", "Looked someone up"),
    "directory.search": ("Looking through the team", "Looked through the team"),
    "files.read": ("Reading your files", "Read your files"),
    "notes.list": ("Looking through your notes", "Looked through your notes"),
    "notes.read": ("Reading a note", "Read a note"),
    "notes.search": ("Searching your notes", "Searched your notes"),
    "pipeline.start": ("Starting a build", "Started a build"),
    "pipeline.status": ("Checking the build", "Checked the build"),
    "platform.describe": ("Checking how this is set up", "Checked how this is set up"),
    "platform.status": ("Checking the Mac", "Checked the Mac"),
    "web.lookup": ("Looking on the web", "Looked on the web"),
    "work.propose_resolution": ("Closing this chat", "Closed this chat"),
    "work.status": ("Checking your chats", "Checked your chats"),
}
"""Tool name to what it says while it runs and once it has ended."""
OTHER = ("Using a tool", "Used a tool")
"""For a tool that is not in :data:`WORDS`. Its name is not shown: the model may have made it up."""
CHANGES = frozenset({"work.propose_resolution", "pipeline.start"})
"""The tools that do more than look. A tool that is not in :data:`WORDS` counts as one too."""
COUNTED = {"directory.search": "employees", "work.status": "threads", "pipeline.status": "threads"}
"""Tools whose result is a list worth counting, and the key it stands under."""


def counted(tool: str, text: str) -> str:
    """How many things a tool found, in words.

    Args:
        tool: The tool's name.
        text: The tool turn's stored text, normally JSON.

    Returns:
        ``"3 found"``, or ``"None found"`` for an empty list. Empty when ``tool`` is not in
        :data:`COUNTED`, or ``text`` is not a JSON object with a list under that key. It never
        raises and never holds a word from ``text``.
    """
    if tool not in COUNTED:
        return ""
    key = COUNTED[tool]
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        return ""
    if not isinstance(data, dict):
        return ""
    if key not in data:
        return ""
    value = data[key]
    if not isinstance(value, list):
        return ""
    count = len(value)
    return "None found" if count == 0 else f"{count} found"


def step_view(turn: Turn) -> dict[str, Any]:
    """One tool turn as a step, with the fields of Brain's ``ChatStep``.

    Args:
        turn: A turn whose author is ``"tool"``. Its state is ``streaming`` while the call runs,
            ``done`` when it worked, and ``stopped`` when it was refused, failed or cut off.

    Returns:
        ``id`` (the turn's), ``doing`` and ``done`` (from :data:`WORDS`, else :data:`OTHER`),
        ``result`` (`counted`, only for a turn that is ``done``; else empty), ``state``
        (``running``, ``done`` or ``failed`` for the three states above) and ``look`` (True for a
        tool that is in :data:`WORDS` and not in :data:`CHANGES`).
    """
    tool = turn.tool or ""
    doing, done_name = WORDS.get(tool, OTHER)
    state_map = {"streaming": "running", "done": "done", "stopped": "failed"}
    state = state_map.get(turn.state, "failed")
    result = counted(tool, turn.text) if turn.state == "done" else ""
    look = tool in WORDS and tool not in CHANGES
    return {
        "id": turn.id,
        "doing": doing,
        "done": done_name,
        "result": result,
        "state": state,
        "look": look,
    }
