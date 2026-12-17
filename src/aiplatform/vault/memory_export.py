"""Memory items as vault notes (spec v2 section 7.4, P-3): a Markdown export of ``memory.db``.

Pure functions only: item rows in, ``(rel, text)`` out, for ``internal/notes/memory/``. Writing
the files goes through the vault service (Claude's). Memory stays in SQLite; the export is a
read-only copy the Owner can browse and search with the rest of the vault. Every note produced
must read back through :func:`aiplatform.vault.notes.parse_note` (tests check it). Queue tasks
me1-me2 write the bodies.
"""

from collections.abc import Iterable, Mapping
from typing import NoReturn

from aiplatform.personal import memory as _memory

FOLDER = "notes/memory"
"""Under the ``internal`` class folder."""
EXPORTED_STATUSES = ("active",)
"""Proposed and superseded items stay out of the export."""
KIND_WORDS = {"fact": "Fact", "preference": "Preference", "avoid": "Avoid"}
TITLE_CHARS = 60

Item = Mapping[str, object]
"""One ``memories`` row as :meth:`aiplatform.personal.memory.MemoryStore.items` returns it."""


class MemoryExportError(ValueError):
    """An item that must not be exported (restricted domain) or is missing a required field."""


def _not_written(task: str) -> NoReturn:
    """Stand in for a body that local queue task ``task`` writes; that task deletes this.

    Args:
        task: The queue task id.

    Raises:
        NotImplementedError: Always.
    """
    raise NotImplementedError(f"written by queue task {task}")


def memory_note(item: Item) -> tuple[str, str]:
    """One memory item as ``(rel, text)``.

    ``rel`` is ``FOLDER + "/" + slug(text, id) + ".md"`` with
    :func:`aiplatform.vault.migrate.slug`. The text is
    :func:`aiplatform.vault.migrate.front_matter` of, in order: ``type`` ``note``, ``area``
    (:data:`aiplatform.vault.migrate.AREA_FOR_DOMAIN` of the item's ``domain``, else None),
    ``updated`` (the item's ``updated`` cut to ``YYYY-MM-DDTHH:MM``); then a blank line, a
    ``# `` heading (the item's text up to :data:`TITLE_CHARS` characters, on one line, stripped),
    a blank line, the item's text, a blank line, and the line
    ``"<kind word> · saved <created[:10]> · memory <id>"`` where the kind word comes from
    :data:`KIND_WORDS` (unknown kinds: the kind as given). The text ends with one newline.

    Args:
        item: A ``memories`` row.

    Returns:
        The note's path relative to the internal class folder, and its text.

    Raises:
        MemoryExportError: The domain is in
            ``aiplatform.personal.memory.RESTRICTED_DOMAINS``, or ``id``, ``text``, ``kind``,
            ``created`` or ``updated`` is missing or not a string.
    """  # noqa: DOC502 raised by the body the queue task writes
    from aiplatform.vault.migrate import AREA_FOR_DOMAIN, front_matter, slug

    # Validate required fields
    for field in ("id", "text", "kind", "created", "updated"):
        if field not in item or not isinstance(item[field], str):
            raise MemoryExportError(f"missing or non-string field: {field}")

    # Check restricted domain
    domain = item.get("domain")
    if domain is not None:
        domain = str(domain)
    if domain is not None and domain in _memory.RESTRICTED_DOMAINS:
        raise MemoryExportError(f"restricted domain: {domain}")

    # Build rel
    item_id = str(item["id"])
    text = str(item["text"])
    rel = f"{FOLDER}/{slug(text, item_id)}.md"

    # Build front matter
    area = AREA_FOR_DOMAIN.get(domain) if domain else None
    updated = str(item["updated"])[:16]  # YYYY-MM-DDTHH:MM
    fm_values: dict[str, str | None] = {"type": "note", "area": area, "updated": updated}
    fm = front_matter(fm_values)

    # Build heading: first TITLE_CHARS chars, one line, stripped
    title_text = text[:TITLE_CHARS].replace("\n", " ").strip()

    # Build kind word
    kind = str(item["kind"])
    kind_word = KIND_WORDS.get(kind, kind)

    # Build body
    created_date = str(item["created"])[:10]
    kind_line = f"{kind_word} · saved {created_date} · memory {item_id}"

    body = f"\n# {title_text}\n\n{text}\n\n{kind_line}\n"

    return rel, fm + body


def export_items(items: Iterable[Item]) -> list[tuple[str, str]]:
    """Every exportable item as ``(rel, text)``, sorted by ``rel``.

    Items whose ``status`` is not in :data:`EXPORTED_STATUSES` are skipped, and so are items in
    a restricted domain (skipped, not an error, so one bad row never stops the export). Any
    other :class:`MemoryExportError` propagates. Two items never share a ``rel`` (the id is in
    the slug).

    Args:
        items: ``memories`` rows.

    Returns:
        The notes to write.

    Raises:
        MemoryExportError: An item is missing a required field.
    """  # noqa: DOC502 raised by the body the queue task writes
    _ = items
    _not_written("me2-export-items")
