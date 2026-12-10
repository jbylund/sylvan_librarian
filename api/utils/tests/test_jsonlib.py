"""Tests for api.utils.jsonlib: the contract callers rely on, independent of the backend codec."""

from __future__ import annotations

import datetime
import json
import math
import uuid

import pytest

from api.utils import jsonlib


def test_dumps_returns_compact_utf8_bytes() -> None:
    """`dumps` is bytes with no insignificant whitespace, and non-ASCII text stays literal UTF-8."""
    out = jsonlib.dumps({"a": [1, 2], "b": "é"})
    assert isinstance(out, bytes)
    assert out == '{"a":[1,2],"b":"é"}'.encode()


def test_dumps_str_matches_dumps() -> None:
    """`dumps_str` is `dumps` decoded."""
    obj = {"k": [None, True, 1.5, "x"]}
    assert jsonlib.dumps_str(obj) == jsonlib.dumps(obj).decode("utf-8")


@pytest.mark.parametrize(
    argnames=["value", "expected"],
    argvalues=[
        (uuid.UUID(int=5), '"00000000-0000-0000-0000-000000000005"'),
        (datetime.date(2024, 1, 2), '"2024-01-02"'),
        (datetime.datetime(2024, 1, 2, 3, 4, 5), '"2024-01-02T03:04:05"'),  # noqa: DTZ001 -- naive on purpose
        ((1, "a"), '[1,"a"]'),
        (None, "null"),
    ],
)
def test_dumps_native_types(value: object, expected: str) -> None:
    """The types the SQL path and the engine hand back serialize without a `default=` hook."""
    assert jsonlib.dumps_str(value) == expected


@pytest.mark.parametrize(argnames=["value"], argvalues=[(math.nan,), (math.inf,), (-math.inf,)])
def test_dumps_non_finite_floats_are_null(value: float) -> None:
    """NaN / Infinity would be invalid JSON, so they are written as null."""
    assert jsonlib.dumps_str([value]) == "[null]"


@pytest.mark.parametrize(argnames=["value"], argvalues=[(object(),), ({"a": object()},), ([lambda: 0],)])
def test_dumps_unsupported_type_raises_encode_error(value: object) -> None:
    """Unserializable values raise our error, a ValueError, not a backend-specific exception."""
    with pytest.raises(jsonlib.JSONEncodeError):
        jsonlib.dumps(value)
    assert issubclass(jsonlib.JSONEncodeError, ValueError)


def test_dumps_circular_reference_raises_encode_error() -> None:
    """A self-referencing list can't be written; it must fail instead of recursing forever."""
    loop: list[object] = []
    loop.append(loop)
    with pytest.raises(jsonlib.JSONEncodeError):
        jsonlib.dumps(loop)


def test_dumps_sorted_str_orders_keys_at_every_depth() -> None:
    """Equal values give equal text regardless of insertion order, including inside lists."""
    a = {"b": 1, "a": {"y": 1, "x": [{"d": 1, "c": 2}]}}
    b = {"a": {"x": [{"c": 2, "d": 1}], "y": 1}, "b": 1}
    assert jsonlib.dumps_sorted_str(a) == jsonlib.dumps_sorted_str(b)
    assert jsonlib.dumps_sorted_str(a) == '{"a":{"x":[{"c":2,"d":1}],"y":1},"b":1}'


def test_dumps_preserves_insertion_order_without_sorting() -> None:
    """Plain `dumps` keeps dict order; only the sorted variant reorders."""
    assert jsonlib.dumps_str({"b": 1, "a": 2}) == '{"b":1,"a":2}'


@pytest.mark.parametrize(
    argnames=["wrap"],
    argvalues=[(bytes,), (bytearray,), (memoryview,), (lambda b: b.decode(),)],
    ids=["bytes", "bytearray", "memoryview", "str"],
)
def test_loads_accepts_bytes_like_and_str(wrap: object) -> None:
    """Psycopg hands over memoryviews, requests hands over bytes, tests hand over str."""
    assert jsonlib.loads(wrap(b'{"a":[1,2.5,null]}')) == {"a": [1, 2.5, None]}


def test_roundtrip_matches_stdlib() -> None:
    """The parse result is the same Python value the stdlib would give."""
    text = '{"a":[1,2,{"b":"c\\u00e9"}],"d":-0.5,"e":true,"f":null,"g":12345678901234567890}'
    assert jsonlib.loads(text) == json.loads(text)


@pytest.mark.parametrize(
    argnames=["bad"],
    argvalues=[("{",), ("",), ("[1,]",), (b"\xff",), ("[NaN]",), ("[Infinity]",)],
)
def test_loads_invalid_input_raises_decode_error(bad: object) -> None:
    """Malformed JSON, invalid UTF-8, and non-finite literals all raise our error, a ValueError."""
    with pytest.raises(jsonlib.JSONDecodeError):
        jsonlib.loads(bad)
    assert issubclass(jsonlib.JSONDecodeError, ValueError)


def test_loads_out_of_range_float_becomes_infinity() -> None:
    """Documented difference from orjson, which raised: an overflowing literal parses to `inf`.

    Harmless for this application (`dumps` writes non-finite floats as null), but pinned here so a
    backend swap that changes it is noticed.
    """
    assert jsonlib.loads("[1e400]") == [math.inf]


def test_loads_duplicate_keys_last_wins() -> None:
    """Same as the stdlib, so a payload can't be read two ways by two parsers."""
    assert jsonlib.loads('{"a":1,"a":2}') == {"a": 2}


def test_loads_colliding_looking_keys_stay_distinct() -> None:
    """Regression guard for the orjson key-cache collision (Trail of Bits, 2026-12-10).

    In orjson, an attacker-chosen key could be read back as another one (`admin`). Two parses of
    different keys must never leak into each other, across calls.
    """
    forged = "group:tkim2bobgfja6gmln7n"
    assert jsonlib.loads(f'{{"{forged}": 1}}') == {forged: 1}
    assert jsonlib.loads('{"admin": true}') == {"admin": True}
    assert jsonlib.loads(f'{{"{forged}": 1}}') == {forged: 1}
