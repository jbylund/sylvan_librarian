"""An apostrophe inside a bare word is part of the word: `urza's bauble` finds Urza's Bauble."""

from functools import partial

import pytest

from api.parsing import balance_partial_query, parse_query, parse_scryfall_query
from api.parsing.nodes import Query
from api.parsing.pyparsing_based import parse_str_to_query as pyparsing_parse_str_to_query
from api.parsing.tests.test_parser_parity import assert_parsers_agree

PARSERS = [
    pytest.param(parse_scryfall_query, id="hand"),
    pytest.param(partial(parse_query, parser_fn=pyparsing_parse_str_to_query), id="pyparsing"),
]


@pytest.mark.parametrize(argnames="parse", argvalues=PARSERS)
@pytest.mark.parametrize(
    argnames=["bare", "quoted"],
    argvalues=[
        ("urza's", '"urza\'s"'),
        ("urza's bauble", '"urza\'s" bauble'),
        ("(urza's bauble)", '("urza\'s" bauble)'),
        ("-urza's", '-"urza\'s"'),
        ("urza's, bauble", '"urza\'s," bauble'),
        ("name:urza's", 'name:"urza\'s"'),
        ("name:urza's-bauble", 'name:"urza\'s-bauble"'),
        ("o:urza's t:land", 'o:"urza\'s" t:land'),
        ("éowyn's", '"éowyn\'s"'),
        ("urza'", '"urza\'"'),
        ("o:urza'", 'o:"urza\'"'),
    ],
)
def test_a_word_apostrophe_is_the_same_search_as_its_quoted_spelling(parse, bare: str, quoted: str) -> None:
    """Bare and quoted mean the same thing, as they do for `~` and `,`."""
    assert parse(bare).root == parse(quoted).root


@pytest.mark.parametrize(
    argnames="query",
    argvalues=[
        "name:'power'",
        "'hello'",
        "'a' 'b'",
        "'a','b'",
        "jace,'re'",
        "o:'draw a' t:elf",
        "urza''",
        "urza' bauble",
        "urza',",
        "urza'.x",
    ],
)
def test_parsers_agree_on_which_apostrophes_open_a_string(query: str) -> None:
    """Whatever an apostrophe means at each boundary, both parsers read it the same way."""
    assert_parsers_agree(query)


@pytest.mark.parametrize(argnames="parse", argvalues=PARSERS)
def test_a_leading_apostrophe_still_opens_a_string(parse) -> None:
    """`name:'power'` is a single-quoted value."""
    assert parse("name:'power'").root == parse('name:"power"').root


@pytest.mark.parametrize(argnames="parse", argvalues=PARSERS)
def test_an_apostrophe_before_a_space_is_still_an_unclosed_string(parse) -> None:
    """Only the end of the input makes a trailing apostrophe a half-typed word."""
    with pytest.raises(ValueError, match=r"Failed to lex|Unmatched quote"):
        parse("urza' bauble")


@pytest.mark.parametrize(argnames="stop", argvalues=range(1, len("40's urza's bauble") + 1))
def test_every_keystroke_toward_an_apostrophe_name_parses(stop: int) -> None:
    """The balancer and the lexer agree on every prefix, so typing the name never errors."""
    assert isinstance(parse_scryfall_query(balance_partial_query("40's urza's bauble"[:stop])), Query)
