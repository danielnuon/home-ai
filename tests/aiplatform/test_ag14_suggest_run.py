"""Tests for suggest.run and suggest.main (queue task ag14-suggest-run)."""

import json
import os
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from aiplatform import personas
from aiplatform.aivault.client import VaultCallError
from aiplatform.jobs import __main__ as job_command
from aiplatform.jobs import suggest
from aiplatform.tool_server.identity import DataClass

ROOT = Path(__file__).resolve().parents[2]
PERSONAS = ROOT / "personas"
ATLAS = personas.load(PERSONAS / "po-1-atlas.md")
TODAY = date(2026, 12, 23)
SECRET = "purple walrus"
"""Made-up note text that must never be printed."""
FAILED = {
    "ok": False,
    "error": "Atlas couldn't look for suggestions. Check the local services.",
}


def _row(rel: str, cls: str = "internal") -> dict[str, str]:
    """One candidate as aivault lists it."""
    return {
        "rule": "overdue",
        "cls": cls,
        "rel": rel,
        "title": f"Title of {rel}",
        "area": "home",
        "detail": "was due 2026-12-01",
    }


def _pick(n: int) -> dict[str, Any]:
    """One good entry of the model's answer."""
    return {"n": n, "kind": "note.done", "values": {}, "why": "It says so."}


def _reply(*picks: dict[str, Any]) -> str:
    """The model's whole answer."""
    return json.dumps({"suggestions": list(picks)})


@dataclass
class Vault:
    """A made-up vault service that writes down every call."""

    rows: Any = field(default_factory=lambda: [_row("notes/a.md"), _row("notes/b.md", "public")])
    watch: Any = "- roof: tell me"
    refused: tuple[str, ...] = ()
    text: Any = SECRET
    answer: dict[str, Any] = field(default_factory=lambda: {"stored": 1, "left_out": 0})
    error: Exception | None = None
    calls: list[tuple[Any, ...]] = field(default_factory=list)

    def candidates(self) -> dict[str, Any]:
        """The rows, or the error."""
        self.calls.append(("candidates",))
        if self.error:
            raise self.error
        return {"candidates": self.rows, "watch": self.watch}

    def read(self, cls: DataClass, rel: str) -> dict[str, Any]:
        """The text, unless the note is refused."""
        self.calls.append(("read", cls, rel))
        if rel in self.refused:
            raise VaultCallError("not_found", SECRET)
        return {"rel": rel, "text": self.text}

    def suggest(self, items: Sequence[dict[str, Any]]) -> dict[str, Any]:
        """The counts."""
        self.calls.append(("suggest", list(items)))
        return self.answer


@dataclass
class Model:
    """A made-up model with one fixed answer."""

    reply: str = field(default_factory=_reply)
    error: Exception | None = None
    calls: list[tuple[list[dict[str, str]], int]] = field(default_factory=list)

    def complete(self, messages: Sequence[dict[str, str]], *, max_tokens: int) -> str:
        """The answer, or the error."""
        self.calls.append((list(messages), max_tokens))
        if self.error:
            raise self.error
        return self.reply


def _run(vault: Any, model: Any, persona: personas.Persona = ATLAS) -> dict[str, int]:
    """``run`` with the stand-ins."""
    return suggest.run(vault, model, persona, TODAY)


def test_one_pick_is_offered_once() -> None:
    """Both notes are read in their own class, the model is asked once, and its pick goes on."""
    vault, model = Vault(answer={"stored": 1, "left_out": 2}), Model(_reply(_pick(2)))
    assert _run(vault, model) == {"stored": 1, "left_out": 2, "candidates": 2}
    item = {"cls": "public", "kind": "note.done", "rel": "notes/b.md", "values": {}}
    assert vault.calls == [
        ("candidates",),
        ("read", DataClass.INTERNAL, "notes/a.md"),
        ("read", DataClass.PUBLIC, "notes/b.md"),
        ("suggest", [{**item, "why": "It says so."}]),
    ]
    looks = [
        suggest.Look("overdue", row["cls"], row["rel"], row["title"], row["detail"], SECRET)
        for row in vault.rows
    ]
    messages = suggest.build_messages(ATLAS, looks, vault.watch, TODAY)
    assert model.calls == [(messages, suggest.MAX_ANSWER_TOKENS)]


def test_no_candidates_ask_nothing() -> None:
    """Without candidates no note is read and the model isn't asked."""
    vault, model = Vault(rows=[]), Model()
    assert _run(vault, model) == {"stored": 0, "left_out": 0, "candidates": 0}
    assert (vault.calls, model.calls) == ([("candidates",)], [])


def test_every_note_refused_asks_nothing() -> None:
    """With no note left the model isn't asked; the candidates still count."""
    vault, model = Vault(refused=("notes/a.md", "notes/b.md")), Model()
    assert _run(vault, model) == {"stored": 0, "left_out": 0, "candidates": 2}
    assert model.calls == []


def test_no_pick_offers_nothing() -> None:
    """An empty answer ends the look without an offer."""
    vault, model = Vault(), Model(_reply())
    assert _run(vault, model) == {"stored": 0, "left_out": 0, "candidates": 2}
    assert "suggest" not in [call[0] for call in vault.calls]


def test_a_refused_note_leaves_the_numbering() -> None:
    """The note after a refused one is number 1, and the refused one is nowhere in the prompt."""
    vault, model = Vault(refused=("notes/a.md",)), Model(_reply(_pick(1)))
    _run(vault, model)
    assert vault.calls[-1][1][0]["rel"] == "notes/b.md"
    assert "notes/a.md" not in str(model.calls)


@pytest.mark.parametrize(
    "persona",
    [
        replace(ATLAS, grants=ATLAS.grants - {"notes.read"}),
        replace(ATLAS, class_max=DataClass.PUBLIC),
    ],
)
def test_a_persona_without_the_right_is_refused_first(persona: personas.Persona) -> None:
    """The persona is checked before any call."""
    vault, model = Vault(), Model()
    with pytest.raises(ValueError, match="grants"):
        _run(vault, model, persona)
    assert (vault.calls, model.calls) == ([], [])


@pytest.mark.parametrize(
    "vault",
    [
        Vault(rows={"rel": SECRET}),
        Vault(rows=[SECRET]),
        Vault(rows=[{**_row("notes/a.md"), "title": 1}]),
        Vault(rows=[_row("notes/a.md", "restricted")]),
        Vault(watch=None),
        Vault(text=None),
        Vault(answer={"stored": SECRET, "left_out": 0}),
        Vault(answer={"stored": 1}),
        Vault(answer={"stored": True, "left_out": 0}),
    ],
)
def test_an_odd_vault_answer_is_an_error(vault: Vault) -> None:
    """A wrong shape is a ValueError with fixed words, never a crash or a printed text."""
    with pytest.raises(ValueError, match=r"^Invalid vault reply$"):
        _run(vault, Model(_reply(_pick(1))))


@dataclass
class Command:
    """What ``main`` runs with; each test changes one thing."""

    folder: Path
    vault: Vault = field(default_factory=Vault)
    model: Model = field(default_factory=lambda: Model(_reply(_pick(1))))
    persona: str = "po-1-atlas"
    cls: str = "internal"
    personas: Path = PERSONAS

    def run(self) -> int:
        """Write the spec and start ``main``."""
        spec = self.folder / "spec.md"
        spec.write_text(
            f"---\nid: suggest-1\njob: suggest\npersona: {self.persona}\n"
            f"data_class: {self.cls}\n---\n\n## Instructions\nLook.\n",
            encoding="utf-8",
        )
        url = "http://127.0.0.1:9"
        return suggest.main(
            ["--spec", str(spec), "--model-url", url, "--personas", str(self.personas)]
        )


@pytest.fixture
def command(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Command:
    """A command that works, with the vault client and the model replaced."""
    made = Command(tmp_path)
    monkeypatch.setenv(job_command.MODEL_KEY_ENV, "made-up-key")
    monkeypatch.setattr(suggest, "AivaultClient", lambda *_: made.vault)
    monkeypatch.setattr(job_command, "ShimModel", lambda *_: made.model)
    return made


def _printed(capsys: pytest.CaptureFixture[str]) -> object:
    """The one JSON line; nothing else was printed anywhere."""
    out, err = capsys.readouterr()
    assert err == ""
    assert out.count("\n") == 1
    return json.loads(out)


def test_main_prints_the_counts(command: Command, capsys: pytest.CaptureFixture[str]) -> None:
    """A good look: one line and exit status 0."""
    assert command.run() == 0
    assert _printed(capsys) == {"ok": True, "stored": 1, "left_out": 0, "candidates": 2}


@pytest.mark.parametrize(
    "change",
    [
        {"persona": "po-2-echo"},
        {"cls": "public"},
        {"cls": "restricted"},
        {"vault": Vault(error=VaultCallError("refused", SECRET))},
        {"vault": Vault(error=OSError(SECRET))},
        {"vault": Vault(rows=[SECRET])},
        {"model": Model(error=RuntimeError(SECRET))},
        {"model": Model(SECRET)},
    ],
)
def test_main_hides_what_went_wrong(
    change: dict[str, Any], command: Command, capsys: pytest.CaptureFixture[str]
) -> None:
    """Any failure is the one fixed sentence and exit status 1."""
    for name, value in change.items():
        setattr(command, name, value)
    assert command.run() == 1
    assert _printed(capsys) == FAILED


def test_main_checks_before_it_looks(
    command: Command, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without the key, or with a linked persona file, the vault isn't asked."""
    command.personas = command.folder
    (command.folder / "po-1-atlas.md").symlink_to(PERSONAS / "po-1-atlas.md")
    assert command.run() == 1
    assert _printed(capsys) == FAILED
    command.personas = PERSONAS
    monkeypatch.delenv(job_command.MODEL_KEY_ENV)
    assert command.run() == 1
    assert _printed(capsys) == FAILED
    assert command.vault.calls == []


def test_the_module_starts_as_a_command(tmp_path: Path) -> None:
    """``python -m aiplatform.jobs.suggest`` runs ``main``, as the queue does."""
    options = ["--spec", str(tmp_path / "none.md"), "--model-url", "http://127.0.0.1:9"]
    done = subprocess.run(
        [sys.executable, "-m", "aiplatform.jobs.suggest", *options],
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
        capture_output=True,
        text=True,
        check=False,
    )
    assert (done.returncode, json.loads(done.stdout)) == (1, FAILED)
