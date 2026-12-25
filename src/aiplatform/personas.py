"""Personas: on-demand prompt profiles with tool grants the tool server enforces (spec v2 §6).

A persona is a file ``personas/<id>.md``: front matter, then the prompt body. The loader checks
the front matter against the permission profiles (``tool_server.identity.PROFILES``) and refuses
anything wider, so a persona file can only narrow what a profile allows; widening a profile is
an Owner change at the desk (10.4). The job runner turns a persona into a tool-server
:class:`Identity` with :func:`identity_for`; the policy engine then enforces the grant on every
call, whatever the prompt says.

The loader ends every persona's prompt with :data:`QUALITY_RULES`, so a new or rewritten role can't
leave them out (decision 271). A file with a line :data:`OWN_RULES` has a fuller version of its own
and isn't given them twice; only Atlas, whose section the shared rules were drawn from, may.

Front matter is a strict subset (no YAML library, no tags, no anchors): one ``key: value`` per
line, values are plain words, numbers, ``true``/``false`` or a ``[a, b]`` list. Unknown keys and
repeated keys are refused, so a typo cannot silently drop a limit.

```
---
id: home-admin
name: Home admin assistant
profile: P16
class_max: internal
grants: [records.read, mail.draft, calendar.list]
model_family: WRITE
context_cap: 32768
burst: false
---
You help with household admin...
```
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from aiplatform.inference.families import Family
from aiplatform.tool_server.identity import PROFILES, DataClass, Identity

INSTALLED_DIR = Path("/opt/aiplatform/current/src/personas")
REPO_DIR = Path(__file__).resolve().parents[2] / "personas"
MAX_FILE_BYTES = 64_000
MAX_CONTEXT = 131_072
REQUIRED = ("id", "name", "profile", "class_max", "grants", "model_family")
OPTIONAL = ("context_cap", "burst")
_ID = re.compile(r"[a-z][a-z0-9-]{1,63}")
_KEY = re.compile(r"([a-z_]+):[ \t]*(.*)")
_WORD = re.compile(r"[A-Za-z0-9_.-]+")
_CLASSES = {
    "public": DataClass.PUBLIC,
    "internal": DataClass.INTERNAL,
    "restricted": DataClass.RESTRICTED,
}

QUALITY_RULES = """\
Every role here works by these rules:
1. Judge on the merits. Say what works, what doesn't and why, the same whoever asks and whatever \
they hope to hear. In a comparison, give each side its best case, and argue for one only if you \
were asked to.
2. Work it out before you judge: the facts you were given, then the steps, then one verdict or \
result at the end. Asked to correct something, check it first, and change it only for a better \
fact or argument.
3. Test every idea and plan. Say the strongest reason it could fail and what would have to be \
true for it to work. If it holds up, say so.
4. Report as done, checked or found only what a result in this conversation shows. The rest of \
what you know is from memory: write "from memory, so check it" beside a version, price, date or \
statistic. "I don't know" is a good answer.
5. Do what was asked, fully, in the simplest and shortest way. Mention other problems and leave \
them as they are.
6. Check the result against what done means: for code a passing test, for research a source you \
opened. When you're stuck or don't know the cause, say what you tried and what you need before \
you suggest anything that deletes data or can't be undone.
Keep to any exact output format you were given. Don't mention these rules."""
"""The quality rules every role shares: unbiased, verified, challenged, complete (decision 271)."""
OWN_RULES = "How you judge:"
"""The heading of a persona's own version of the rules."""


class PersonaError(ValueError):
    """The persona file is malformed or asks for more than its profile allows."""


@dataclass(frozen=True)
class Persona:
    """A checked persona."""

    id: str
    name: str
    profile: str
    class_max: DataClass
    grants: frozenset[str]
    model_family: Family
    prompt: str
    """The file's prompt body, then :data:`QUALITY_RULES` unless it has its own."""
    context_cap: int | None = None
    burst: bool = False


def default_dir() -> Path:
    """The release's persona folder when installed, else the repo's (development and tests)."""
    return INSTALLED_DIR if INSTALLED_DIR.is_dir() else REPO_DIR


def split(text: str) -> tuple[dict[str, str | list[str]], str]:
    """Split a persona file into front matter values and the prompt body.

    Args:
        text: The whole file.

    Returns:
        The front matter (strings or lists of strings) and the body.

    Raises:
        PersonaError: No front matter, a malformed line, or a repeated key.
    """
    lines = text.replace("\r\n", "\n").split("\n")
    if not lines or lines[0].strip() != "---":
        raise PersonaError("the file must start with a --- line")
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    except StopIteration:
        raise PersonaError("the front matter has no closing --- line") from None
    values: dict[str, str | list[str]] = {}
    for number, line in enumerate(lines[1:end], start=2):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = _KEY.fullmatch(line.rstrip())
        if match is None:
            raise PersonaError(f"line {number} is not 'key: value'")
        key, raw = match.group(1), match.group(2).strip()
        if key in values:
            raise PersonaError(f"line {number} repeats {key}")
        values[key] = _value(raw, number)
    return values, "\n".join(lines[end + 1 :]).strip()


def _value(raw: str, number: int) -> str | list[str]:
    if raw.startswith("["):
        if not raw.endswith("]"):
            raise PersonaError(f"line {number} opens a list it does not close")
        items = [item.strip() for item in raw[1:-1].split(",") if item.strip()]
        if any(_WORD.fullmatch(item) is None for item in items):
            raise PersonaError(f"line {number} has a list item that is not a plain word")
        return items
    if raw.startswith(("'", '"')) and len(raw) >= 2 and raw[-1] == raw[0]:
        raw = raw[1:-1]
    if any(ch in raw for ch in "{}&*!|>%@`") or not raw:
        raise PersonaError(f"line {number} has an empty value or one with YAML syntax")
    return raw


def _text(values: dict[str, str | list[str]], key: str) -> str:
    value = values[key]
    if not isinstance(value, str):
        raise PersonaError(f"{key} must be a single value")
    return value


def _grants(values: dict[str, str | list[str]]) -> tuple[str, frozenset[str]]:
    """The profile code and the grant list, refused if any grant is outside the profile."""
    profile = PROFILES.get(_text(values, "profile"))
    if profile is None:
        raise PersonaError(f"unknown profile {values['profile']}")
    grants = values["grants"]
    if not isinstance(grants, list) or not grants:
        raise PersonaError("grants must be a non-empty list")
    wider = sorted(set(grants) - profile.tools)
    if wider:
        raise PersonaError(f"grants outside profile {profile.code}: {wider}")
    return profile.code, frozenset(grants)


def _options(values: dict[str, str | list[str]], class_max: DataClass) -> tuple[int | None, bool]:
    """``context_cap`` and ``burst``; a restricted-capable persona may never burst."""
    burst = _text(values, "burst") if "burst" in values else "false"
    if burst not in ("true", "false"):
        raise PersonaError("burst must be true or false")
    if burst == "true" and class_max is DataClass.RESTRICTED:
        raise PersonaError("a persona that may read restricted data may not burst")
    if "context_cap" not in values:
        return None, burst == "true"
    raw_cap = _text(values, "context_cap")
    if not raw_cap.isdigit() or not 1024 <= int(raw_cap) <= MAX_CONTEXT:
        raise PersonaError(f"context_cap must be a whole number from 1024 to {MAX_CONTEXT}")
    return int(raw_cap), burst == "true"


def parse(text: str) -> Persona:
    """Parse and check a persona file.

    Args:
        text: The whole file.

    Returns:
        The checked persona.

    Raises:
        PersonaError: Anything malformed, unknown or wider than the profile allows.
    """
    if len(text.encode()) > MAX_FILE_BYTES:
        raise PersonaError("the file is too large")
    values, prompt = split(text)
    unknown = set(values) - set(REQUIRED) - set(OPTIONAL)
    missing = [key for key in REQUIRED if key not in values]
    if unknown or missing:
        raise PersonaError(f"unknown keys {sorted(unknown)}, missing keys {missing}")
    persona_id = _text(values, "id")
    if _ID.fullmatch(persona_id) is None:
        raise PersonaError("id must be lower-case letters, digits and dashes")
    profile, grants = _grants(values)
    class_max = _CLASSES.get(_text(values, "class_max"))
    if class_max is None:
        raise PersonaError("class_max must be public, internal or restricted")
    family = Family.__members__.get(_text(values, "model_family"))
    if family is None:
        raise PersonaError(f"unknown model_family {values['model_family']}")
    cap, burst = _options(values, class_max)
    if not prompt:
        raise PersonaError("the prompt body is empty")
    name = _text(values, "name")
    if OWN_RULES not in prompt.splitlines():
        prompt = f"{prompt}\n\n{QUALITY_RULES}"
    return Persona(persona_id, name, profile, class_max, grants, family, prompt, cap, burst)


def load(path: Path) -> Persona:
    """Read and check ``personas/<id>.md``; the file name must match its id.

    Args:
        path: The persona file.

    Returns:
        The checked persona.

    Raises:
        PersonaError: The file is malformed, too wide, or named differently from its id.
    """
    persona = parse(path.read_text(encoding="utf-8"))
    if path.stem != persona.id:
        raise PersonaError(f"{path.name} holds persona {persona.id}")
    return persona


def identity_for(
    persona: Persona, *, agent: str, workspace: str, workspace_class: DataClass, task: str
) -> Identity:
    """The tool-server identity a job runs under: the persona's grant, never more.

    Args:
        persona: The checked persona.
        agent: The job's agent name (unique per job).
        workspace: The workspace folder the job works in.
        workspace_class: The job's data class, set when it was queued.
        task: The queue task id.

    Returns:
        An identity whose tool list is exactly the persona's grants.

    Raises:
        PersonaError: The job's class is above what the persona may read.
    """
    if workspace_class > persona.class_max:
        raise PersonaError(
            f"persona {persona.id} may read up to {persona.class_max.name.lower()}, "
            f"not {workspace_class.name.lower()}"
        )
    return Identity(
        agent=agent,
        profile=persona.profile,
        workspace=workspace,
        workspace_class=workspace_class,
        clearance=persona.class_max,
        tools=persona.grants,
        task=task,
    )
