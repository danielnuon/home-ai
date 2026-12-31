"""Brain saves a framed idea: one kind of note, always internal, never over another one."""

import os
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest

from aiplatform.aivault import service
from aiplatform.aivault.service import IDEA_VERSIONS, VaultService
from aiplatform.jobs.idea_sessions import IdeaSession, note_text
from aiplatform.tool_server.identity import DataClass
from aiplatform.vault.layout import SUBDIRS, class_dir
from aiplatform.vault.notes import parse_note
from control_center.backends import vault_client
from control_center.backends.errors import ConflictError, RefusedError

BRAIN, TOOLS, JOBS, OTHER = 466, 462, 501, 0
ID = "idea-20260101-000000-abcdef"
TEXT = "---\ntype: idea\n---\n# Shed\n\nBuild a shed.\n"
SAVE = {"op": "brain.idea", "name": f"{ID}.md", "text": TEXT}


class Vault:
    """An empty vault, its service and the audit lines it wrote."""

    def __init__(self, root: Path) -> None:
        """Make the folders and the service; the service's day is the real one."""
        for cls in DataClass:
            for sub in SUBDIRS[cls]:
                (class_dir(root, cls) / sub).mkdir(parents=True)
        (root / "_system").mkdir()
        self.root = root
        self.audit: list[dict[str, Any]] = []
        self.service = VaultService(root, BRAIN, TOOLS, JOBS, audit=self.audit.append)
        self.drafts = class_dir(root, DataClass.INTERNAL) / "drafts"

    def save(self, **changed: Any) -> dict[str, Any]:
        """Brain's request with some fields changed."""
        return self.service.handle(BRAIN, SAVE | changed)

    def files(self) -> list[str]:
        """Every file in the vault but the records of the changes."""
        names = (str(p.relative_to(self.root)) for p in self.root.rglob("*") if p.is_file())
        return sorted(name for name in names if not name.startswith("_system/changes/"))


@pytest.fixture
def vault(tmp_path: Path) -> Vault:
    """A fresh vault."""
    return Vault(tmp_path)


def test_each_save_is_a_new_note(vault: Vault) -> None:
    """Saving again adds a version and leaves the earlier notes as they were."""
    texts = [TEXT, TEXT + "More.\n", TEXT + "Most: caf\u00e9.\n"]
    rels = [vault.save(text=text) for text in texts]
    names = [f"{ID}.md", f"{ID}-2.md", f"{ID}-3.md"]
    assert rels == [{"ok": True, "rel": f"drafts/{n}", "cls": "internal"} for n in names]
    assert [(vault.drafts / n).read_bytes() for n in names] == [t.encode() for t in texts]


def test_versions_run_out(vault: Vault) -> None:
    """The last version is used, and then the idea is full."""
    rels = [vault.save()["rel"] for _ in range(IDEA_VERSIONS)]
    assert rels[-1] == f"drafts/{ID}-{IDEA_VERSIONS}.md"
    answer = vault.save()
    assert (answer["error"], answer["message"]) == (
        "refused",
        "This idea has too many saved versions.",
    )
    assert len(vault.files()) == IDEA_VERSIONS


@pytest.mark.parametrize(
    "name",
    [
        "x.md",
        f"../{ID}.md",
        f"{ID}.md\n",
        f"{ID}-2.md",
        f"{ID}.txt",
        "idea-\u0662\u0660\u0662\u0666\u0660\u0661\u0660\u0661-000000-abcdef.md",
        "",
        None,
    ],
)
def test_other_names_are_refused(vault: Vault, name: str | None) -> None:
    """Only the id the idea chat makes is a name here."""
    assert vault.save(name=name)["error"] == "bad_request"
    assert vault.files() == []


@pytest.mark.parametrize(
    "text",
    [
        "",
        "  ",
        TEXT.replace("idea", "note"),
        "\n" + TEXT,
        TEXT.replace("type: idea", "type: ideas"),
        TEXT + "\ud800",
        TEXT.replace("idea\n", "idea\ntype: note\n"),
        TEXT.replace("idea\n", "idea\ndue: soon\n"),
        "---\ntype: idea\n# Shed\n",
        None,
    ],
)
def test_other_texts_are_refused(vault: Vault, text: str | None) -> None:
    """Brain can't write another kind of note, and a refusal leaves no empty file."""
    assert vault.save(text=text)["error"] == "bad_request"
    assert vault.files() == []


def test_control_characters_are_removed(vault: Vault) -> None:
    """As in Capture: line breaks stay, other control characters go."""
    rel = vault.save(text=TEXT.replace("\n", "\r\n") + "a\x00b\x1bc\n")["rel"]
    assert (class_dir(vault.root, DataClass.INTERNAL) / rel).read_bytes() == (
        TEXT + "abc\n"
    ).encode()


def test_jobs_cant_take_an_ideas_name(vault: Vault) -> None:
    """A job's draft can't use up the ideas' names or their daily limit."""
    draft = {"op": "job.draft", "cls": "internal", "text": "made up"}
    for uid in (TOOLS, JOBS):
        for name in (f"{ID}.md", "idea-x.md"):
            assert vault.service.handle(uid, draft | {"name": name})["error"] == "bad_request"
    assert vault.files() == []
    assert vault.service.handle(TOOLS, draft | {"name": "ideas.md"})["ok"]


def test_too_long_is_refused(vault: Vault) -> None:
    """The draft limit holds here too."""
    longest = TEXT + "x" * (service.DRAFT_MAX - len(TEXT))
    assert vault.save(text=longest)["ok"]
    assert vault.save(text=longest + "x")["error"] == "too_large"


def test_daily_limit(vault: Vault, monkeypatch: pytest.MonkeyPatch) -> None:
    """Two notes today fill a limit of two; yesterday's notes and other drafts don't count."""
    monkeypatch.setattr(service, "IDEAS_PER_DAY", 2)
    (vault.drafts / "report.md").write_text("other")
    old = vault.drafts / f"{ID}.md"
    old.write_text("old")
    os.utime(old, (0, datetime.now(UTC).timestamp() - 86_400))
    assert vault.save()["ok"] and vault.save()["ok"]
    answer = vault.save()
    assert (answer["error"], answer["message"]) == ("refused", "2 idea notes today is the limit.")


def test_the_day_is_utc_and_the_services(vault: Vault, monkeypatch: pytest.MonkeyPatch) -> None:
    """A note from the first second of the service's day counts, one from before it doesn't."""
    monkeypatch.setattr(service, "IDEAS_PER_DAY", 1)
    vault.service.today = lambda: date(2026, 3, 2)
    note = vault.drafts / "idea-20260302-000000-aaaaaa.md"
    note.write_text("made up")
    midnight = datetime(2026, 3, 2, tzinfo=UTC).timestamp()
    os.utime(note, (0, midnight))
    assert vault.save()["error"] == "refused"
    os.utime(note, (0, midnight - 1))
    assert vault.save()["ok"]


def test_no_drafts_folder(vault: Vault) -> None:
    """A vault without the folder refuses instead of failing."""
    vault.drafts.rmdir()
    assert vault.save()["error"] == "refused"


def test_a_real_idea_note_can_be_read_back(vault: Vault) -> None:
    """What the idea chat writes is accepted and listed as an idea."""
    session = IdeaSession(ID, "Build a shed\nwith a door")
    text = note_text(session, "## Problem\n\nNo shed.\n", datetime(2026, 1, 1, tzinfo=UTC))
    rel = vault.save(text=text)["rel"]
    saved = (class_dir(vault.root, DataClass.INTERNAL) / rel).read_text()
    note = parse_note(saved, rel=rel, cls=DataClass.INTERNAL)
    assert (note.type, note.title) == ("idea", "Build a shed")


def test_class_is_always_internal(vault: Vault) -> None:
    """A class in the request is ignored, also in the audit line."""
    assert vault.save(cls="restricted")["cls"] == "internal"
    assert vault.files() == [f"internal/drafts/{ID}.md"]
    assert vault.audit[0]["target"] == "internal"


@pytest.mark.parametrize("uid", [TOOLS, JOBS, OTHER])
def test_only_brain_may_save(vault: Vault, uid: int) -> None:
    """The tool server, the job runner and strangers have no such operation."""
    assert vault.service.handle(uid, dict(SAVE))["error"] == "forbidden"
    assert vault.files() == []


def test_audit_names_the_note_and_not_its_text(vault: Vault) -> None:
    """One line for a save and one for a refusal, without the text."""
    vault.save()
    vault.save(text="secret words")
    assert [(e["tool"], e["result"], e["detail"]) for e in vault.audit] == [
        ("brain.idea", "ok", {"path": f"{ID}.md"}),
        ("brain.idea", "bad_request", {"path": f"{ID}.md"}),
    ]
    assert "shed" not in str(vault.audit) and "secret" not in str(vault.audit)


def test_client_sends_the_note_and_maps_refusals(monkeypatch: pytest.MonkeyPatch) -> None:
    """The client's request holds the name and text only; the service's errors become Brain's."""
    sent: list[dict[str, Any]] = []
    answers = [
        {"ok": True, "rel": f"drafts/{ID}.md", "cls": "internal"},
        {"ok": False, "error": "refused", "message": "Full."},
        {"ok": False, "error": "busy"},
    ]

    def call(_path: Path, request: dict[str, Any], timeout: float) -> dict[str, Any]:
        """Keep the request and give the next answer."""
        assert timeout > 0
        sent.append(request)
        return answers[len(sent) - 1]

    monkeypatch.setattr(vault_client, "call", call)
    client = vault_client.AivaultVault()
    assert client.save_idea(f"{ID}.md", TEXT) == f"drafts/{ID}.md"
    assert sent == [SAVE]
    with pytest.raises(RefusedError, match="Full"):
        client.save_idea(f"{ID}.md", TEXT)
    with pytest.raises(ConflictError):
        client.save_idea(f"{ID}.md", TEXT)
