"""A small CBOR decoder (RFC 8949): just enough for WebAuthn attestation objects and COSE keys.

It reads unsigned and negative integers, byte and text strings, arrays, maps, and the simple
values false, true and null, all with definite lengths. Anything else (tags, floats,
indefinite lengths) is refused, since WebAuthn does not use it where the gate reads.
"""

from typing import Any

MAX_DEPTH = 8


class CborError(ValueError):
    """The bytes are not CBOR this decoder accepts."""


def decode(data: bytes) -> Any:
    """Decode one CBOR item that fills `data` exactly.

    Args:
        data: The encoded item.

    Returns:
        The decoded value.

    Raises:
        CborError: The item is malformed or bytes are left over.
    """
    value, end = decode_prefix(data, 0)
    if end != len(data):
        raise CborError("trailing bytes")
    return value


def decode_prefix(data: bytes, offset: int, depth: int = 0) -> tuple[Any, int]:
    """Decode one item starting at `offset`; return it and the offset just past it.

    Args:
        data: The encoded bytes.
        offset: Where the item starts.
        depth: How deeply nested it is.

    Returns:
        The item and the offset just past it.

    Raises:
        CborError: The item is malformed, unsupported or nested too deeply.
    """
    if depth > MAX_DEPTH:
        raise CborError("nested too deeply")
    major, argument, offset = _head(data, offset)
    if major == 0:
        return argument, offset
    if major == 1:
        return -1 - argument, offset
    if major in (2, 3):
        end = offset + argument
        if end > len(data):
            raise CborError("string runs past the end")
        raw = data[offset:end]
        return (raw if major == 2 else _text(raw)), end
    if major == 4:
        return _array(data, offset, argument, depth)
    if major == 5:
        return _map(data, offset, argument, depth)
    if major == 7 and argument in (20, 21, 22):
        return {20: False, 21: True, 22: None}[argument], offset
    raise CborError(f"unsupported major type {major}")


def _text(raw: bytes) -> str:
    try:
        return raw.decode()
    except UnicodeDecodeError:
        raise CborError("text is not UTF-8") from None


def _array(data: bytes, offset: int, count: int, depth: int) -> tuple[list[Any], int]:
    items = []
    for _ in range(count):
        item, offset = decode_prefix(data, offset, depth + 1)
        items.append(item)
    return items, offset


def _map(data: bytes, offset: int, count: int, depth: int) -> tuple[dict[Any, Any], int]:
    result: dict[Any, Any] = {}
    for _ in range(count):
        key, offset = decode_prefix(data, offset, depth + 1)
        if isinstance(key, (list, dict)):
            raise CborError("map key is not a scalar")
        result[key], offset = decode_prefix(data, offset, depth + 1)
    return result, offset


def _head(data: bytes, offset: int) -> tuple[int, int, int]:
    if offset >= len(data):
        raise CborError("unexpected end")
    initial = data[offset]
    major, info = initial >> 5, initial & 0x1F
    offset += 1
    if info < 24:
        return major, info, offset
    if info > 27:
        raise CborError("indefinite or reserved length")
    size = 1 << (info - 24)
    if offset + size > len(data):
        raise CborError("unexpected end")
    return major, int.from_bytes(data[offset : offset + size], "big"), offset + size
