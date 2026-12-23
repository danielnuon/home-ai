"""The local reviewer's verdict format (spec v2 9.3.1 step 8, decision 259).

The reviewer persona reviews a diff in a fresh session and must answer in this strict JSON shape;
anything else is not a review. Its probe tests are run in the sandbox, and a failing probe is a
blocking finding. Pure functions: no files, no clock, no model. Queue tasks vd1-vd2 write the
bodies; the docstrings and constants are the contract (pinned in ``test_factory_contracts.py``).
This file is itself a protected path.
"""

import dataclasses
import json
import re
from typing import Any

VERDICTS = ("approve", "changes")
SEVERITIES = ("blocking", "minor")
MAX_FINDINGS = 30
MAX_PROBES = 10
MAX_WHY = 500
"""Characters in one finding's ``why``."""
MAX_PROBE_CODE = 4000
"""Characters in one probe's ``code``."""
MAX_TEXT = 60_000
"""Characters in the whole reply; a longer reply is refused unread."""
PROBE_NAME = r"^test_[a-z0-9_]{1,60}$"
PROBE_HEADER = '"""Reviewer probe tests (generated; not committed)."""'
"""First line of :func:`probe_module`'s text."""


class VerdictError(ValueError):
    """The reply is not a valid verdict; the message says why."""


@dataclasses.dataclass(frozen=True)
class Finding:
    """One finding: a repo-relative ``file``, a 1-based ``line``, a severity and why."""

    file: str
    line: int
    severity: str
    why: str


@dataclasses.dataclass(frozen=True)
class Probe:
    """One probe test: its function name and its full source (one ``def`` with its imports)."""

    name: str
    code: str


@dataclasses.dataclass(frozen=True)
class Verdict:
    """A parsed verdict."""

    verdict: str
    findings: tuple[Finding, ...]
    probes: tuple[Probe, ...]


def _extract_json(text: str) -> str:
    """Extract JSON from the last fenced block, or the whole stripped text."""
    lines = text.splitlines()
    last_block: list[str] | None = None
    in_block = False
    block_lines: list[str] = []
    for line in lines:
        if not in_block:
            if line == "```json":
                in_block = True
                block_lines = []
        elif line == "```":
            last_block = block_lines
            in_block = False
        else:
            block_lines.append(line)
    return "\n".join(last_block) if last_block is not None else text.strip()


def _check_file(data: dict[str, Any], index: int) -> str:
    """Validate the file field of a finding."""
    file_val = data["file"]
    if not isinstance(file_val, str) or not file_val:
        raise VerdictError(f"finding {index}: file must be a non-empty string")
    if file_val.startswith("/"):
        raise VerdictError(f"finding {index}: file must not start with /")
    if ".." in file_val.split("/"):
        raise VerdictError(f"finding {index}: file must not contain .. part")
    if "\\" in file_val:
        raise VerdictError(f"finding {index}: file must not contain backslash")
    return file_val


def _check_line(data: dict[str, Any], index: int) -> int:
    """Validate the line field of a finding."""
    line_val = data["line"]
    if isinstance(line_val, bool) or not isinstance(line_val, int):
        raise VerdictError(f"finding {index}: line must be an int, not bool")
    if line_val < 1:
        raise VerdictError(f"finding {index}: line must be >= 1")
    return line_val


def _check_severity(data: dict[str, Any], index: int) -> str:
    """Validate the severity field of a finding."""
    severity = data["severity"]
    if severity not in SEVERITIES:
        raise VerdictError(f"finding {index}: invalid severity: {severity!r}")
    return str(severity)


def _check_why(data: dict[str, Any], index: int) -> str:
    """Validate the why field of a finding."""
    why = data["why"]
    if not isinstance(why, str) or not why:
        raise VerdictError(f"finding {index}: why must be a non-empty string")
    if len(why) > MAX_WHY:
        raise VerdictError(f"finding {index}: why exceeds {MAX_WHY} characters")
    return why


def _validate_finding(data: dict[str, Any], index: int) -> Finding:
    """Validate a single finding dict and return a Finding."""
    if set(data.keys()) != {"file", "line", "severity", "why"}:
        raise VerdictError(f"finding {index} has wrong keys")
    file_val = _check_file(data, index)
    line_val = _check_line(data, index)
    severity = _check_severity(data, index)
    why = _check_why(data, index)
    return Finding(file=file_val, line=line_val, severity=severity, why=why)


def _check_probe_name(data: dict[str, Any], index: int, seen: set[str]) -> str:
    """Validate the name field of a probe."""
    name = data["name"]
    if not isinstance(name, str):
        raise VerdictError(f"probe {index}: name must be a string")
    if not re.match(PROBE_NAME, name):
        raise VerdictError(f"probe {index}: invalid name: {name!r}")
    if name in seen:
        raise VerdictError(f"probe {index}: duplicate name: {name!r}")
    seen.add(name)
    return name


def _check_probe_code(data: dict[str, Any], index: int, name: str) -> str:
    """Validate the code field of a probe."""
    code = data["code"]
    if not isinstance(code, str):
        raise VerdictError(f"probe {index}: code must be a string")
    if len(code) > MAX_PROBE_CODE:
        raise VerdictError(f"probe {index}: code exceeds {MAX_PROBE_CODE} characters")
    if f"def {name}(" not in code:
        raise VerdictError(f"probe {index}: code must contain def {name}(")
    return code


def _validate_probe(data: dict[str, Any], index: int, seen: set[str]) -> Probe:
    """Validate a single probe dict and return a Probe."""
    if set(data.keys()) != {"name", "code"}:
        raise VerdictError(f"probe {index} has wrong keys")
    name = _check_probe_name(data, index, seen)
    code = _check_probe_code(data, index, name)
    return Probe(name=name, code=code)


def _validate_keys(data: dict[str, Any]) -> None:
    """Validate that data has exactly the expected keys."""
    expected_keys = {"verdict", "findings", "probes"}
    if set(data.keys()) != expected_keys:
        extra = set(data.keys()) - expected_keys
        missing = expected_keys - set(data.keys())
        parts = []
        if extra:
            parts.append(f"extra keys: {extra}")
        if missing:
            parts.append(f"missing keys: {missing}")
        raise VerdictError("; ".join(parts))


def _validate_verdict(data: dict[str, Any]) -> str:
    """Validate and return the verdict string."""
    verdict = data["verdict"]
    if verdict not in VERDICTS:
        raise VerdictError(f"invalid verdict: {verdict!r}")
    return str(verdict)


def _validate_findings(data: dict[str, Any]) -> list[Finding]:
    """Validate and return the list of findings."""
    findings_data = data["findings"]
    if not isinstance(findings_data, list):
        raise VerdictError("findings is not a list")
    if len(findings_data) > MAX_FINDINGS:
        raise VerdictError(f"too many findings: {len(findings_data)}")
    findings = []
    for i, f in enumerate(findings_data):
        if not isinstance(f, dict):
            raise VerdictError(f"finding {i} is not an object")
        findings.append(_validate_finding(f, i))
    return findings


def _validate_probes(data: dict[str, Any]) -> list[Probe]:
    """Validate and return the list of probes."""
    probes_data = data["probes"]
    if not isinstance(probes_data, list):
        raise VerdictError("probes is not a list")
    if len(probes_data) > MAX_PROBES:
        raise VerdictError(f"too many probes: {len(probes_data)}")
    probes = []
    seen_names: set[str] = set()
    for i, p in enumerate(probes_data):
        if not isinstance(p, dict):
            raise VerdictError(f"probe {i} is not an object")
        probes.append(_validate_probe(p, i, seen_names))
    return probes


def _check_approve_consistency(verdict: str, findings: list[Finding]) -> None:
    """Raise if approve has any blocking finding."""
    if verdict == "approve":
        for f in findings:
            if f.severity == "blocking":
                raise VerdictError("approve with blocking finding is inconsistent")


def parse_verdict(text: str) -> Verdict:
    """Parse the reviewer's reply strictly.

    Refuse a reply longer than :data:`MAX_TEXT`. The JSON is the body of the last fenced block
    that opens with a line exactly ```` ```json ```` and closes with a line exactly ```` ``` ````;
    with no such block, the whole stripped text. It must decode (``json.loads``) to an object
    with exactly the keys ``verdict``, ``findings`` and ``probes``. ``verdict`` is in
    :data:`VERDICTS`. ``findings`` is a list of at most :data:`MAX_FINDINGS` objects with exactly
    ``file`` (a non-empty string that does not start with ``/``, contains no ``..`` part and no
    backslash), ``line`` (an ``int``, not ``bool``, >= 1), ``severity`` (in :data:`SEVERITIES`)
    and ``why`` (a non-empty string of at most :data:`MAX_WHY` characters). ``probes`` is a list
    of at most :data:`MAX_PROBES` objects with exactly ``name`` (matching :data:`PROBE_NAME`,
    unique within the reply) and ``code`` (a string of at most :data:`MAX_PROBE_CODE`
    characters that contains ``def <name>(``). A verdict of ``approve`` with any ``blocking``
    finding is refused as inconsistent.

    Args:
        text: The reviewer's whole reply.

    Returns:
        The verdict.

    Raises:
        VerdictError: Naming the first problem found.
    """
    if len(text) > MAX_TEXT:
        raise VerdictError(f"reply exceeds {MAX_TEXT} characters")

    json_text = _extract_json(text)

    try:
        data = json.loads(json_text)
    except json.JSONDecodeError as exc:
        raise VerdictError(f"invalid JSON: {exc}") from exc

    if not isinstance(data, dict):
        raise VerdictError("JSON is not an object")

    _validate_keys(data)
    verdict = _validate_verdict(data)
    findings = _validate_findings(data)
    probes = _validate_probes(data)
    _check_approve_consistency(verdict, findings)

    return Verdict(verdict=verdict, findings=tuple(findings), probes=tuple(probes))


def probe_module(probes: tuple[Probe, ...]) -> str:
    """The probes as one pytest module, in the given order.

    The text is :data:`PROBE_HEADER` as its first line, a blank line, then each probe's
    ``code`` stripped of surrounding blank lines, separated by two blank lines, ending with
    one newline. With no probes, just the header line and a newline.

    Args:
        probes: The verdict's probes.

    Returns:
        The module text.
    """
    stripped = [p.code.strip("\n").rstrip() for p in probes]
    if not stripped:
        return PROBE_HEADER + "\n"
    return PROBE_HEADER + "\n\n" + "\n\n\n".join(stripped) + "\n"


def blocks(verdict: Verdict, probe_failures: int) -> bool:
    """Whether the review blocks the merge.

    True when the verdict is ``changes``, any finding is ``blocking``, or ``probe_failures > 0``.

    Args:
        verdict: The parsed verdict.
        probe_failures: Probe tests that failed in the sandbox.

    Returns:
        Whether it blocks.
    """
    if verdict.verdict == "changes":
        return True
    if any(f.severity == "blocking" for f in verdict.findings):
        return True
    return probe_failures > 0
