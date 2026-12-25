"""Persist benchmark cards on disk as JSON.

- `cards_to_json` serialises cards to a JSON string.
- `cards_from_json` deserialises and validates a JSON string back to cards.
- `save_cards` atomically writes cards to a file.
"""

from __future__ import annotations

import contextlib
import json
import math
import os
import tempfile
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

from aiplatform.inference.families import Family
from aiplatform.inference.selector.bench import Card

VERSION = 1
MAX_BYTES = 2_000_000


def _validate_iso_time(text: str) -> None:
    """Raise ValueError if *text* is not a valid ISO-8601 datetime with offset."""
    try:
        dt = datetime.fromisoformat(text)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"measured is not a valid ISO time: {text!r}") from exc
    if dt.tzinfo is None:
        raise ValueError(f"measured must have a timezone offset: {text!r}")


def _validate_non_negative(value: float, name: str) -> None:
    """Raise ValueError if *value* is negative, NaN, or infinity."""
    try:
        fval = float(value)
    except OverflowError as exc:
        raise ValueError(f"{name} value too large: {value!r}") from exc
    if math.isnan(fval):
        raise ValueError(f"{name} must not be NaN")
    if math.isinf(fval):
        raise ValueError(f"{name} must not be infinite")
    if fval < 0:
        raise ValueError(f"{name} must not be negative")


def _validate_rate(value: float, name: str) -> None:
    """Raise ValueError if *value* is not in [0, 1]."""
    try:
        fval = float(value)
    except OverflowError as exc:
        raise ValueError(f"{name} value too large: {value!r}") from exc
    if math.isnan(fval):
        raise ValueError(f"{name} must not be NaN")
    if math.isinf(fval):
        raise ValueError(f"{name} must not be infinite")
    if fval < 0 or fval > 1:
        raise ValueError(f"{name} must be between 0 and 1, got {value}")


def _validate_int(value: object, name: str) -> int:
    """Validate that *value* is an int (not bool) and non-negative."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be an int, not bool")
    if not isinstance(value, int):
        raise ValueError(f"{name} must be an int")
    if value < 0:
        raise ValueError(f"{name} must not be negative")
    return value


def _safe_float(value: object, name: str) -> float:
    """Convert *value* to float, raising ValueError on OverflowError."""
    try:
        return float(value)  # type: ignore[arg-type]
    except OverflowError as exc:
        raise ValueError(f"{name} value too large: {value!r}") from exc


def _validate_float_non_neg(value: object, name: str) -> float:
    """Validate that *value* is a float (not bool), non-negative, finite."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number, not bool")
    if not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number")
    fval = _safe_float(value, name)
    _validate_non_negative(fval, name)
    return fval


def _validate_dict_int_keys(obj: dict[str, Any], name: str) -> dict[int, float]:
    """Validate and convert a dict with string int keys to int keys."""
    if not isinstance(obj, dict):
        raise ValueError(f"{name} must be a dict")
    result: dict[int, float] = {}
    for k, v in obj.items():
        if not isinstance(k, str):
            raise ValueError(f"{name} keys must be strings")
        if not str(int(k)) == k:
            raise ValueError(f"{name} key not canonical: {k!r}")
        try:
            int_k = int(k)
        except (ValueError, TypeError) as exc:
            raise ValueError(f"{name} has non-integer key: {k!r}") from exc
        if isinstance(v, bool):
            raise ValueError(f"{name} values must be numbers, got bool")
        if not isinstance(v, (int, float)):
            raise ValueError(f"{name} must have numeric values")
        if int_k <= 0:
            raise ValueError(f"{name} key must be positive: {int_k}")
        _validate_non_negative(v, f"{name}[{int_k}]")
        result[int_k] = _safe_float(v, f"{name}[{int_k}]")
    return result


def _validate_dict_str_keys(obj: dict[str, Any], name: str) -> dict[str, float]:
    """Validate a dict with string keys and float values."""
    if not isinstance(obj, dict):
        raise ValueError(f"{name} must be a dict")
    result: dict[str, float] = {}
    for k, v in obj.items():
        if not isinstance(k, str):
            raise ValueError(f"{name} keys must be strings")
        if isinstance(v, bool):
            raise ValueError(f"{name} values must be numbers, got bool")
        if not isinstance(v, (int, float)):
            raise ValueError(f"{name} must have numeric values")
        _validate_non_negative(v, f"{name}[{k}]")
        result[k] = _safe_float(v, f"{name}[{k}]")
    return result


def _card_to_dict(card: Card) -> dict[str, Any]:
    """Convert a Card to a JSON-serialisable dict."""
    return {
        "candidate": card.candidate,
        "family": card.family.value,
        "score": card.score,
        "decode_tps": card.decode_tps,
        "prefill_tps": card.prefill_tps,
        "errors": card.errors,
        "engine": card.engine,
        "effective_context": card.effective_context,
        "aggregate_tps": {str(k): v for k, v in card.aggregate_tps.items()},
        "speculative_tps": dict(card.speculative_tps),
        "speculative_score": dict(card.speculative_score),
        "reasoning_score": dict(card.reasoning_score),
        "pass_at": {str(k): v for k, v in card.pass_at.items()},
        "gpu_seconds_per_item": card.gpu_seconds_per_item,
    }


def _validate_card_fields(d: dict[str, Any]) -> dict[str, object]:
    """Validate common Card fields and return extracted values."""
    required_fields = {
        "candidate",
        "family",
        "score",
        "decode_tps",
        "prefill_tps",
        "errors",
        "engine",
        "effective_context",
        "aggregate_tps",
        "speculative_tps",
        "speculative_score",
        "reasoning_score",
        "pass_at",
        "gpu_seconds_per_item",
    }
    if not isinstance(d, dict):
        raise ValueError("Card must be a JSON object")
    d_keys = set(d.keys())
    missing = required_fields - d_keys
    if missing:
        raise ValueError(f"Missing card fields: {sorted(missing)}")
    extra = d_keys - required_fields
    if extra:
        raise ValueError(f"Unknown card fields: {sorted(extra)}")

    if not isinstance(d["candidate"], str):
        raise ValueError("candidate must be a string")

    if not isinstance(d["family"], str):
        raise ValueError("family must be a string")
    try:
        family = Family(d["family"])
    except ValueError as exc:
        raise ValueError(f"Unknown family: {d['family']!r}") from exc

    errors = _validate_int(d["errors"], "errors")

    if not isinstance(d["engine"], str):
        raise ValueError("engine must be a string")

    effective_context = _validate_int(d["effective_context"], "effective_context")

    return {
        "candidate": d["candidate"],
        "family": family,
        "errors": errors,
        "engine": d["engine"],
        "effective_context": effective_context,
    }


def _validate_numeric_fields(d: dict[str, Any]) -> dict[str, float]:
    """Validate numeric Card fields."""
    score = _validate_float_non_neg(d["score"], "score")
    _validate_rate(score, "score")

    decode_tps = _validate_float_non_neg(d["decode_tps"], "decode_tps")

    prefill_tps = _validate_float_non_neg(d["prefill_tps"], "prefill_tps")

    gpu_seconds = _validate_float_non_neg(d["gpu_seconds_per_item"], "gpu_seconds_per_item")

    return {
        "score": score,
        "decode_tps": decode_tps,
        "prefill_tps": prefill_tps,
        "gpu_seconds_per_item": gpu_seconds,
    }


def _validate_pass_at(d: dict[str, Any]) -> dict[int, float]:
    """Validate pass_at field."""
    result = _validate_dict_int_keys(d["pass_at"], "pass_at")
    for k, v in result.items():
        _validate_rate(v, f"pass_at[{k}]")
    return result


def _dict_to_card(d: dict[str, Any]) -> Card:
    """Convert a JSON dict back to a Card, with full validation."""
    common = _validate_card_fields(d)
    numerics = _validate_numeric_fields(d)
    aggregate_tps = _validate_dict_int_keys(d["aggregate_tps"], "aggregate_tps")
    speculative_tps = _validate_dict_str_keys(d["speculative_tps"], "speculative_tps")
    speculative_score = _validate_dict_str_keys(d["speculative_score"], "speculative_score")
    reasoning_score = _validate_dict_str_keys(d["reasoning_score"], "reasoning_score")
    pass_at = _validate_pass_at(d)

    return Card(
        candidate=common["candidate"],  # type: ignore[arg-type]
        family=common["family"],  # type: ignore[arg-type]
        score=numerics["score"],
        decode_tps=numerics["decode_tps"],
        prefill_tps=numerics["prefill_tps"],
        errors=common["errors"],  # type: ignore[arg-type]
        engine=common["engine"],  # type: ignore[arg-type]
        effective_context=common["effective_context"],  # type: ignore[arg-type]
        aggregate_tps=aggregate_tps,
        speculative_tps=speculative_tps,
        speculative_score=speculative_score,
        reasoning_score=reasoning_score,
        pass_at=pass_at,
        gpu_seconds_per_item=numerics["gpu_seconds_per_item"],
    )


def cards_to_json(cards: Sequence[Card], measured: str) -> str:
    """Serialise *cards* and *measured* to a JSON string.

    Returns a JSON object with keys ``version``, ``measured``, and ``cards``,
    sorted keys, and a single trailing newline.
    """
    data: dict[str, Any] = {
        "version": VERSION,
        "measured": measured,
        "cards": [_card_to_dict(c) for c in cards],
    }
    return json.dumps(data, sort_keys=True) + "\n"


def _validate_top_level(data: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
    """Validate the top-level JSON structure."""
    if "version" not in data:
        raise ValueError("Missing 'version' field")
    ver = data["version"]
    if isinstance(ver, bool) or not isinstance(ver, int) or ver != VERSION:
        raise ValueError(f"Unsupported version: {ver}")

    if "measured" not in data:
        raise ValueError("Missing 'measured' field")
    measured = data["measured"]
    if not isinstance(measured, str):
        raise ValueError("measured must be a string")
    _validate_iso_time(measured)

    if "cards" not in data:
        raise ValueError("Missing 'cards' field")
    cards_data = data["cards"]
    if not isinstance(cards_data, list):
        raise ValueError("cards must be a list")

    return measured, cards_data


def cards_from_json(text: str) -> tuple[list[Card], str]:
    """Deserialise a JSON string back to cards and measured.

    Raises ``ValueError`` on any validation failure.
    """
    if len(text.encode("utf-8")) > MAX_BYTES:
        raise ValueError(f"Input exceeds MAX_BYTES ({MAX_BYTES})")

    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON: {exc}") from exc
    except RecursionError as exc:
        raise ValueError("JSON too deeply nested") from exc

    if not isinstance(data, dict):
        raise ValueError("Top-level must be a JSON object")

    measured, cards_data = _validate_top_level(data)

    cards: list[Card] = []
    seen: set[tuple[str, str]] = set()
    for card_dict in cards_data:
        card = _dict_to_card(card_dict)
        key = (card.candidate, card.family.value)
        if key in seen:
            raise ValueError(f"Duplicate card for {key}")
        seen.add(key)
        cards.append(card)

    return cards, measured


def save_cards(path: Path, cards: Sequence[Card], measured: str) -> None:
    """Atomically write *cards* to *path*.

    Uses a temporary file in the same directory and ``os.replace``.
    No temporary file is left on failure.
    """
    parent = path.parent
    parent.mkdir(parents=True, exist_ok=True)

    content = cards_to_json(cards, measured)

    fd, tmp_path = tempfile.mkstemp(dir=str(parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
        os.replace(tmp_path, str(path))
    except Exception:
        # Clean up temp file on failure
        with contextlib.suppress(OSError):
            os.unlink(tmp_path)
        raise
