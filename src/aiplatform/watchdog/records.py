"""The watchdog's inbox of gate-signed control records (spec 6.2, 12.4).

Each tick, every record in the gate's control directory is verified (`aiplatform.control_records`)
and then moved out of the inbox: to `done/` once acted on, or to `rejected/` with the reason in
the audit log. Ids already acted on are remembered, so a copied-back record is not run twice.
"""

import json
from dataclasses import dataclass
from pathlib import Path

from aiplatform.control_records import ControlRecord, RecordError, verify_record

WATCHDOG_ACTIONS = frozenset({"restart_service"})
"""What the watchdog accepts today; the rest of 12.4's fixed list arrives with Phase 8."""
SEEN_LIMIT = 1000


@dataclass
class Rejected:
    """A record that was not acted on, and why."""

    name: str
    reason: str


class RecordInbox:
    """Reads and files records from the gate's control directory."""

    def __init__(self, directory: Path, public_key_path: Path, seen_path: Path) -> None:
        """Watch `directory`; trust the key at `public_key_path`; remember ids in `seen_path`."""
        self.directory = directory
        self.public_key_path = public_key_path
        self.seen_path = seen_path

    def _seen(self) -> list[str]:
        try:
            seen = json.loads(self.seen_path.read_text())
        except (OSError, ValueError):
            return []
        return [str(s) for s in seen] if isinstance(seen, list) else []

    def _file(self, path: Path, folder: str) -> None:
        target = self.directory / folder
        target.mkdir(exist_ok=True)
        path.replace(target / path.name)

    def take(self, now: float) -> tuple[list[ControlRecord], list[Rejected]]:
        """Verify and remove every waiting record.

        Args:
            now: Seconds since the epoch.

        Returns:
            The records to act on, and the ones refused.
        """
        try:
            public_key = self.public_key_path.read_text().strip()
        except OSError:
            return [], []
        seen = self._seen()
        accepted: list[ControlRecord] = []
        rejected: list[Rejected] = []
        for path in sorted(self.directory.glob("*.json")):
            try:
                record = verify_record(
                    json.loads(path.read_text()), public_key, WATCHDOG_ACTIONS, now
                )
            except (RecordError, ValueError, OSError) as error:
                rejected.append(Rejected(path.name, str(error)))
                self._file(path, "rejected")
                continue
            if record.id in seen:
                rejected.append(Rejected(path.name, "already acted on"))
                self._file(path, "rejected")
                continue
            seen.append(record.id)
            accepted.append(record)
            self._file(path, "done")
        if accepted:
            self.seen_path.write_text(json.dumps(seen[-SEEN_LIMIT:]))
        return accepted, rejected
