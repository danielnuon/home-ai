"""Every note the vault service writes is recorded and can be taken back (uc4)."""

import json
from datetime import UTC, datetime
from typing import Any

import pytest

from aiplatform.aivault import changes, service
from aiplatform.aivault.service import VaultService
from aiplatform.tool_server.identity import DataClass
from tests.aiplatform.test_aivault_service import BRAIN, TOOLS, vault  # noqa: F401

ALL = tuple(DataClass)
CAPTURE = {
    "op": "brain.capture",
    "cls": "internal",
    "area": "home-yard",
    "text": "The gutter leaks caf\u00e9.",
}
IDEA = "idea-20260101-000000-abcdef.md"


def _draft(cls: str = "internal", name: str = "plan.md", text: str = "A plan.\n") -> dict[str, Any]:
    """The tool server's request for one draft."""
    return {"op": "job.draft", "cls": cls, "name": name, "text": text}


def _files(box: VaultService) -> set[str]:
    """Every note in the vault."""
    return {str(p.relative_to(box.root)) for p in box.root.rglob("*.md")}


def test_a_capture_is_recorded_and_can_be_taken_back(vault: VaultService) -> None:  # noqa: F811
    """The record holds the note's exact text; undo removes the note."""
    before = _files(vault)
    answer = vault.handle(BRAIN, CAPTURE)
    path = vault.root / "internal" / answer["rel"]
    (change,) = changes.recent(vault.root, ALL)
    assert (change.actor, change.kind, change.state) == ("owner", "capture", "done")
    assert (change.cls, change.action, change.undoes) == (DataClass.INTERNAL, "", "")
    assert change.edits == (changes.Edit(answer["rel"], None, path.read_text("utf-8")),)
    assert "The gutter leaks caf\u00e9." in path.read_text("utf-8")

    changes.undo(vault.root, change.id, actor="owner", now=datetime.now(UTC))
    assert _files(vault) == before


@pytest.mark.parametrize("cls", ["internal", "restricted"])
def test_a_draft_is_a_jobs_change(vault: VaultService, cls: str) -> None:  # noqa: F811
    """In the class that the job asked for."""
    assert vault.handle(TOOLS, _draft(cls))["ok"]
    (change,) = changes.recent(vault.root, ALL)
    assert (change.actor, change.kind, change.cls.name.lower()) == ("job", "draft", cls)
    assert change.edits == (changes.Edit("drafts/plan.md", None, "A plan.\n"),)


def test_an_idea_is_the_owners_draft(vault: VaultService) -> None:  # noqa: F811
    """The Owner framed it in Brain; a second version is a second change."""
    request = {"op": "brain.idea", "name": IDEA, "text": "---\ntype: idea\n---\n# An idea\n"}
    assert [vault.handle(BRAIN, dict(request))["ok"] for _ in range(2)] == [True, True]
    found = changes.recent(vault.root, ALL)
    assert [(c.actor, c.kind) for c in found] == [("owner", "draft")] * 2


def test_a_taken_name_is_refused_and_not_recorded(vault: VaultService) -> None:  # noqa: F811
    """The first draft stays as it was, also when the second has the same text."""
    vault.handle(TOOLS, _draft())
    for text in ("Other.\n", "A plan.\n"):
        answer = vault.handle(TOOLS, _draft(text=text))
        assert (answer["error"], answer["message"]) == (
            "refused",
            "A draft with that name exists.",
        )
    assert (vault.root / "internal/drafts/plan.md").read_text() == "A plan.\n"
    assert len(changes.recent(vault.root, ALL)) == 1


def test_a_capture_picks_another_name(
    vault: VaultService,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The first random name is taken by a note that isn't ours."""
    real = service.secrets.token_hex
    monkeypatch.setattr(service.secrets, "token_hex", lambda _n: "aaaaaa")
    first = vault.handle(BRAIN, CAPTURE)["rel"]
    given = iter(["aaaaaa", "111111", "bbbbbb"])  # a name, a record's id, a name
    monkeypatch.setattr(service.secrets, "token_hex", lambda n: next(given, None) or real(n))
    second = vault.handle(BRAIN, CAPTURE)["rel"]
    assert first.endswith("-aaaaaa.md")
    assert second.endswith("-bbbbbb.md")
    assert len(changes.recent(vault.root, ALL)) == 2


def test_no_record_no_note(vault: VaultService) -> None:  # noqa: F811
    """A change that can't be recorded isn't made."""
    (vault.root / "_system" / "changes").write_text("in the way")
    before = _files(vault)
    answer = vault.handle(BRAIN, CAPTURE)
    assert (answer["error"], answer["message"]) == (
        "refused",
        "The change couldn't be recorded, so nothing was changed.",
    )
    assert _files(vault) == before


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (OSError("/Users/x/secret"), "The Mac couldn't write the note. Try again."),
        (FileNotFoundError("/Users/x/secret"), "The folder does not exist yet."),
    ],
)
def test_a_disk_error_is_said_without_its_words(
    vault: VaultService,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    error: OSError,
    message: str,
) -> None:
    """The system's own text can hold a path."""

    def refuse(*_args: object, **_kw: object) -> None:
        raise error

    monkeypatch.setattr(changes, "commit", refuse)
    answer = vault.handle(BRAIN, CAPTURE)
    assert (answer["error"], answer["message"]) == ("refused", message)
    assert "secret" not in json.dumps(answer)


def test_a_missing_folder_leaves_no_record(vault: VaultService) -> None:  # noqa: F811
    """Nothing was written, so there is nothing to take back."""
    (vault.root / "internal" / "drafts").rmdir()
    answer = vault.handle(TOOLS, _draft())
    assert (answer["error"], answer["message"]) == ("refused", "The folder does not exist yet.")
    assert changes.recent(vault.root, ALL) == []


DIRECT = "new notes go directly inside drafts/ or captures/"


@pytest.mark.parametrize(
    ("rel", "said"),
    [
        ("notes/a.md", DIRECT),
        ("drafts/deep/a.md", DIRECT),
        ("drafts/a.txt", "new notes must end in .md"),
        ("../a.md", "path has an empty, hidden or too long name"),
        ("drafts/.a.md", "path has an empty, hidden or too long name"),
    ],
)
def test_new_notes_go_only_where_they_did(
    vault: VaultService,  # noqa: F811
    rel: str,
    said: str,
) -> None:
    """The journal can write anywhere in a class; the service still can't."""
    (vault.root / "internal" / "drafts" / "deep").mkdir()
    before = _files(vault)
    with pytest.raises(service.Refusal) as caught:
        service._create(vault.root, DataClass.INTERNAL, rel, "x")
    assert (caught.value.code, str(caught.value)[: len(said)]) == ("refused", said)
    assert _files(vault) == before
    assert changes.recent(vault.root, ALL) == []
