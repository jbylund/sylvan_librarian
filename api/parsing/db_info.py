"""Database field information and mappings for Scryfall queries."""

from __future__ import annotations

from enum import StrEnum


class FieldType(StrEnum):
    """Enumeration of supported database field types."""

    JSONB_ARRAY = "jsonb_array"
    JSONB_OBJECT = "jsonb_object"
    NUMERIC = "numeric"
    TEXT = "text"
    DATE = "date"


class ParserClass(StrEnum):
    """Enumeration of parser classes for different field types."""

    NUMERIC = "numeric"  # Supports arithmetic operations (cmc, power, etc.)
    MANA = "mana"  # Mana cost fields with special mana value parsing
    RARITY = "rarity"  # Rarity fields with string-to-numeric conversion
    LEGALITY = "legality"  # Format/legal fields with JSON handling
    COLOR = "color"  # Color fields (card colors and color identity)
    TEXT = "text"  # Simple text fields (name, artist, oracle text)
    DATE = "date"  # Date fields with full date values
    YEAR = "year"  # Year fields with 4-digit year values
    CURRENCY = "currency"  # `cheapest:` -- the value is one of a closed set of currency words
    NEW = "new"  # `new:` -- the value is one of a closed set of words; only `rarity` is answered


class FieldInfo:
    """Information about a database field and its search aliases."""

    def __init__(self, *, db_column_name: str, field_type: FieldType, search_aliases: list[str], parser_class: ParserClass) -> None:
        """Initialize field information.

        Args:
            db_column_name: The actual database column name.
            field_type: The type of the field.
            search_aliases: List of search aliases for this field.
            parser_class: The parser class to use for this field. If None, defaults based on field_type.
        """
        self.db_column_name = db_column_name
        self.field_type = field_type
        self.search_aliases = search_aliases
        # Default parser class based on field type if not specified
        if parser_class is None:
            parser_class = ParserClass.NUMERIC if field_type == FieldType.NUMERIC else ParserClass.TEXT
        self.parser_class = parser_class

    def __repr__(self: FieldInfo) -> str:
        """Return a string representation of the field info."""
        return (
            "FieldInfo("
            f"db_column_name={self.db_column_name}, "
            f"field_type={self.field_type}, "
            f"search_aliases={self.search_aliases}, "
            f"parser_class={self.parser_class}"
            ")"
        )


DB_COLUMNS = [
    FieldInfo(
        db_column_name="card_artist",
        field_type=FieldType.TEXT,
        search_aliases=["artist", "a"],
        parser_class=ParserClass.TEXT,
    ),
    FieldInfo(
        db_column_name="card_colors",
        field_type=FieldType.JSONB_OBJECT,
        search_aliases=["color", "colors", "colour", "colours", "c"],
        parser_class=ParserClass.COLOR,
    ),
    FieldInfo(
        db_column_name="card_color_identity",
        field_type=FieldType.JSONB_OBJECT,
        # `commander:` is how players search a commander's colour identity -- a deck built
        # around it must stay within it, so a commander query is a color-identity query.
        search_aliases=["color_identity", "coloridentity", "id", "identity", "ci", "commander"],
        parser_class=ParserClass.COLOR,
    ),
    FieldInfo(
        db_column_name="card_frame_data",
        field_type=FieldType.JSONB_OBJECT,
        search_aliases=["frame"],
        parser_class=ParserClass.TEXT,
    ),
    FieldInfo(
        db_column_name="card_keywords",
        field_type=FieldType.JSONB_OBJECT,
        search_aliases=["keyword", "kw"],
        parser_class=ParserClass.TEXT,
    ),
    FieldInfo(
        db_column_name="card_name",
        field_type=FieldType.TEXT,
        search_aliases=["name"],
        parser_class=ParserClass.TEXT,
    ),
    FieldInfo(
        db_column_name="card_subtypes",
        field_type=FieldType.JSONB_ARRAY,
        search_aliases=["subtype", "subtypes"],
        parser_class=ParserClass.TEXT,
    ),
    FieldInfo(
        db_column_name="card_types",
        field_type=FieldType.JSONB_ARRAY,
        search_aliases=["type", "types", "t"],
        parser_class=ParserClass.TEXT,
    ),
    FieldInfo(
        db_column_name="cmc",
        field_type=FieldType.NUMERIC,
        search_aliases=["cmc", "mv", "manavalue"],
        parser_class=ParserClass.NUMERIC,
    ),
    FieldInfo(
        db_column_name="creature_power",
        field_type=FieldType.NUMERIC,
        search_aliases=["power", "pow"],
        parser_class=ParserClass.NUMERIC,
    ),
    FieldInfo(
        db_column_name="creature_toughness",
        field_type=FieldType.NUMERIC,
        search_aliases=["toughness", "tou"],
        parser_class=ParserClass.NUMERIC,
    ),
    FieldInfo(
        db_column_name="planeswalker_loyalty",
        field_type=FieldType.NUMERIC,
        search_aliases=["loyalty", "loy"],
        parser_class=ParserClass.NUMERIC,
    ),
    # Scryfall's three spellings of the EDHREC-rank keyword (measured on api.scryfall.com
    # 2026-10-03: `edhrec:1`, `edhrecrank:1` and `edhrec_rank:1` are each Sol Ring). The column was
    # sorted on and had no alias, so it could not be searched.
    FieldInfo(
        db_column_name="edhrec_rank",
        field_type=FieldType.NUMERIC,
        search_aliases=["edhrec", "edhrecrank", "edhrec_rank"],
        parser_class=ParserClass.NUMERIC,
    ),
    # Scryfall's six COUNT keywords (measured on api.scryfall.com 2026-10-03: Lightning Bolt is
    # `prints=77`, `sets=46`, `paperprints=68`, `papersets=41`, `illustrations=33`). Five are
    # counts over all of the card's printings and `artists` is the printing's own; none can be
    # computed from one row at query time, so each is a column _sync_print_counts
    # (api/admin_resource.py) writes at import. Ordinary numeric columns from here on.
    FieldInfo(
        db_column_name="card_print_count",
        field_type=FieldType.NUMERIC,
        search_aliases=["prints"],
        parser_class=ParserClass.NUMERIC,
    ),
    FieldInfo(
        db_column_name="card_set_count",
        field_type=FieldType.NUMERIC,
        search_aliases=["sets"],
        parser_class=ParserClass.NUMERIC,
    ),
    FieldInfo(
        db_column_name="card_paper_print_count",
        field_type=FieldType.NUMERIC,
        search_aliases=["paperprints"],
        parser_class=ParserClass.NUMERIC,
    ),
    FieldInfo(
        db_column_name="card_paper_set_count",
        field_type=FieldType.NUMERIC,
        search_aliases=["papersets"],
        parser_class=ParserClass.NUMERIC,
    ),
    FieldInfo(
        db_column_name="card_illustration_count",
        field_type=FieldType.NUMERIC,
        search_aliases=["illustrations"],
        parser_class=ParserClass.NUMERIC,
    ),
    FieldInfo(
        db_column_name="artist_count",
        field_type=FieldType.NUMERIC,
        search_aliases=["artists"],
        parser_class=ParserClass.NUMERIC,
    ),
    FieldInfo(
        db_column_name="mana_cost_jsonb",
        field_type=FieldType.JSONB_OBJECT,
        search_aliases=["mana", "m"],
        parser_class=ParserClass.MANA,
    ),
    FieldInfo(
        db_column_name="devotion",
        field_type=FieldType.JSONB_OBJECT,
        search_aliases=["devotion"],
        parser_class=ParserClass.MANA,
    ),
    FieldInfo(
        db_column_name="price_usd",
        field_type=FieldType.NUMERIC,
        search_aliases=["usd"],
        parser_class=ParserClass.NUMERIC,
    ),
    FieldInfo(
        db_column_name="price_eur",
        field_type=FieldType.NUMERIC,
        search_aliases=["eur"],
        parser_class=ParserClass.NUMERIC,
    ),
    FieldInfo(
        db_column_name="price_tix",
        field_type=FieldType.NUMERIC,
        search_aliases=["tix"],
        parser_class=ParserClass.NUMERIC,
    ),
    # Scryfall's `cheapest:usd` / `cheapest:eur` / `cheapest:tix`: the printings carrying their
    # card's lowest price in that currency. The lowest price is over the card's OTHER printings,
    # which no row sees at query time, so the answers are decided at import and packed into one
    # smallint -- see CHEAPEST_TERM below and _build_cheapest_codes_sql in api/admin_resource.py.
    # A parser class of its own because the value is a closed vocabulary (CHEAPEST_CURRENCY_WORDS)
    # and because `-cheapest:usd` is NOT the complement of `cheapest:usd`; both parsers build a
    # CheapestNode for it rather than a generic comparison.
    FieldInfo(
        db_column_name="cheapest_codes",
        field_type=FieldType.NUMERIC,
        search_aliases=["cheapest"],
        parser_class=ParserClass.CURRENCY,
    ),
    # Scryfall's `new:rarity`: the printing is the first of its card at its rarity. "First" is over
    # the card's other printings, which no row sees at query time, so the answer is decided at import
    # and stored as one boolean -- see NEW_KEYWORD_COLUMNS below and _build_new_rarity_sql in
    # api/admin_resource.py. A parser class of its own because the value is a closed vocabulary and
    # because only one of Scryfall's sixteen `new:` values is answered here.
    FieldInfo(
        db_column_name="new_rarity",
        field_type=FieldType.NUMERIC,
        search_aliases=["new"],
        parser_class=ParserClass.NEW,
    ),
    FieldInfo(
        db_column_name="produced_mana",
        field_type=FieldType.JSONB_OBJECT,
        search_aliases=["produces"],
        parser_class=ParserClass.COLOR,
    ),
    FieldInfo(
        db_column_name="raw_card_blob",
        field_type=FieldType.JSONB_OBJECT,
        search_aliases=[],
        parser_class=ParserClass.TEXT,
    ),
    FieldInfo(
        db_column_name="oracle_text",
        field_type=FieldType.TEXT,
        search_aliases=["oracle", "o"],
        parser_class=ParserClass.TEXT,
    ),
    FieldInfo(
        db_column_name="flavor_text",
        field_type=FieldType.TEXT,
        search_aliases=["flavor", "ft"],
        parser_class=ParserClass.TEXT,
    ),
    FieldInfo(
        db_column_name="card_oracle_tags",
        field_type=FieldType.JSONB_OBJECT,
        search_aliases=["oracle_tags", "otag", "oracletag", "function"],
        parser_class=ParserClass.TEXT,
    ),
    FieldInfo(
        db_column_name="card_art_tags",
        field_type=FieldType.JSONB_OBJECT,
        search_aliases=["art_tags", "art", "atag", "arttag"],
        parser_class=ParserClass.TEXT,
    ),
    FieldInfo(
        db_column_name="card_is_tags",
        field_type=FieldType.JSONB_OBJECT,
        search_aliases=["is", "has"],
        parser_class=ParserClass.TEXT,
    ),
    # A distinct FieldInfo from "is" above, sharing its db_column_name, so a `not:` leaf
    # generates the identical SQL/explanation as `is:` on its own -- rewrite.py's
    # negate_not_prefix distinguishes the two via original_attribute and supplies the
    # negation Scryfall's docs describe ("not: is the same as -is:").
    FieldInfo(
        db_column_name="card_is_tags",
        field_type=FieldType.JSONB_OBJECT,
        search_aliases=["not"],
        parser_class=ParserClass.TEXT,
    ),
    FieldInfo(
        db_column_name="card_rarity_int",
        field_type=FieldType.NUMERIC,
        search_aliases=["rarity", "r"],
        parser_class=ParserClass.RARITY,
    ),
    FieldInfo(
        db_column_name="card_set_code",
        field_type=FieldType.TEXT,
        # `edition` is Scryfall's fourth spelling of `set` (`edition:khm t:god` = `e:khm t:god`).
        search_aliases=["set", "s", "e", "edition"],
        parser_class=ParserClass.TEXT,
    ),
    FieldInfo(
        db_column_name="collector_number",
        field_type=FieldType.TEXT,
        search_aliases=["number", "cn"],
        parser_class=ParserClass.TEXT,
    ),
    # `collector` / `collectornumber` are Scryfall's spellings of the NUMERIC collector number only.
    # They are deliberately absent from the TEXT row above: on api.scryfall.com (2026-10-03)
    # `collector>=390` = `cn>=390`, but `collector:abc` is an unknown keyword where `cn:abc` is a
    # string comparison that matches nothing.
    FieldInfo(
        db_column_name="collector_number_int",
        field_type=FieldType.NUMERIC,
        search_aliases=["number", "cn", "collector", "collectornumber"],
        parser_class=ParserClass.NUMERIC,
    ),  # No direct aliases - will be routed
    FieldInfo(
        db_column_name="card_legalities",
        field_type=FieldType.JSONB_OBJECT,
        search_aliases=["format", "f", "legal", "banned", "restricted"],
        parser_class=ParserClass.LEGALITY,
    ),
    FieldInfo(
        db_column_name="card_layout",
        field_type=FieldType.TEXT,
        search_aliases=["layout"],
        parser_class=ParserClass.TEXT,
    ),
    FieldInfo(
        db_column_name="card_border",
        field_type=FieldType.TEXT,
        search_aliases=["border"],
        parser_class=ParserClass.TEXT,
    ),
    FieldInfo(
        db_column_name="card_watermark",
        field_type=FieldType.TEXT,
        search_aliases=["watermark", "wm"],
        parser_class=ParserClass.TEXT,
    ),
    FieldInfo(
        db_column_name="released_at",
        field_type=FieldType.DATE,
        search_aliases=["date"],
        parser_class=ParserClass.DATE,
    ),
    FieldInfo(
        db_column_name="released_at",
        field_type=FieldType.DATE,
        search_aliases=["year"],
        parser_class=ParserClass.YEAR,
    ),
]

KNOWN_CARD_ATTRIBUTES = set()
NUMERIC_CARD_ATTRIBUTES: set[str] = set()
SEARCH_NAME_TO_DB_NAME = {}

ALIAS_TO_FIELD_INFOS: dict[str, list[FieldInfo]] = {}
COLNAME_TO_FIELD_INFOS: dict[str, list[FieldInfo]] = {}
PARSER_CLASS_TO_FIELD_INFOS: dict[ParserClass, list[FieldInfo]] = {}

for col in DB_COLUMNS:
    for ialias in col.search_aliases:
        ALIAS_TO_FIELD_INFOS.setdefault(ialias.lower(), []).append(col)

    COLNAME_TO_FIELD_INFOS.setdefault(col.db_column_name, []).append(col)
    PARSER_CLASS_TO_FIELD_INFOS.setdefault(col.parser_class, []).append(col)

    KNOWN_CARD_ATTRIBUTES.add(col.db_column_name.lower())
    KNOWN_CARD_ATTRIBUTES.update(alias.lower() for alias in col.search_aliases)
    if col.parser_class == ParserClass.NUMERIC:
        NUMERIC_CARD_ATTRIBUTES.add(col.db_column_name.lower())
        NUMERIC_CARD_ATTRIBUTES.update(alias.lower() for alias in col.search_aliases)
    SEARCH_NAME_TO_DB_NAME[col.db_column_name.lower()] = col.db_column_name

    for ialias in col.search_aliases:
        SEARCH_NAME_TO_DB_NAME[ialias.lower()] = col.db_column_name


# The words Scryfall reads as a currency in `cheapest:<word>`, in any case (api.scryfall.com,
# 2026-10-04): `usd`, `$` and `dollar` are one currency, `eur`, `euro` and `€` another, `tix` and
# `mtgo` the third. `dollars`, `euros`, `ticket`, `tickets`, `usdfoil`, `eurfoil`, `tcgplayer`
# and `cardmarket` are each "Unknown currency" there.
CHEAPEST_CURRENCY_WORDS: dict[str, str] = {
    "usd": "usd",
    "$": "usd",
    "dollar": "usd",
    "eur": "eur",
    "euro": "eur",
    "€": "eur",
    "tix": "tix",
    "mtgo": "tix",
}

# The two of them that are not words: a bare `$` or `€` is a value only directly after `cheapest`
# and its operator. Both parsers read this, so neither accepts the symbol anywhere else.
CHEAPEST_CURRENCY_SYMBOLS: frozenset[str] = frozenset(word for word in CHEAPEST_CURRENCY_WORDS if not word.isalnum())

# `magic.cards.cheapest_codes` packs three bits per currency, at CHEAPEST_SHIFTS[currency]:
#
#   CHEAPEST_TERM          `cheapest:<currency>` is true of this printing
#   CHEAPEST_NEGATED_TERM  `-cheapest:<currency>` is true of it -- its own expression on Scryfall,
#                          not the complement, so it cannot be derived from the bit above
#   CHEAPEST_UNKNOWN       both are SQL NULL: the printing is priced and its card has no lowest
#                          price to compare with. Never set together with either bit above.
#
# The whole column is NULL until the sync has run over the card. card_engine/src/lib.rs carries
# the same three constants and shifts; test_engine_unit.py pins the two copies against each other.
CHEAPEST_TERM = 1
CHEAPEST_NEGATED_TERM = 2
CHEAPEST_UNKNOWN = 4
CHEAPEST_SHIFTS: dict[str, int] = {"usd": 0, "eur": 3, "tix": 6}


# The `new:` values this parser answers, and the column each one reads. Scryfall honours sixteen
# (`new:rarity`, `new:language`, `new:art`, `new:flavor`, ...); `new:rarity` is the one measured to
# be exactly a list of printings on api.scryfall.com (2026-10-04, 38,943 of 38,943). The others are
# refused here -- `new:language` was measured too and is NOT exact, the rest were not measured --
# so no `new:` term returns cards that are not Scryfall's.
NEW_KEYWORD_COLUMNS: dict[str, str] = {"rarity": "new_rarity"}


CARD_SUPERTYPES = {
    "Basic",
    "Legendary",
    "Snow",
    "World",
}

CARD_TYPES = {
    "Artifact",
    "Conspiracy",
    "Creature",
    "Enchantment",
    "Instant",
    "Kindred",  # new name for tribal
    "Land",
    "Planeswalker",
    "Sorcery",
    "Tribal",
}

# The legality aliases share one column but do not ask the same question of it: the alias picks the
# status the value is checked against. Everything that reads an alias's meaning goes through this
# table, so "same field" and "same predicate" cannot drift apart (CardAttributeNode equality, and the
# SQL / engine rhs builders in card_query_nodes).
LEGALITY_ALIAS_TO_STATUS = {
    "format": "legal",
    "f": "legal",
    "legal": "legal",
    "banned": "banned",
    "restricted": "restricted",
}

FORMAT_CODE_TO_NAME = {
    "m": "modern",
    "s": "standard",
    "l": "legacy",
    "p": "pauper",
    "c": "commander",
    "v": "vintage",
    "h": "historic",
}
