"""The one place the application touches a JSON codec.

Every module that serializes or parses JSON imports from here instead of from a codec package, so
swapping the backend (or pinning around a vulnerability in it) is an edit to this file alone.

The backend is `pydantic_core` (`to_json` / `from_json`, the latter is jiter). Its encoder writes
`uuid.UUID`, `datetime.date`/`datetime` and tuples natively, as the previous backend (orjson) did.

Contract, deliberately the same as orjson's so callers did not change shape:

- `dumps` returns `bytes`; `dumps_str` returns `str`.
- NaN and infinities are written as `null`, not the invalid-JSON literals `NaN`/`Infinity`.
- `loads` rejects the `NaN`/`Infinity` literals (an overflowing number like `1e400` still parses, to `inf`)
  and accepts `bytes`, `bytearray`, `memoryview` and `str`.
- Failures raise `JSONEncodeError` / `JSONDecodeError`, both `ValueError` subclasses, whatever the
  backend raised underneath.

Known differences from orjson that callers may rely on in the permissive direction only: the
backend also serializes `bytes`, `set` and `Decimal`, stringifies non-string dict keys, and keeps
integers wider than 64 bits as integers instead of raising / rounding to float.
"""

from __future__ import annotations

from typing import Any

import pydantic_core

__all__ = ["JSONDecodeError", "JSONEncodeError", "dumps", "dumps_sorted_str", "dumps_str", "loads"]


class JSONEncodeError(ValueError):
    """The value can't be written as JSON (unsupported type, circular reference, ...)."""


class JSONDecodeError(ValueError):
    """The input is not valid JSON."""


def dumps(obj: object) -> bytes:
    """Serialize `obj` to compact UTF-8 JSON bytes.

    Raises:
        JSONEncodeError: if `obj` contains something that has no JSON form.
    """
    try:
        return pydantic_core.to_json(obj, inf_nan_mode="null")
    except (ValueError, TypeError) as exc:
        raise JSONEncodeError(str(exc)) from exc


def dumps_str(obj: object) -> str:
    """Serialize `obj` to a JSON `str`, for consumers that want text (psycopg, inline HTML)."""
    return dumps(obj).decode("utf-8")


def _sort_keys(obj: Any) -> Any:  # noqa: ANN401
    """Return `obj` with every dict's keys in sorted order, recursively; other values pass through."""
    if isinstance(obj, dict):
        return {k: _sort_keys(obj[k]) for k in sorted(obj)}
    if isinstance(obj, list | tuple):
        return [_sort_keys(v) for v in obj]
    return obj


def dumps_sorted_str(obj: object) -> str:
    """Serialize `obj` to a JSON `str` with dict keys sorted, so equal values give equal text.

    The backend has no sort option of its own, so the keys are ordered before serialization. Keys of
    one dict must be mutually comparable (all `str`, for the JSON this application builds).
    """
    return dumps_str(_sort_keys(obj))


def loads(data: bytes | bytearray | memoryview | str) -> Any:  # noqa: ANN401
    """Parse JSON text or UTF-8 bytes.

    Raises:
        JSONDecodeError: if `data` is not valid JSON (including `NaN` / `Infinity` literals).
    """
    if isinstance(data, memoryview):
        data = bytes(data)  # the backend takes bytes/bytearray/str; psycopg hands over memoryviews
    try:
        return pydantic_core.from_json(data, allow_inf_nan=False)
    except ValueError as exc:
        raise JSONDecodeError(str(exc)) from exc
