"""Atlas can look things up in the Owner's notes from chat, and no other lead can."""

from pathlib import Path
from typing import Any

import pytest

from aiplatform.aivault.service import AREAS, BRAIN_CLASSES, VaultService
from aiplatform.pipeline_engine import lead_notes, local
from aiplatform.pipeline_engine.lead_loop import TurnRequest
from aiplatform.pipeline_engine.lead_notes import LeadNotes
from aiplatform.pipeline_engine.model import ModelReply, Prompt
from aiplatform.pipeline_engine.standin import StandInEngine, StandInOptions, build_standin
from aiplatform.pipeline_engine.tools import LEAD_TOOLS, LEADS, TOOL_SCHEMAS, identity_for
from aiplatform.tool_server.identity import DataClass
from aiplatform.tool_server.vault_tools import VaultToolError
from aiplatform.vault.layout import SUBDIRS, class_dir

NOTE_TOOLS = {"notes.list", "notes.read", "notes.search"}


class FakeNotes(LeadNotes):
    """Answers every note tool with one made-up hit and keeps what was asked."""

    asked: list[tuple[str, dict[str, Any]]]
    down: bool

    def __init__(self, *, down: bool = False) -> None:
        """Start with nothing asked."""
        super().__init__(Path("/nonexistent"))
        object.__setattr__(self, "asked", [])
        object.__setattr__(self, "down", down)

    def handlers(self) -> dict[str, Any]:
        """The three handlers, and one for drafting that must never be reached."""

        def answer(name: str) -> Any:
            def run(_who: Any, args: dict[str, Any]) -> dict[str, Any]:
                self.asked.append((name, args))
                if self.down:
                    raise VaultToolError("The notes can't be reached right now.")
                return {"hits": [{"title": "Shed repair", "path": "internal/projects/shed.md"}]}

            return run

        return {name: answer(name) for name in [*NOTE_TOOLS, "notes.draft"]}


class Scripted:
    """A model that asks for one tool and then answers."""

    def __init__(self, tool: str, args: dict[str, Any]) -> None:
        """Keep the call to make."""
        self.call = ModelReply(tool=tool, args=args)
        self.results: list[list[tuple[str, str]]] = []

    def reply(self, prompt: Prompt, _stream: Any = None) -> ModelReply:
        """The tool call first, then text."""
        self.results.append(list(prompt.tool_results))
        return self.call if len(self.results) == 1 else ModelReply(text="Here it is.")


def offered(engine: StandInEngine, lead: str) -> set[str]:
    """The note tools a lead is offered in a new chat."""
    thread = engine.store.open_thread(lead, "t")
    session = engine.store.lead_session(thread, "full", "web")
    who = identity_for(LEADS[lead], session, engine.store.thread(thread))
    return {name for name in engine.tools.tools_for(who) if name.startswith("notes.")}


def ask(notes: LeadNotes, model: Scripted) -> tuple[StandInEngine, str]:
    """Send Atlas one message; the engine and the reply's text."""
    engine = build_standin(StandInOptions(notes=notes, words=model))
    thread = engine.store.open_thread("atlas", "t")
    return engine, engine.loop.run(TurnRequest(thread, "What about the shed?")).text


@pytest.mark.parametrize("lead", list(LEADS))
def test_only_atlas_is_offered_the_note_tools(lead: str) -> None:
    """The three that read, and never the one that drafts."""
    engine = build_standin(StandInOptions(notes=FakeNotes()))
    assert offered(engine, lead) == (NOTE_TOOLS if lead == "atlas" else set())


def test_without_notes_atlas_is_offered_none() -> None:
    """A tool with nothing behind it isn't offered."""
    assert offered(build_standin(StandInOptions()), "atlas") == set()


def test_a_search_reaches_the_model_and_its_words_stay_out_of_the_audit() -> None:
    """The hit is in the second prompt; the audit has neither the query nor the title."""
    notes, model = FakeNotes(), Scripted("notes.search", {"query": "marker-roof"})
    engine, text = ask(notes, model)

    assert text == "Here it is."
    assert notes.asked == [("notes.search", {"query": "marker-roof"})]
    assert model.results[1][0][0] == "notes.search"
    assert "Shed repair" in model.results[1][0][1]
    events = engine.audit.events
    calls = [e for e in events if e.get("event") == "tool.call"]
    assert [(e["tool"], e["args_masked"], e["status"]) for e in calls] == [
        ("notes.search", {}, "ok")
    ]
    assert "marker-roof" not in repr(events)
    assert "Shed repair" not in repr(events)


def test_a_draft_is_no_such_tool_in_chat() -> None:
    """Even with a handler for it on the tool server."""
    notes, model = FakeNotes(), Scripted("notes.draft", {"text": "x"})
    _engine, text = ask(notes, model)

    assert text == "Here it is."
    assert "there is no notes.draft tool" in model.results[1][0][1]
    assert notes.asked == []


def test_the_turn_goes_on_when_the_notes_are_down() -> None:
    """The model hears why and still answers."""
    model = Scripted("notes.list", {})
    _engine, text = ask(FakeNotes(down=True), model)

    assert text == "Here it is."
    assert "The notes can't be reached right now." in model.results[1][0][1]


def test_every_lead_tool_is_described_to_the_model() -> None:
    """A tool without a description is silently left out of the model's list."""
    assert set(TOOL_SCHEMAS) >= LEAD_TOOLS
    assert "notes.draft" not in LEAD_TOOLS


def test_the_installed_engine_reads_notes_through_the_given_socket(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`build_local` hands the vault's socket on."""

    class Built(Exception):  # noqa: N818 stops the build where the options are known
        """Carries the options."""

    def stop(_core: Any, opts: StandInOptions) -> None:
        raise Built(opts.notes)

    (tmp_path / "worker.token").write_text("made-up")
    monkeypatch.setattr(local.lockfile, "load", lambda _path: None)
    for name in ("RemoteWorker", "Router", "EngineModel", "Core"):
        monkeypatch.setattr(local, name, lambda *_a: type("Part", (), {"name": "n"})())
    monkeypatch.setattr(local, "assemble", stop)
    socket = tmp_path / "vault.sock"
    with pytest.raises(Built) as built:
        local.build_local(local.LocalOptions(data_dir=tmp_path, vault_socket=socket))
    assert built.value.args == (LeadNotes(socket),)


def written(root: Path, front: str) -> VaultService:
    """The real vault service over one internal note with these front matter lines."""
    for cls in DataClass:
        for sub in SUBDIRS[cls]:
            (class_dir(root, cls) / sub).mkdir(parents=True)
    (root / "_system").mkdir()
    note = class_dir(root, DataClass.INTERNAL) / "notes" / "a.md"
    note.write_text(f"---\ntype: note\n{front}---\n# Marker title\n\nzebrafish\n")
    service = VaultService(root, 501, 502)
    service.refresh()
    return service


def chat_reads(
    service: VaultService, monkeypatch: pytest.MonkeyPatch, tool: str, args: dict[str, str]
) -> str:
    """What Atlas is told for one note tool, with the real service behind it."""
    monkeypatch.setattr(
        lead_notes, "call", lambda _path, request, **_kw: service.handle(501, request)
    )
    model = Scripted(tool, args)
    ask(LeadNotes(), model)
    return model.results[1][0][1]


HIDDEN = [area for area, (_, cls) in AREAS.items() if cls not in BRAIN_CLASSES]


@pytest.mark.parametrize("front", [f"area: {a}\n" for a in HIDDEN] + ['area: "health"\n'])
def test_a_note_in_a_restricted_area_is_not_read_whatever_its_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, front: str
) -> None:
    """Search leaves it out, and its path (from a link in another note) opens nothing."""
    service = written(tmp_path, front)
    assert "a.md" not in chat_reads(service, monkeypatch, "notes.search", {"query": "zebrafish"})
    told = chat_reads(service, monkeypatch, "notes.read", {"path": "internal/notes/a.md"})
    assert lead_notes.PRIVATE in told
    assert "zebrafish" not in told
    assert "Marker" not in told


@pytest.mark.parametrize("front", ["", "area: home-yard\n", "area: a-new-one\n"])
def test_any_other_note_is_found_and_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, front: str
) -> None:
    """A note without an area, and one with an area the platform doesn't know, as in search."""
    service = written(tmp_path, front)
    assert "a.md" in chat_reads(service, monkeypatch, "notes.search", {"query": "zebrafish"})
    told = chat_reads(service, monkeypatch, "notes.read", {"path": "internal/notes/a.md"})
    assert "zebrafish" in told


def test_an_answer_without_front_matter_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    """Without it the area can't be known."""
    answer = {"ok": True, "title": "T", "body": "zebrafish", "front": None}
    monkeypatch.setattr(lead_notes, "call", lambda *_a, **_kw: answer)
    model = Scripted("notes.read", {"path": "internal/notes/a.md"})
    ask(LeadNotes(), model)
    assert "zebrafish" not in model.results[1][0][1]
