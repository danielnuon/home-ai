"""The findings register of Pipeline C (spec 18.5, 18.6, 18.7).

Phase 14 slice 1, decision 237. One register per repository, kept in ``tasks.db`` and exported
to ``docs/governance/maintenance/findings.jsonl``. Scanner output reaches here from containers,
so it is untrusted data: ``parse_record`` accepts only a fixed shape with bounded strings, and
the repository is always the caller's, never the record's.

``Findings`` is the only writer of ``findings``. It enforces the status moves of 18.7, that a
finding in review names its review request and a proposed one its work item, and that a fixed
finding seen again reopens (a regression) while a won't-fix one stays closed.
A complete scan also closes findings: those in open or unconfirmed status
whose last_seen is older than the scan are fixed.
"""

import hashlib
import json
import re
import secrets
import sqlite3
import threading
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from aiplatform.task_store.store import migrate

STATUSES: tuple[str, ...] = (
    "open",
    "unconfirmed",
    "fix-in-review",
    "fixed",
    "proposed",
    "wont-fix",
)
"""``findings.status`` values (18.7)."""

MOVES: dict[str, frozenset[str]] = {
    "open": frozenset({"unconfirmed", "fix-in-review", "proposed", "wont-fix"}),
    "unconfirmed": frozenset({"open", "wont-fix"}),
    "fix-in-review": frozenset({"fixed", "open"}),
    "fixed": frozenset({"open"}),
    "proposed": frozenset({"open", "wont-fix"}),
    "wont-fix": frozenset({"open"}),
}
"""Allowed status moves: M3 confirms or not, M4-M6 review, a revert or rejection reopens."""

CHANGE_TYPES: dict[str, str] = {
    "bug": "fix",
    "tests": "fix",
    "refactor": "fix",
    "dead-code": "fix",
    "dependency-minor": "fix",
    "security": "fix",
    "performance": "fix",
    "docs": "fix",
    "readability": "fix",
    "dependency-major": "proposal",
    "migration": "proposal",
    "feature": "never",
    "r3": "never",
}
"""Each finding category and what 18.5 allows for it: a fix branch, a proposal, or nothing."""

SCORE_RANGE = range(1, 6)
"""Severity, confidence, blast radius and effort each score 1-5 (18.7)."""

MIN_FIX_CONFIDENCE = 3
"""Below this confidence a finding goes to the report, not a fix branch [DEFAULT] (18.7)."""

LEVELS: tuple[str, ...] = ("off", "scan", "fix")
"""``maintenance.yaml`` levels (22.8)."""

LIMITS = {"title": 200, "detail": 4000, "location": 300, "rule": 120, "evidence": 10, "item": 500}
"""Upper bounds on scanner-supplied text, and on the number of evidence items."""

RECORD_KEYS = frozenset(
    {"rule", "category", "title", "detail", "location", "severity", "confidence"}
    | {"blast_radius", "effort", "evidence"}
)
"""The keys a scanner record may carry; ``rule``, ``category``, ``title`` and the four scores
are required."""

_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u200e\u200f\u202a-\u202e\u2066-\u2069]")
"""Control characters and bidirectional overrides; ``detail`` may still hold tabs and newlines."""

_LINE = re.compile(r"\d{1,7}(:\d{1,7})?")

MAX_LINE = 20_000
"""Longest scanner line accepted, in characters."""


class FindingError(ValueError):
    """A scanner record or status change the register refuses."""


@dataclass(frozen=True)
class FindingRecord:
    """One parsed scanner finding, before it is matched against the register."""

    repo: str
    rule: str
    category: str
    title: str
    detail: str
    location: str
    severity: int
    confidence: int
    blast_radius: int
    effort: int
    evidence: tuple[str, ...]

    @property
    def fingerprint(self) -> str:
        """The de-duplication key: the same rule at the same place in the same repository."""
        key = "\0".join((self.repo, self.category, self.rule, self.location))
        return hashlib.sha256(key.encode()).hexdigest()


@dataclass(frozen=True)
class Finding:
    """One ``findings`` row."""

    id: str
    repo: str
    fingerprint: str
    title: str
    detail: str
    location: str
    category: str
    severity: int
    confidence: int
    blast_radius: int
    effort: int
    evidence: tuple[str, ...]
    status: str
    link: str | None
    reason: str | None
    first_seen: str
    last_seen: str
    updated: str

    @property
    def priority(self) -> float:
        """Severity x confidence x blast radius / effort (18.7)."""
        return priority(self.severity, self.confidence, self.blast_radius, self.effort)


def priority(severity: int, confidence: int, blast_radius: int, effort: int) -> float:
    """Severity x confidence x blast radius / effort, each 1-5 [DEFAULT formula] (18.7)."""
    return severity * confidence * blast_radius / effort


def action(category: str, confidence: int, level: str) -> str:
    """What Pipeline C may do with a finding (18.5, 18.6).

    Args:
        category: One of ``CHANGE_TYPES``.
        confidence: 1-5.
        level: The repository's ``maintenance.yaml`` level.

    Returns:
        ``fix`` (a fix branch), ``proposal`` (backlog), ``report`` (weekly report only) or
        ``never``. ``fix`` needs level ``fix`` and confidence at least ``MIN_FIX_CONFIDENCE``;
        at level ``scan`` a fixable finding becomes a proposal; at ``off`` everything is report.

    Raises:
        FindingError: Unknown category or level.
    """
    if category not in CHANGE_TYPES or level not in LEVELS:
        raise FindingError(f"unknown category {category!r} or level {level!r}")
    allowed = CHANGE_TYPES[category]
    if allowed == "never" or level == "off":
        return "never" if allowed == "never" else "report"
    if confidence < MIN_FIX_CONFIDENCE:
        return "report"
    if allowed == "fix" and level == "scan":
        return "proposal"
    return allowed


def safe_location(location: str) -> bool:
    """Whether ``location`` is empty or a relative repository path, optionally ``:line[:col]``."""
    if not location:
        return True
    path, _, line = location.partition(":")
    parts = path.split("/")
    return (
        (not line or _LINE.fullmatch(line) is not None)
        and not path.startswith("/")
        and "\\" not in path
        and ".." not in parts
        and "" not in parts
        and _CONTROL.search(location) is None
    )


def _text(record: dict[str, object], key: str, *, required: bool) -> str:
    """A bounded string field of a scanner record, stripped.

    Args:
        record: The decoded record.
        key: The field.
        required: Whether it must be present and not blank.

    Returns:
        The value, or ``""`` when optional and absent.

    Raises:
        FindingError: Wrong type, blank when required, too long, or control characters.
    """
    value = record.get(key, "")
    if not isinstance(value, str):
        raise FindingError(f"{key} must be a string")
    value = value.strip()
    if required and not value:
        raise FindingError(f"{key} is required")
    if len(value) > LIMITS[key]:
        raise FindingError(f"{key} is longer than {LIMITS[key]}")
    if _CONTROL.search(value) or (key != "detail" and ("\n" in value or "\t" in value)):
        raise FindingError(f"{key} has control characters")
    return value


def _score(record: dict[str, object], key: str) -> int:
    """A 1-5 score field of a scanner record.

    Args:
        record: The decoded record.
        key: The field.

    Returns:
        The score.

    Raises:
        FindingError: Missing, not an ``int`` (``bool`` is refused), or out of range.
    """
    value = record.get(key)
    if type(value) is not int or value not in SCORE_RANGE:
        raise FindingError(f"{key} must be a whole number from 1 to 5")
    return value


def parse_record(line: str, repo: str) -> FindingRecord:
    """Parse one ``findings.jsonl`` line written by a scanner container (untrusted).

    Args:
        line: One JSON object.
        repo: The repository the caller scanned; the record cannot name another.

    Returns:
        The record.

    Raises:
        FindingError: Too long, not a JSON object, unknown keys, an unknown category, an
            unsafe location, or any field out of bounds.
    """
    if len(line) > MAX_LINE:
        raise FindingError(f"a finding line is longer than {MAX_LINE}")
    try:
        record = json.loads(line)
    except (ValueError, RecursionError) as exc:
        raise FindingError("not JSON") from exc
    if not isinstance(record, dict):
        raise FindingError("a finding is a JSON object")
    extra = sorted(set(record) - RECORD_KEYS)
    if extra:
        raise FindingError(f"unknown keys {extra}")
    category = record.get("category")
    if not isinstance(category, str) or category not in CHANGE_TYPES:
        raise FindingError(f"unknown category {category!r}")
    location = _text(record, "location", required=False)
    if not safe_location(location):
        raise FindingError("location must be a relative path inside the repository")
    evidence = record.get("evidence", [])
    if not isinstance(evidence, list) or len(evidence) > LIMITS["evidence"]:
        raise FindingError(f"evidence must be a list of at most {LIMITS['evidence']}")
    items = tuple(_text({"item": item}, "item", required=True) for item in evidence)
    return FindingRecord(
        repo=repo,
        rule=_text(record, "rule", required=True),
        category=str(category),
        title=_text(record, "title", required=True),
        detail=_text(record, "detail", required=False),
        location=location,
        severity=_score(record, "severity"),
        confidence=_score(record, "confidence"),
        blast_radius=_score(record, "blast_radius"),
        effort=_score(record, "effort"),
        evidence=items,
    )


class Findings:
    """Pipeline C's view of the ``findings`` table."""

    def __init__(self, conn: sqlite3.Connection, clock: Callable[[], datetime] | None = None):
        """Migrate ``conn`` (autocommit mode) and keep it; ``clock`` gives UTC now by default."""
        conn.row_factory = sqlite3.Row
        migrate(conn)
        self.conn = conn
        self.clock = clock or (lambda: datetime.now(UTC))
        self.lock = threading.RLock()

    def now(self) -> str:
        """The current time as stored."""
        return self.clock().isoformat()

    @contextmanager
    def _write(self) -> Iterator[sqlite3.Connection]:
        """One immediate transaction: committed on success, rolled back on any error.

        Yields:
            sqlite3.Connection: The connection, inside the transaction.

        Raises:
            BaseException: Whatever the body raised, after the rollback.
        """
        with self.lock:
            self.conn.execute("BEGIN IMMEDIATE")
            try:
                yield self.conn
            except BaseException:
                self.conn.execute("ROLLBACK")
                raise
            self.conn.execute("COMMIT")

    # Written by the local agent (f1-f3) ----------------------------------------------------

    def _record(self, finding: FindingRecord, now: str) -> tuple[str, bool]:
        """Add a scanned finding to the register, or update the one with its fingerprint.

        New (no row with this ``repo`` and ``fingerprint``): insert with id ``new_id()``,
        ``status = 'open'``, ``evidence_json = json.dumps(list(finding.evidence))``, and
        ``first_seen == last_seen == updated == now``. Existing: update ``title``,
        ``detail``, the four scores, ``evidence_json``, ``last_seen`` and ``updated``; keep
        ``id``, ``first_seen``, ``status``, ``link`` and ``reason`` - except that a ``fixed``
        finding seen again is a regression: set ``status = 'open'``, ``link = NULL`` and
        ``reason = 'seen again after fix'``.

        Args:
            finding: A parsed record.
            now: The timestamp string to store.

        Returns:
            The finding's id, and whether it was new.
        """
        row = self.conn.execute(
            "SELECT id, status FROM findings WHERE repo = ? AND fingerprint = ?",
            (finding.repo, finding.fingerprint),
        ).fetchone()
        if row is None:
            fid = new_id()
            self.conn.execute(
                "INSERT INTO findings "
                "(id, repo, fingerprint, title, detail, location, category, "
                "severity, confidence, blast_radius, effort, evidence_json, "
                "status, link, reason, first_seen, last_seen, updated) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', NULL, NULL, ?, ?, ?)",
                (
                    fid,
                    finding.repo,
                    finding.fingerprint,
                    finding.title,
                    finding.detail,
                    finding.location,
                    finding.category,
                    finding.severity,
                    finding.confidence,
                    finding.blast_radius,
                    finding.effort,
                    json.dumps(list(finding.evidence)),
                    now,
                    now,
                    now,
                ),
            )
            return (fid, True)
        regression = row["status"] == "fixed"
        self.conn.execute(
            "UPDATE findings SET title = ?, detail = ?, severity = ?, confidence = ?, "
            "blast_radius = ?, effort = ?, evidence_json = ?, last_seen = ?, updated = ?, "
            "status = CASE WHEN ? THEN 'open' ELSE status END, "
            "link = CASE WHEN ? THEN NULL ELSE link END, "
            "reason = CASE WHEN ? THEN 'seen again after fix' ELSE reason END "
            "WHERE id = ?",
            (
                finding.title,
                finding.detail,
                finding.severity,
                finding.confidence,
                finding.blast_radius,
                finding.effort,
                json.dumps(list(finding.evidence)),
                now,
                now,
                regression,
                regression,
                regression,
                row["id"],
            ),
        )
        return (row["id"], False)

    def record(self, finding: FindingRecord) -> tuple[str, bool]:
        """Add a scanned finding to the register, or update the one with its fingerprint.

        New (no row with this ``repo`` and ``fingerprint``): insert with id ``new_id()``,
        ``status = 'open'``, ``evidence_json = json.dumps(list(finding.evidence))``, and
        ``first_seen == last_seen == updated == self.now()``. Existing: update ``title``,
        ``detail``, the four scores, ``evidence_json``, ``last_seen`` and ``updated``; keep
        ``id``, ``first_seen``, ``status``, ``link`` and ``reason`` - except that a ``fixed``
        finding seen again is a regression: set ``status = 'open'``, ``link = NULL`` and
        ``reason = 'seen again after fix'``. One ``with self._write():`` block.

        Args:
            finding: A parsed record.

        Returns:
            The finding's id, and whether it was new.
        """
        with self._write():
            return self._record(finding, self.now())

    def import_scan(
        self,
        repo: str,
        records: Iterable[FindingRecord],
        scanned: datetime,
        *,
        complete: bool,
    ) -> bool:
        """Take in one whole scan of ``repo``.

        ``scanned`` must be timezone-aware and no more than one hour ahead of
        ``self.clock()``, else ``FindingError``: a wrong future time would block
        every later scan.

        Returns False and changes nothing when ``scanned`` is not later than the
        newest ``last_seen`` of ``repo`` (compare as datetimes), so one scan
        never counts twice; records each distinct fingerprint once with
        ``scanned.astimezone(UTC).isoformat()`` in place of now, the form
        ``record`` stores. A record of another repo raises ``FindingError``, and
        the whole import is rolled back.

        When ``complete`` is true, closes what the scan no longer sees: every
        finding of ``repo`` in status ``open`` or ``unconfirmed`` whose
        ``last_seen`` is older than ``scanned`` becomes ``fixed``, with
        ``reason = "not in the scan of <date>"``, ``link = NULL`` and
        ``updated`` now. ``record`` already reopens a fixed finding that is seen
        again. Other statuses stay. An incomplete scan closes nothing, because a
        check that did not finish says nothing.

        Closing unseen findings is right only while the scan is the register's
        only source.

        Args:
            repo: The repository being scanned.
            records: Parsed scan records.
            scanned: The scan timestamp (timezone-aware).
            complete: Whether the scan completed fully.

        Returns:
            True on success, False if the scan is stale.

        Raises:
            FindingError: ``scanned`` is naive, too far in the future, or a
                record belongs to another repo.
        """
        if scanned.tzinfo is None:
            raise FindingError("scanned must be timezone-aware")
        if scanned > self.clock() + timedelta(hours=1):
            raise FindingError("scanned is more than one hour in the future")

        with self._write():
            scanned_utc = scanned.astimezone(UTC)
            scanned_iso = scanned_utc.isoformat()
            scanned_now = self.now()

            # Check for stale scan: compare with newest last_seen of repo
            row = self.conn.execute(
                "SELECT MAX(last_seen) AS mx FROM findings WHERE repo = ?",
                (repo,),
            ).fetchone()
            if row["mx"] is not None:
                newest = datetime.fromisoformat(row["mx"]).replace(tzinfo=UTC)
                if scanned_utc <= newest:
                    return False

            # Collect distinct fingerprints and record each
            seen_fps: set[str] = set()
            for rec in records:
                if rec.repo != repo:
                    raise FindingError("record belongs to another repo")
                if rec.fingerprint not in seen_fps:
                    seen_fps.add(rec.fingerprint)
                    self._record(rec, scanned_iso)

            # Close unseen findings if complete
            if complete:
                self.conn.execute(
                    "UPDATE findings SET status = 'fixed', link = NULL, "
                    "reason = ?, updated = ? WHERE repo = ? AND "
                    "status IN ('open', 'unconfirmed') AND last_seen < ?",
                    (
                        f"not in the scan of {scanned_utc.strftime('%Y-%m-%d')}",
                        scanned_now,
                        repo,
                        scanned_iso,
                    ),
                )

            return True

    def register(self, repo: str, *, statuses: tuple[str, ...] = STATUSES) -> list[Finding]:
        """The repository's findings in ``statuses``, highest ``priority`` first.

        Ties: older ``first_seen`` first, then ``id``. Sort in Python with the ``priority``
        property; never format ``statuses`` into SQL (use ``?`` placeholders).

        Args:
            repo: The repository.
            statuses: Which statuses to include; each must be in ``STATUSES``.

        Returns:
            The findings.

        Raises:
            FindingError: An unknown status.
        """
        for s in statuses:
            if s not in STATUSES:
                raise FindingError(f"unknown status: {s!r}")
        if not statuses:
            return []
        placeholders = ",".join("?" * len(statuses))
        sql = f"SELECT * FROM findings WHERE repo = ? AND status IN ({placeholders})"
        rows = self.conn.execute(sql, (repo, *statuses)).fetchall()
        findings = [_finding(row) for row in rows]
        findings.sort(key=lambda f: (-f.priority, f.first_seen, f.id))
        return findings

    def export_jsonl(self, repo: str) -> str:
        """The repository's register as ``findings.jsonl`` text, one finding per line by ``id``.

        Each line is ``json.dumps(obj, sort_keys=True)`` of a dict with keys ``id``,
        ``category``, ``title``, ``location``, ``severity``, ``confidence``, ``blast_radius``,
        ``effort``, ``priority`` (rounded to 2 places), ``evidence`` (list), ``status``,
        ``link``, ``first_seen`` and ``last_seen``. Every line ends with a newline; an empty
        register is ``""``.

        Args:
            repo: The repository.

        Returns:
            The text.
        """
        rows = self.conn.execute(
            "SELECT * FROM findings WHERE repo = ? ORDER BY id", (repo,)
        ).fetchall()
        dicts = []
        for row in rows:
            f = _finding(row)
            d = {
                "id": f.id,
                "category": f.category,
                "title": f.title,
                "location": f.location,
                "severity": f.severity,
                "confidence": f.confidence,
                "blast_radius": f.blast_radius,
                "effort": f.effort,
                "priority": round(f.priority, 2),
                "evidence": list(f.evidence),
                "status": f.status,
                "link": f.link,
                "first_seen": f.first_seen,
                "last_seen": f.last_seen,
            }
            dicts.append(d)
        return "".join(json.dumps(d, sort_keys=True) + "\n" for d in dicts)

    # Written by Claude ---------------------------------------------------------------------

    def get(self, finding_id: str) -> Finding:
        """One finding.

        Args:
            finding_id: The finding.

        Returns:
            The finding.

        Raises:
            KeyError: No such finding.
        """
        row = self.conn.execute("SELECT * FROM findings WHERE id = ?", (finding_id,)).fetchone()
        if row is None:
            raise KeyError(finding_id)
        return _finding(row)

    def set_status(
        self, finding_id: str, status: str, *, link: str | None = None, reason: str | None = None
    ) -> None:
        """Move a finding to ``status`` along ``MOVES``.

        ``fix-in-review`` needs ``link`` = its review request (``RR-...``); ``proposed`` needs
        ``link`` = its work item (``WI-...``); ``wont-fix`` needs a ``reason``. Any other move
        clears ``link`` unless it goes to ``fixed``, which keeps the review request.

        Args:
            finding_id: The finding.
            status: The new status.
            link: The review request or work item, where required.
            reason: Why, where required; kept for the report.

        Raises:
            FindingError: Unknown status, a move ``MOVES`` does not allow, or a missing or
                malformed link or reason.
        """  # noqa: DOC502 KeyError from get
        if status not in STATUSES:
            raise FindingError(f"unknown status {status!r}")
        prefix = {"fix-in-review": "RR-", "proposed": "WI-"}.get(status)
        if prefix and not (link and re.fullmatch(rf"{prefix}[0-9A-F]{{6,8}}", link)):
            raise FindingError(f"{status} needs a {prefix}... link")
        if status == "wont-fix" and not (reason and reason.strip()):
            raise FindingError("wont-fix needs a reason")
        with self._write():
            current = self.get(finding_id)
            if status not in MOVES[current.status]:
                raise FindingError(f"{current.id} cannot go from {current.status} to {status}")
            kept = current.link if status == "fixed" else None
            self.conn.execute(
                "UPDATE findings SET status = ?, link = ?, reason = ?, updated = ? WHERE id = ?",
                (
                    status,
                    link if prefix else kept,
                    (reason or "").strip() or None,
                    self.now(),
                    current.id,
                ),
            )


def new_id() -> str:
    """A fresh finding id, ``F-`` and six upper-case hex digits."""
    return f"F-{secrets.token_hex(3).upper()}"


def _finding(row: sqlite3.Row) -> Finding:
    """A ``Finding`` from a ``findings`` row."""
    return Finding(
        id=row["id"],
        repo=row["repo"],
        fingerprint=row["fingerprint"],
        title=row["title"],
        detail=row["detail"],
        location=row["location"],
        category=row["category"],
        severity=int(row["severity"]),
        confidence=int(row["confidence"]),
        blast_radius=int(row["blast_radius"]),
        effort=int(row["effort"]),
        evidence=tuple(json.loads(row["evidence_json"])),
        status=row["status"],
        link=row["link"],
        reason=row["reason"],
        first_seen=row["first_seen"],
        last_seen=row["last_seen"],
        updated=row["updated"],
    )
