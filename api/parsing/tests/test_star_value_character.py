"""`*` is an ordinary character in a word or value, not a parse error.

Measured on api.scryfall.com 2026-12-16 (`/cards/search`, `total_cards`): in a bare name or artist
value the `*` collates away -- `ft*`, `*ft*` and `name:ft*` answer `ft`'s 1,663, `godzilla*` answers
`godzilla`'s 8, `power*sink` is Power Sink, `a:gu*ay` answers `a:guay`'s 201, and `*` alone is every
card. Quoted, or in any other column, it is a literal that matches nothing: `name:"ft*"`, `o:ft*`,
`t:crea*ture` and `ft:cro*ft` are all 404. Neither engine path collates, so the parser drops the `*`
from a bare name or artist value and both paths see the same filter as the query without it.
"""

from functools import partial

import pytest

from api.parsing import generate_sql_query, parse_query, parse_scryfall_query
from api.parsing.nodes import StringValueNode
from api.parsing.pyparsing_based import parse_str_to_query as pyparsing_parse_str_to_query

PARSERS = [
    pytest.param(parse_scryfall_query, id="hand"),
    pytest.param(partial(parse_query, parser_fn=pyparsing_parse_str_to_query), id="pyparsing"),
]


@pytest.mark.parametrize("parse", PARSERS)
@pytest.mark.parametrize(
    argnames=("starred", "plain"),
    argvalues=[
        ("ft*", "ft"),
        ("*ft*", "ft"),
        ("*ft", "ft"),
        ("f*t", "ft"),
        ("ft**", "ft"),
        ("name:ft*", "name:ft"),
        ("name:*ft*", "name:ft"),
        ("name:f*t", "name:ft"),
        ("godzilla*", "godzilla"),
        ("power*sink", "powersink"),
        ("pow*er", "power"),
        ("power*", "power"),
        ("a:gu*ay", "a:guay"),
        ("artist:gu*ay", "artist:guay"),
        ("-ft*", "-ft"),
        ("ft* t:creature", "ft t:creature"),
        ("t:creature *ft", "t:creature ft"),
        ("*", 'name:""'),
        ("name:*", 'name:""'),
        ("ft *", 'ft name:""'),
    ],
)
def test_star_collates_out_of_a_bare_name_or_artist_value(parse, starred: str, plain: str) -> None:
    """A bare name or artist value is the same filter with its `*` as without, on both engine paths."""
    starred_query, plain_query = parse(starred), parse(plain)
    assert generate_sql_query(starred_query) == generate_sql_query(plain_query)
    # The Rust engine reads the filter as `to_json()` (card_engine query()).
    assert starred_query.to_json() == plain_query.to_json()


@pytest.mark.parametrize("parse", PARSERS)
@pytest.mark.parametrize(
    argnames=("query", "value"),
    argvalues=[
        ("o:ft*", "ft*"),
        ("o:*ft", "*ft"),
        ("t:crea*ture", "crea*ture"),
        ("ft:cro*ft", "cro*ft"),
        ('name:"ft*"', "ft*"),
        ('"ft*"', "ft*"),
        ('a:"gu*ay"', "gu*ay"),
    ],
)
def test_star_is_a_literal_where_nothing_collates(parse, query: str, value: str) -> None:
    """A quoted value, or a value in any other column, keeps its `*` and searches for it."""
    rhs = parse(query).root.rhs
    assert isinstance(rhs, StringValueNode)
    assert rhs.value == value


@pytest.mark.parametrize("parse", PARSERS)
@pytest.mark.parametrize(
    argnames=("query", "sql_fragment"),
    argvalues=[
        ("cmc*2>4", "(card.cmc * "),
        ("power*2>4", "(card.creature_power * "),
        ("power * 2 > 4", "(card.creature_power * "),
        ("power *2>4", "(card.creature_power * "),
        ("power* 2>4", "(card.creature_power * "),
        ("power*cmc>4", "(card.creature_power * card.cmc)"),
        ("cmc>2 *2", " * "),
    ],
)
def test_star_between_numeric_terms_is_still_multiplication(parse, query: str, sql_fragment: str) -> None:
    """Arithmetic is unchanged: `*` is multiplication wherever a numeric term stands on both sides."""
    sql, _context = generate_sql_query(parse(query))
    assert sql_fragment in sql


@pytest.mark.parametrize("parse", PARSERS)
@pytest.mark.parametrize("query", ["!ft*", "cn:12*", "cmc>*2", "f:modern*", "(ft)*ft", '"ft"*'])
def test_star_outside_a_word_is_still_an_error(parse, query: str) -> None:
    """A `*` glued to something that is not a word, or after an exact name, is still rejected."""
    with pytest.raises(ValueError, match=r"(?i)parse"):
        parse(query)
