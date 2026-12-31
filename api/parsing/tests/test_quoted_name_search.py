"""Tests for standalone quoted string as implicit name search."""

import pytest

from api.parsing.card_query_nodes import CardAttributeNode, ExactNameNode
from api.parsing.db_info import ParserClass
from api.parsing.nodes import AndNode, BinaryOperatorNode, NotNode, OrNode, StringValueNode


@pytest.mark.parametrize(
    argnames=("query", "expected_value"),
    argvalues=[
        ('"lightning bolt"', "lightning bolt"),
        ("'lightning bolt'", "lightning bolt"),
        ('"stormchaser\'s talent"', "stormchaser's talent"),
        ('"dragon\'s breath"', "dragon's breath"),
        ('"Black Lotus"', "Black Lotus"),
        ('"Serra Angel"', "Serra Angel"),
    ],
)
def test_standalone_quoted_string_parses_to_name_search(parse_query, query: str, expected_value: str) -> None:
    """Test that a standalone quoted string is treated as an implicit name search."""
    result = parse_query(query)
    node = result.root
    assert isinstance(node, BinaryOperatorNode), f"Expected BinaryOperatorNode, got {type(node)}"
    assert isinstance(node.lhs, CardAttributeNode)
    assert node.lhs.attribute_name == "card_name"
    assert node.lhs.matched_parser_class == ParserClass.TEXT
    assert node.operator == ":"
    assert isinstance(node.rhs, StringValueNode)
    assert node.rhs.value == expected_value


@pytest.mark.parametrize(
    argnames=("query", "expected_value"),
    argvalues=[
        ('-"lightning bolt"', "lightning bolt"),
        ("-'lightning bolt'", "lightning bolt"),
        ('-"stormchaser\'s talent"', "stormchaser's talent"),
    ],
)
def test_negated_quoted_name_search(parse_query, query: str, expected_value: str) -> None:
    """Test that a negated standalone quoted string parses to NotNode wrapping a name search."""
    result = parse_query(query)
    node = result.root
    assert isinstance(node, NotNode), f"Expected NotNode, got {type(node)}"
    inner = node.operand
    assert isinstance(inner, BinaryOperatorNode)
    assert inner.rhs.value == expected_value


@pytest.mark.parametrize(
    argnames="query",
    argvalues=[
        '"lightning bolt" cmc=1',
        'cmc=1 "lightning bolt"',
        '"Black Lotus" color:b',
    ],
)
def test_quoted_name_combined_with_other_conditions(parse_query, query: str) -> None:
    """Test that standalone quoted string searches combine correctly with other conditions via AND."""
    result = parse_query(query)
    assert isinstance(result.root, AndNode), f"Expected AndNode, got {type(result.root)}"
    assert len(result.root.operands) == 2


def test_quoted_name_does_not_interfere_with_exact_name(parse_query) -> None:
    """Test that exact name search (!) still produces ExactNameNode, not BinaryOperatorNode."""
    result = parse_query('!"stormchaser\'s talent"')
    assert isinstance(result.root, ExactNameNode), f"Expected ExactNameNode, got {type(result.root)}"
    assert result.root.value == "stormchaser's talent"


@pytest.mark.parametrize(
    argnames=("query", "quoted"),
    argvalues=[
        ("exotic or", 'exotic "or"'),
        ("  exotic   OR  ", 'exotic "OR"'),
        ("fire ice or", 'fire ice "or"'),
    ],
)
def test_trailing_or_is_a_name_word(parse_query, query: str, quoted: str) -> None:
    """An unfinished name search for Exotic Orchard includes both typed words (#1094)."""
    assert parse_query(query).root == parse_query(quoted).root


@pytest.mark.parametrize("query", ["power>1 or", "exotic or bird or", "exotic and or"])
def test_trailing_or_in_structured_query_still_fails(parse_query, query: str) -> None:
    """An incomplete boolean expression still needs its right operand."""
    with pytest.raises(ValueError, match=r"parse|parsing"):
        parse_query(query)


def test_or_between_name_words_is_still_an_operator(parse_query) -> None:
    """A complete disjunction of bare names keeps its boolean meaning."""
    assert isinstance(parse_query("exotic or bird").root, OrNode)
