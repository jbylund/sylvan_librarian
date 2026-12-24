"""The one place the application touches a JSON codec.

Every module that serializes or parses JSON imports from here instead of from a codec package, so
swapping the backend (or pinning around a vulnerability in it) is an edit to this file alone.

The backend is `msgspec`. Its encoder writes `uuid.UUID`, `datetime.date`/`datetime` and tuples
natively, as the previous backend (orjson) did.

Contract, deliberately the same as orjson's so callers did not change shape:

- `dumps` returns `bytes`; `dumps_str` returns `str`.
- NaN and infinities are written as `null`, not the invalid-JSON literals `NaN`/`Infinity`.
- `loads` rejects the `NaN`/`Infinity` literals and numbers that overflow a float (`1e400`), and
  accepts `bytes`, `bytearray`, `memoryview` and `str`.
- Failures raise `JSONEncodeError` / `JSONDecodeError`, both `ValueError` subclasses, whatever the
  backend raised underneath. That includes input nested deeper than the parser can handle.

Known differences from orjson that callers may rely on in the permissive direction only: the
backend also serializes `bytes` (as base64), `set` and `Decimal` (as a string), stringifies
non-string dict keys, and keeps integers wider than 64 bits as integers instead of raising. Two
distinct keys that stringify alike (`1` and `"1"`) are both written, so the output has a duplicate key.
"""

from __future__ import annotations

from typing import Any

import msgspec

__all__ = ["JSONDecodeError", "JSONEncodeError", "dumps", "dumps_indented_str", "dumps_sorted_str", "dumps_str", "loads"]


class JSONEncodeError(ValueError):
    """The value can't be written as JSON (unsupported type, circular reference, ...)."""


class JSONDecodeError(ValueError):
    """The input is not valid JSON."""


def _encode(obj: object, **kwargs: Any) -> bytes:  # noqa: ANN401
    try:
        return msgspec.json.encode(obj, **kwargs)
    except (ValueError, TypeError, RecursionError) as exc:  # msgspec.EncodeError is not a ValueError
        raise JSONEncodeError(str(exc)) from exc


def dumps(obj: object) -> bytes:
    """Serialize `obj` to compact UTF-8 JSON bytes.

    Raises:
        JSONEncodeError: if `obj` contains something that has no JSON form.
    """
    return _encode(obj)


def dumps_str(obj: object) -> str:
    """Serialize `obj` to a JSON `str`, for consumers that want text (psycopg, inline HTML)."""
    return dumps(obj).decode("utf-8")


def dumps_sorted_str(obj: object) -> str:
    """Serialize `obj` to a JSON `str` with dict keys sorted at every depth, so equal values give equal text.

    Raises:
        JSONEncodeError: if `obj` has no JSON form, or a dict has non-`str` keys (the backend only sorts those).
    """
    return _encode(obj, order="sorted").decode("utf-8")


def dumps_indented_str(obj: object) -> str:
    """Serialize `obj` to a two-space-indented JSON `str`, for responses a person reads (`pretty=true`).

    Raises:
        JSONEncodeError: if `obj` contains something that has no JSON form.
    """
    return msgspec.json.format(dumps_str(obj), indent=2)


def loads(data: bytes | bytearray | memoryview | str) -> Any:  # noqa: ANN401
    """Parse JSON text or UTF-8 bytes.

    Raises:
        JSONDecodeError: if `data` is not valid JSON (including `NaN` / `Infinity` literals, an
            overflowing number, or nesting deeper than the parser can handle) or is not bytes-like or `str`.
    """
    try:
        return msgspec.json.decode(data)
    except (ValueError, TypeError, RecursionError) as exc:  # a too-deep document is a RecursionError, not a ValueError
        raise JSONDecodeError(str(exc)) from exc
