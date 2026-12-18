"""Persona files as Brain shows them (decision 258). Read-only; the loader does every check.

The installed Brain reads the release's own copy (``/opt/aiplatform/current/src/personas``,
root-owned and world-readable), so what it shows is what the job runner loads. Development and
tests read the repo's ``personas/`` folder. Links and non-files are refused; a file the loader
refuses is listed with its reason.
"""

import os
import re
import stat
from pathlib import Path

from aiplatform import personas as _personas
from control_center.backends.errors import NotFoundError
from control_center.contract.personas import (
    PersonaCard,
    PersonaDetail,
    PersonasOverview,
    UnreadablePersona,
)

INSTALLED_DIR = Path("/opt/aiplatform/current/src/personas")
REPO_DIR = Path(__file__).resolve().parents[3] / "personas"
MAX_FILES = 200
SKIP = frozenset({"README.md"})
PERSONA_ID = re.compile(r"[a-z][a-z0-9-]{1,63}")
"""The loader's id rule; anything else is not looked up."""


def default_dir() -> Path:
    """The release's persona folder when installed, else the repo's (development and tests)."""
    return INSTALLED_DIR if INSTALLED_DIR.is_dir() else REPO_DIR


def _read(path: Path) -> str:
    """The file's text; raises OSError or ValueError for a link, a non-file or an oversize file."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as src:
        info = os.fstat(src.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("not a regular file")
        if info.st_size > _personas.MAX_FILE_BYTES:
            raise ValueError("file too large")
        return src.read(_personas.MAX_FILE_BYTES + 1).decode("utf-8")


def _load(path: Path) -> _personas.Persona:
    """Read and check one file; its name must match its id."""
    persona = _personas.parse(_read(path))
    if path.stem != persona.id:
        raise _personas.PersonaError(f"{path.name} holds persona {persona.id}")
    return persona


def _card(persona: _personas.Persona) -> PersonaCard:
    """The page's view of a checked persona."""
    return PersonaCard(
        id=persona.id,
        name=persona.name,
        profile=persona.profile,
        class_max=persona.class_max.name.lower(),  # type: ignore[arg-type]
        model_family=str(persona.model_family.value),
        burst=persona.burst,
        context_cap=persona.context_cap,
        grants=sorted(persona.grants),
    )


class FilePersonas:
    """The persona folder, read on every request (about 55 small files)."""

    def __init__(self, folder: Path | None = None) -> None:
        """Read ``folder``, or :func:`default_dir` when None."""
        self._dir = folder or default_dir()

    def _files(self) -> list[Path]:
        """The ``*.md`` files, sorted, at most `MAX_FILES`; none when the folder is unreadable."""
        try:
            names = sorted(n for n in os.listdir(self._dir) if n.endswith(".md") and n not in SKIP)
        except OSError:
            return []
        return [self._dir / n for n in names[:MAX_FILES]]

    def overview(self) -> PersonasOverview:
        """Every persona, and every file the loader refused with its reason."""
        cards: list[PersonaCard] = []
        bad: list[UnreadablePersona] = []
        for path in self._files():
            try:
                cards.append(_card(_load(path)))
            except (OSError, ValueError) as err:  # PersonaError and UnicodeError are ValueErrors
                bad.append(UnreadablePersona(file=path.name, reason=str(err)[:200]))
        return PersonasOverview(personas=sorted(cards, key=lambda c: c.id), unreadable=bad)

    def get(self, persona_id: str) -> PersonaDetail:
        """One persona with its prompt.

        Args:
            persona_id: The persona's id (its file name without ``.md``).

        Returns:
            The persona and its prompt.

        Raises:
            NotFoundError: No such persona, or its file does not pass the loader's checks.
        """
        if not PERSONA_ID.fullmatch(persona_id):
            raise NotFoundError("No such persona.")
        try:
            persona = _load(self._dir / f"{persona_id}.md")
        except (OSError, ValueError) as err:
            raise NotFoundError("No such persona.") from err
        return PersonaDetail(**_card(persona).model_dump(), prompt=persona.prompt)
