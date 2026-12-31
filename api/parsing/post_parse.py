"""Post-parse pipeline — shared transforms after any front-end parser."""

from __future__ import annotations

from typing import TYPE_CHECKING

from api.parsing.query_budget import check_query_byte_length
from api.parsing.regex_budget import validate_regex_patterns
from api.parsing.rewrite import flatten_and_deduplicate_compounds, rewrite_query

if TYPE_CHECKING:
    from collections.abc import Callable

    from api.parsing.nodes import Query


def finalize_query(query: Query) -> Query:
    """Apply semantic rewrites, regex static limits, then flatten+dedupe normalization."""
    query = rewrite_query(query)
    validate_regex_patterns(query)
    return flatten_and_deduplicate_compounds(query)


def _quote_trailing_or(query: str) -> str:
    """Keep an unfinished name like 'exotic or' searchable while typing (#1094)."""
    if query.rstrip()[-2:].lower() != "or":
        return query

    # Only bare name words qualify. A dangling operator in a structured query
    # such as 'power>1 or' is still an error.
    *words, last = query.split()
    if not words or last.lower() != "or":
        return query
    if any(not word.isalpha() or word.lower() in {"and", "or"} for word in words):
        return query
    return f'{" ".join(words)} "{last}"'


def parse_query(query: str | None, parser_fn: Callable[[str | None], Query]) -> Query:
    """Run *parser_fn* on *query*, then ``finalize_query``.

    Front-end parsers (``hand_parser.parse_str_to_query``, ``pyparsing_based.parse_str_to_query``)
    each turn a string into a raw AST; this is the single entry for the full public pipeline.
    """
    if query is not None:
        check_query_byte_length(query)
        query = _quote_trailing_or(query)
    return finalize_query(parser_fn(query))
