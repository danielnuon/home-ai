"""Parse ruff and mypy scan output into FindingRecord tuples.

Scanners are untrusted: all text is sanitised and bounded before being
passed through ``parse_record``.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable
from typing import Any

from aiplatform.maintenance.findings import LIMITS, FindingRecord, parse_record

RAW_LINE_LIMIT = 8192
_RUFF_LINE = re.compile(
    r"^(?P<path>[^:]+):(?P<line>\d+):(?P<col>\d+): "
    r"(?P<code>invalid-syntax:|[A-Z]+[0-9]+) (?:\[\*\] )?(?P<message>.+)$"
)
_MYPY_LINE = re.compile(
    r"^(?P<path>[^:]+):(?P<line>\d+)"
    r"(?::(?P<col>\d+))?: error: "
    r"(?P<message>.+?)(?:\s+\[(?P<code>[^\]]+)\])?$"
)


def _cut(text: str, limit_key: str) -> str:
    """Trim *text* to the limit for *limit_key* in LIMITS."""
    max_len = LIMITS.get(limit_key, len(text))
    return text[:max_len]


def _scrub(text: str) -> str:
    """Replace control characters with spaces."""
    return re.sub(
        r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u200e\u200f\u202a-\u202e\u2066-\u2069]",
        " ",
        text,
    )


def _ruff_scores(code: str) -> tuple[str, int, int, int, int]:
    """Return (category, severity, confidence, blast_radius, effort) for a ruff code."""
    if code == "invalid-syntax":
        return ("bug", 5, 5, 3, 1)
    if code.startswith("S"):
        return ("security", 4, 3, 2, 2)
    return ("readability", 2, 5, 1, 1)


def _mypy_scores() -> tuple[str, int, int, int, int]:
    """Return (category, severity, confidence, blast_radius, effort) for mypy."""
    return ("bug", 3, 4, 2, 2)


def _build_records(
    groups: dict[tuple[str, str], dict[str, Any]],
    tool_name: str,
    score_fn: Callable[[str], tuple[str, int, int, int, int]],
    repo: str,
) -> tuple[FindingRecord, ...]:
    """Build FindingRecord tuples from grouped parse results.

    Args:
        groups: The grouping dict keyed by (path, code) with title,
            evidence_order, and evidence_set values.
        tool_name: The tool prefix for the rule string (e.g. "ruff" or "mypy").
        score_fn: A callable that maps a code string to
            (category, severity, confidence, blast_radius, effort).
        repo: The repository name.

    Returns:
        A tuple of distinct FindingRecord objects in first-seen order.
    """
    results: list[FindingRecord] = []
    for info in groups.values():
        path = info["path"]
        code = info["code"]
        category, sev, conf, br, eff = score_fn(code)
        seen: set[str] = set()
        evidence_list: list[str] = []
        for e in info["evidence_order"]:
            if e not in seen:
                seen.add(e)
                evidence_list.append(e)
        evidence_list = evidence_list[: LIMITS["evidence"]]
        evidence_trimmed = [_cut(_scrub(e), "item") for e in evidence_list]
        n = len(info["evidence_set"])
        detail = f"{n} place{'s' if n != 1 else ''}"
        rule = f"{tool_name}:{code}"

        record: dict[str, Any] = {
            "rule": rule,
            "category": category,
            "title": info["title"],
            "detail": detail,
            "location": path,
            "severity": sev,
            "confidence": conf,
            "blast_radius": br,
            "effort": eff,
            "evidence": evidence_trimmed,
        }

        try:
            parsed = parse_record(json.dumps(record, ensure_ascii=False), repo)
            results.append(parsed)
        except ValueError:
            pass

    return tuple(results)


def ruff_records(text: str, repo: str) -> tuple[FindingRecord, ...]:
    """Parse ruff scan output into FindingRecord tuples.

    Each unique (path, code) pair produces one record.  Lines that do not
    match the expected ruff format are silently ignored.

    Args:
        text: The full stdout of a ruff check.
        repo: The repository name.

    Returns:
        A tuple of distinct FindingRecord objects in first-seen order.
    """
    groups: dict[tuple[str, str], dict[str, Any]] = {}

    for raw_line in text.splitlines():
        if len(raw_line) > RAW_LINE_LIMIT:
            continue
        line = _scrub(raw_line)
        m = _RUFF_LINE.match(line)
        if m is None:
            continue
        path = m.group("path")
        code = m.group("code")
        # invalid-syntax appears as "invalid-syntax:" in ruff output
        if code == "invalid-syntax:":
            code = "invalid-syntax"
        message = m.group("message").strip()
        key = (path, code)
        if key not in groups:
            groups[key] = {
                "path": path,
                "code": code,
                "title": _cut(_scrub(message), "title"),
                "evidence_order": [line],
                "evidence_set": {line},
            }
        else:
            info = groups[key]
            if line not in info["evidence_set"]:
                info["evidence_set"].add(line)
                info["evidence_order"].append(line)

    return _build_records(groups, "ruff", _ruff_scores, repo)


def mypy_records(text: str, repo: str) -> tuple[FindingRecord, ...]:  # noqa: C901
    """Parse mypy scan output into FindingRecord tuples.

    Only ``error`` lines are considered; notes and summaries are ignored.
    Each unique (path, code) pair produces one record.

    Args:
        text: The full stdout of a mypy invocation.
        repo: The repository name.

    Returns:
        A tuple of distinct FindingRecord objects in first-seen order.
    """
    groups: dict[tuple[str, str], dict[str, Any]] = {}

    for raw_line in text.splitlines():
        if len(raw_line) > RAW_LINE_LIMIT:
            continue
        line = _scrub(raw_line)
        m = _MYPY_LINE.match(line)
        if m is None:
            continue
        path = m.group("path")
        code = m.group("code")
        if code is None:
            code = "misc"
        message = m.group("message").strip()
        key = (path, code)
        if key not in groups:
            groups[key] = {
                "path": path,
                "code": code,
                "title": _cut(_scrub(message), "title"),
                "evidence_order": [line],
                "evidence_set": {line},
            }
        else:
            info = groups[key]
            if line not in info["evidence_set"]:
                info["evidence_set"].add(line)
                info["evidence_order"].append(line)

    results: list[FindingRecord] = []
    for info in groups.values():
        path = info["path"]
        code = info["code"]
        category, sev, conf, br, eff = _mypy_scores()
        seen: set[str] = set()
        evidence_list: list[str] = []
        for e in info["evidence_order"]:
            if e not in seen:
                seen.add(e)
                evidence_list.append(e)
        evidence_list = evidence_list[: LIMITS["evidence"]]
        evidence_trimmed = [_cut(_scrub(e), "item") for e in evidence_list]
        n = len(info["evidence_set"])
        detail = f"{n} place{'s' if n != 1 else ''}"
        rule = f"mypy:{code}"

        record: dict[str, Any] = {
            "rule": rule,
            "category": category,
            "title": info["title"],
            "detail": detail,
            "location": path,
            "severity": sev,
            "confidence": conf,
            "blast_radius": br,
            "effort": eff,
            "evidence": evidence_trimmed,
        }

        try:
            parsed = parse_record(json.dumps(record, ensure_ascii=False), repo)
            results.append(parsed)
        except ValueError:
            pass

    return tuple(results)


_VULTURE_LINE = re.compile(
    r"^(?P<path>[^:]+):(?P<line>\d+): (?P<message>.+?) \((?P<conf>\d+)% confidence\)$"
)


def _truncate_sha(text: str, limit_key: str) -> str:
    """Cut *text* to *limit_key* and append SHA-256 fingerprint if over limit.

    Args:
        text: The text to possibly truncate.
        limit_key: The LIMITS key for the max length.

    Returns:
        The truncated text, suffixed with ``#`` and 12 hex chars of the hash
        when *text* exceeds the limit.
    """
    max_len = LIMITS.get(limit_key, len(text))
    if len(text) <= max_len:
        return text
    h = hashlib.sha256(text.encode()).hexdigest()[:12]
    suffix = "#" + h
    return text[: max_len - len(suffix)] + suffix


def vulture_records(text: str, repo: str) -> tuple[FindingRecord, ...]:
    """Parse vulture scan output into FindingRecord tuples.

    Each line has the form ``path:line: message (NN% confidence)``.
    Duplicate messages at the same path are deduplicated.

    Args:
        text: The full stdout of a vulture run.
        repo: The repository name.

    Returns:
        A tuple of distinct FindingRecord objects in first-seen order.
    """
    seen: dict[tuple[str, str], None] = {}
    results: list[FindingRecord] = []

    for raw_line in text.splitlines():
        if len(raw_line) > RAW_LINE_LIMIT:
            continue
        line = _scrub(raw_line)
        m = _VULTURE_LINE.match(line)
        if m is None:
            continue
        path = m.group("path")
        message = m.group("message").strip()
        conf_str = m.group("conf")
        try:
            conf = int(conf_str)
        except ValueError:
            continue

        key = (path, message)
        if key in seen:
            continue
        seen[key] = None

        is_100 = conf == 100
        severity = 2 if is_100 else 3
        confidence = 5 if is_100 else 1

        rule_text = f"vulture:{message}"
        rule = _truncate_sha(rule_text, "rule")
        title = _truncate_sha(message, "title")

        # evidence: line without its line number
        evidence_line = _scrub(line)
        # Remove "path:line: " prefix to get the part without line number
        path_colon = path + ":"
        idx = evidence_line.index(path_colon) if evidence_line.startswith(path_colon) else -1
        if idx >= 0:
            rest = evidence_line[idx + len(path_colon) :]
            # Skip the line number and following ": "
            colon_idx = rest.find(":")
            evidence_val = rest[colon_idx + 2 :] if colon_idx >= 0 else rest
        else:
            evidence_val = evidence_line

        evidence_val = _cut(evidence_val, "item")

        record: dict[str, Any] = {
            "rule": rule,
            "category": "dead-code",
            "title": title,
            "detail": "",
            "location": path,
            "severity": severity,
            "confidence": confidence,
            "blast_radius": 1,
            "effort": 1,
            "evidence": [evidence_val],
        }

        try:
            parsed = parse_record(json.dumps(record, ensure_ascii=False), repo)
            results.append(parsed)
        except ValueError:
            pass

    return tuple(results)


_HEADING = re.compile(r"^={2,}\s*(.+?)\s*={2,}$")


def _parse_pytest_prefix(prefix: str) -> tuple[str, str, str] | None:
    """Parse a FAILED or ERROR prefix into (node, path, rule_part).

    Returns None when *prefix* is neither FAILED nor ERROR, or when
    a FAILED node lacks ``::``.

    Args:
        prefix: The text before " - " in a pytest short-summary line.

    Returns:
        A tuple of (node, path, rule_part) or ``None``.
    """
    if prefix.startswith("FAILED "):
        node = prefix[7:]
        if "::" not in node:
            return None
        path = node.split("::")[0]
        rule_part = node[node.index("::") + 2 :]
        return node, path, rule_part

    if prefix.startswith("ERROR "):
        node = prefix[6:]
        if "::" in node:
            path = node.split("::")[0]
            rule_part = node[node.index("::") + 2 :]
        else:
            path = node
            rule_part = "collection"
        return node, path, rule_part

    return None


def pytest_records(text: str, repo: str) -> tuple[FindingRecord, ...]:
    """Parse pytest short-summary output into FindingRecord tuples.

    Only lines after the last pytest heading (a line of ``=`` surrounding
    ``short test summary info``) are considered.  Lines before the heading
    are ignored even if they look like ``FAILED`` or ``ERROR`` lines.
    Failed nodes must contain ``::``.  Duplicate node ids produce one
    record.  Node identifiers longer than 2000 characters are skipped.
    The detail field is clipped to ``LIMITS['detail']`` and the evidence
    node id is clipped to ``LIMITS['item']`` via ``_cut``.

    Args:
        text: The short-summary portion of pytest output.
        repo: The repository name.

    Returns:
        A tuple of distinct FindingRecord objects in first-seen order.
    """
    seen_nodes: dict[str, dict[str, Any]] = {}

    lines = text.splitlines()

    # Find the last pytest heading line index
    heading_idx = -1
    for i, raw_line in enumerate(lines):
        stripped = raw_line.strip().strip("=").strip()
        if stripped == "short test summary info":
            heading_idx = i

    for i, raw_line in enumerate(lines):
        # Skip lines at or before the last heading
        if heading_idx >= 0 and i <= heading_idx:
            continue

        line = _scrub(raw_line)

        # Partition at first " - " to get prefix and message
        prefix, _, message = line.partition(" - ")

        info = _parse_pytest_prefix(prefix)
        if info is None:
            continue

        node, path, rule_part = info

        # Skip nodes longer than 2000 chars
        if len(node) > 2000:
            continue

        message = message.strip()

        if node in seen_nodes:
            continue

        rule = _truncate_sha(f"pytest:{rule_part}", "rule")
        title = _truncate_sha(f"{node} fails", "title")

        seen_nodes[node] = {
            "rule": rule,
            "category": "bug",
            "title": title,
            "detail": _cut(message, "detail"),
            "location": path,
            "severity": 4,
            "confidence": 5,
            "blast_radius": 3,
            "effort": 2,
            "evidence": [_cut(node, "item")],
        }

    results: list[FindingRecord] = []
    for record_info in seen_nodes.values():
        try:
            parsed = parse_record(json.dumps(record_info, ensure_ascii=False), repo)
            results.append(parsed)
        except ValueError:
            pass

    return tuple(results)


PARSERS: dict[str, Callable[[str, str], tuple[FindingRecord, ...]]] = {
    "ruff": ruff_records,
    "mypy": mypy_records,
    "vulture": vulture_records,
    "pytest": pytest_records,
}
