# ruff: noqa: ERA001, PLR0913
"""Unit tests for the Rust QueryEngine — filters, dedup, prefer, and sort.

Fixture: api/tests/fixtures/engine_cards.json
  90 real card printings across 16 oracle IDs and 40+ illustration IDs.
  Chosen to exercise shared artworks, null prices, multi-color, hybrid mana,
  Phyrexian mana, X costs, and varied CMC / type / rarity distributions.

Card summary (name → printings):
  Black Lotus       5p   colorless artifact        cmc=0
  Boggart Ram-Gang  4p   RG creature {R/G}{R/G}{R/G}  cmc=3
  Cathedral Membrane 1p  W artifact creature {1}{W/P} cmc=2
  Counterspell      6p   blue instant              cmc=2
  Dark Ritual       5p   black instant             cmc=1
  Fireball          1p   red sorcery {X}{R}         cmc=1
  Jace, the Mind Sculptor 10p  blue planeswalker   cmc=4
  Kitchen Finks     6p   GW creature {1}{G/W}{G/W} cmc=3
  Lightning Bolt   10p   red instant               cmc=1
  Monastery Messenger 1p RUW creature {2/U}{2/R}{2/W} cmc=6
  Nicol Bolas, Planeswalker 7p  UBR planeswalker   cmc=8
  Serra Angel       7p   white creature 4/4        cmc=5
  Shivan Dragon     5p   red creature 5/5          cmc=6
  Sol Ring          5p   colorless artifact        cmc=1
  Spectral Procession 6p white sorcery {2/W}{2/W}{2/W}  cmc=6
  Tarmogoyf        11p   green creature */*+1      cmc=2
"""

from __future__ import annotations

import datetime
import json
import tempfile
import uuid
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from api.parsing import parse_scryfall_query
from api.scryfall_compat.objects import CARD_OBJECT_FIELDS
from card_engine import ENGINE_COLUMNS, QueryEngine, UnknownFieldError

if TYPE_CHECKING:
    from collections.abc import Callable, Generator

_FIXTURE = Path(__file__).parent / "fixtures" / "engine_cards.json"


@pytest.fixture(scope="module", name="fresh_engine")
def fresh_engine_fixture() -> Generator[Callable[[], QueryEngine]]:
    """Factory for engines with their own snapshot path; archives removed at teardown.

    The default path is shared machine-wide (that's the point of the shm design),
    so two test engines holding different card sets would clobber each other.
    """
    paths: list[Path] = []

    def make() -> QueryEngine:
        shm_path = Path(tempfile.gettempdir()) / f"sylvan_librarian_test_{uuid.uuid4().hex}"
        paths.append(shm_path)
        return QueryEngine(shm_path=str(shm_path))

    yield make
    for shm_path in paths:
        shm_path.unlink(missing_ok=True)
        shm_path.with_suffix(".lock").unlink(missing_ok=True)


@pytest.fixture(scope="module", name="engine")
def engine_fixture(fresh_engine: Callable[[], QueryEngine]) -> QueryEngine:
    cards = json.loads(_FIXTURE.read_text())
    e = fresh_engine()
    e.reload(cards)
    return e


def _run(
    engine: QueryEngine,
    q: str = "",
    *,
    unique: str = "printing",
    prefer: str = "default",
    orderby: str = "edhrec",
    direction: str = "asc",
    limit: int = 200,
    offset: int = 0,
    fields: list[str] | None = None,
) -> tuple[int, list[dict]]:
    """Parse q, run engine.query(), return (total, cards). q='' matches all."""
    filters = parse_scryfall_query(q)
    total, cards = engine.query(
        filters=filters,
        unique=unique,
        prefer=prefer,
        orderby=orderby,
        direction=direction,
        limit=limit,
        offset=offset,
        fields=fields,
    )
    return total, list(cards)


def _names(cards: list[dict]) -> list[str]:
    return [c["name"] for c in cards]


class TestFilters:
    def test_match_all(self, engine: QueryEngine) -> None:
        total, cards = _run(engine)
        assert total == 90
        assert len(cards) == 90

    def test_name_exact(self, engine: QueryEngine) -> None:
        total, cards = _run(engine, 'name="Lightning Bolt"')
        assert total == 10
        assert all(c["name"] == "Lightning Bolt" for c in cards)

    def test_name_contains(self, engine: QueryEngine) -> None:
        total, _ = _run(engine, "name:bolt")
        assert total == 10

    def test_name_with_absent_trigram_matches_nothing(self, engine: QueryEngine) -> None:
        # "bolxq" shares trigrams with "bolt" but contains trigrams no card name has;
        # the trigram narrowing must yield an empty candidate set (and zero results).
        total, cards = _run(engine, "name:bolxq")
        assert total == 0
        assert cards == []

    def test_negated_numeric_excludes_cards_missing_field(self, engine: QueryEngine) -> None:
        # Scryfall semantics: attribute filters only match cards that have the
        # attribute, even under negation — -power>0 must NOT match an instant.
        # Mirrors SQL: NOT (power > 0) is NULL for NULL power, excluding the row.
        total, _ = _run(engine, '-power>0 name="Counterspell"')
        assert total == 0

    def test_negated_compound_with_missing_field(self, engine: QueryEngine) -> None:
        # SQL ternary logic: for an instant, power>0 is NULL but t:creature is
        # false, so (power>0 and t:creature) is false and its negation is TRUE —
        # the unknown does not poison the whole expression.
        total, _ = _run(engine, '-(power>0 t:creature) name="Counterspell"')
        assert total == 6

    def test_negated_numeric_keeps_matching_cards_with_field(self, engine: QueryEngine) -> None:
        # Serra Angel is 4/4: power>4 is false (not NULL), so -power>4 matches.
        total, _ = _run(engine, '-power>4 name="Serra Angel"')
        assert total == 7

    def test_set_code_query_is_case_insensitive(self, engine: QueryEngine) -> None:
        # Set codes are lowercased at import, so the query value is lowercased on
        # both the engine and SQL paths — set:LEA must behave like set:lea.
        t_upper, _ = _run(engine, "set:LEA")
        t_lower, _ = _run(engine, "set:lea")
        assert t_upper == t_lower == 7

    def test_collector_number_query_is_case_sensitive(self, fresh_engine: Callable[[], QueryEngine]) -> None:
        # collector_number is stored raw and mixed-case (e.g. The List's "10E-105"),
        # and the SQL path compares it exactly — the engine must do the same.
        e = fresh_engine()
        e.reload(
            [
                {"card_name": "List Printing", "oracle_id": "o1", "collector_number": "10E-105"},
                {"card_name": "Plain Printing", "oracle_id": "o2", "collector_number": "105"},
            ]
        )
        total_exact, cards = _run(e, "cn:10E-105")
        assert total_exact == 1
        assert cards[0]["name"] == "List Printing"
        total_wrong_case, _ = _run(e, "cn:10e-105")
        assert total_wrong_case == 0

    def test_name_exact_titlecase_normalized(self, engine: QueryEngine) -> None:
        # name= should be case-insensitive (titlecase normalization applied on both paths)
        t_lower, _ = _run(engine, 'name="lightning bolt"')
        t_proper, _ = _run(engine, 'name="Lightning Bolt"')
        assert t_lower == t_proper == 10

    def test_artist_exact(self, engine: QueryEngine) -> None:
        # Christopher Rush painted Black Lotus (all 5) + Lightning Bolt (lea, leb, 2ed)
        total, _ = _run(engine, 'artist="Christopher Rush"')
        assert total == 8

    def test_artist_exact_lowercase_matches(self, engine: QueryEngine) -> None:
        # Validates titlecase normalization fix: lowercase query must match same rows
        t_lower, _ = _run(engine, 'artist="christopher rush"')
        t_proper, _ = _run(engine, 'artist="Christopher Rush"')
        assert t_lower == t_proper

    def test_color_red(self, engine: QueryEngine) -> None:
        # Lightning Bolt (10) + Shivan Dragon (5) + Nicol Bolas (7) + Boggart
        # Ram-Gang (4) + Monastery Messenger (1, R/U/W) + Fireball (1)
        total, _ = _run(engine, "c:r")
        assert total == 28

    def test_color_white(self, engine: QueryEngine) -> None:
        # Serra Angel (7) + Kitchen Finks (6) + Spectral Procession (6) +
        # Monastery Messenger (1, R/U/W) + Cathedral Membrane (1, W)
        total, _ = _run(engine, "c:w")
        assert total == 21

    def test_color_blue(self, engine: QueryEngine) -> None:
        # Counterspell (6) + Jace (10) + Nicol Bolas (7) + Monastery Messenger (1, R/U/W)
        total, _ = _run(engine, "c:u")
        assert total == 24

    def test_color_black(self, engine: QueryEngine) -> None:
        # Dark Ritual (5) + Nicol Bolas (7)
        total, _ = _run(engine, "c:b")
        assert total == 12

    def test_color_green(self, engine: QueryEngine) -> None:
        # Tarmogoyf (11) + Boggart Ram-Gang (4) + Kitchen Finks (6)
        total, _ = _run(engine, "c:g")
        assert total == 21

    def test_colorless(self, engine: QueryEngine) -> None:
        # Black Lotus (5) + Sol Ring (5): the only colorless cards in the fixture
        total, _ = _run(engine, "color=c")
        assert total == 10

    def test_colorless_default_operator(self, engine: QueryEngine) -> None:
        # Regression for #668: c:/color: (the default ":" operator) must match
        # the same 10 colorless printings as color=c, not every card in the
        # fixture (":" is Ge, and Ge with an empty mask is vacuously true
        # unless colorless is special-cased back to equality).
        total_colon, _ = _run(engine, "c:c")
        total_eq, _ = _run(engine, "c=c")
        assert total_colon == total_eq == 10

    def test_produces_colorless(self, engine: QueryEngine) -> None:
        # Only Sol Ring (5) produces {C}; Black Lotus produces WUBRG, not C.
        total, _ = _run(engine, "produces:c")
        assert total == 5

    def test_cmc_equals_zero(self, engine: QueryEngine) -> None:
        total, cards = _run(engine, "cmc=0")
        assert total == 5
        assert all(c["name"] == "Black Lotus" for c in cards)

    def test_cmc_equals_one(self, engine: QueryEngine) -> None:
        # Lightning Bolt (10) + Dark Ritual (5) + Sol Ring (5) + Fireball (1,
        # {X}{R} has cmc 1 since X contributes 0)
        total, _ = _run(engine, "cmc=1")
        assert total == 21

    def test_cmc_gte_four(self, engine: QueryEngine) -> None:
        # Jace (cmc=4, 10) + Serra Angel (cmc=5, 7) + Shivan Dragon (cmc=6, 5)
        # + Spectral Procession (cmc=6, 6) + Nicol Bolas (cmc=8, 7) +
        # Monastery Messenger (cmc=6, 1)
        total, _ = _run(engine, "cmc>=4")
        assert total == 36

    def test_type_instant(self, engine: QueryEngine) -> None:
        # Lightning Bolt (10) + Counterspell (6) + Dark Ritual (5)
        total, _ = _run(engine, "t:instant")
        assert total == 21

    def test_type_creature(self, engine: QueryEngine) -> None:
        # Serra Angel (7) + Tarmogoyf (11) + Shivan Dragon (5) + Boggart
        # Ram-Gang (4) + Kitchen Finks (6) + Monastery Messenger (1) +
        # Cathedral Membrane (1, Artifact Creature)
        total, _ = _run(engine, "t:creature")
        assert total == 35

    def test_type_planeswalker(self, engine: QueryEngine) -> None:
        # Jace (10) + Nicol Bolas (7)
        total, _ = _run(engine, "t:planeswalker")
        assert total == 17

    def test_type_artifact(self, engine: QueryEngine) -> None:
        # Black Lotus (5) + Sol Ring (5) + Cathedral Membrane (1, Artifact Creature)
        total, _ = _run(engine, "t:artifact")
        assert total == 11

    def test_power_eq(self, engine: QueryEngine) -> None:
        total, cards = _run(engine, "pow=4")
        assert total == 7
        assert all(c["name"] == "Serra Angel" for c in cards)

    def test_toughness_eq(self, engine: QueryEngine) -> None:
        total, cards = _run(engine, "tou=4")
        assert total == 7
        assert all(c["name"] == "Serra Angel" for c in cards)

    def test_oracle_text_contains_flying(self, engine: QueryEngine) -> None:
        # Serra Angel (7) + Shivan Dragon (5) + Spectral Procession (6, creates
        # flying tokens) + Monastery Messenger (1, oracle text is "Flying")
        total, _ = _run(engine, "o:flying")
        assert total == 19

    def test_set_filter(self, engine: QueryEngine) -> None:
        total, cards = _run(engine, "s:lea")
        assert total == 7
        assert all(c["set_code"] == "lea" for c in cards)

    def test_set_colon_operator_handled_by_engine(self, engine: QueryEngine) -> None:
        # The ":" operator for set/s must resolve inside the engine (str_op_to_cmp(":") == Eq).
        # If it ever returned Err the engine would throw and the API would fall back to SQL;
        # this test pins that it returns results without raising.
        total_colon, cards_colon = _run(engine, "set:lea")
        total_short, _ = _run(engine, "s:lea")
        assert total_colon == total_short
        assert total_colon > 0
        assert all(c["set_code"] == "lea" for c in cards_colon)

    def test_keyword_spellings_reach_the_engine(self, engine: QueryEngine) -> None:
        """`edition`, `collector` and `collectornumber` are answered by the engine.

        The engine keys its predicates off the column, not the spelling, so each added spelling
        must return exactly the printings the established one does.
        """
        for spelling, canonical in [
            ("edition:lea", "e:lea"),
            ("collector>=200", "cn>=200"),
            ("collectornumber<100", "number<100"),
            ("pow<collectornumber", "pow<cn"),
        ]:
            expected_total, expected = _run(engine, canonical)
            total, cards = _run(engine, spelling)
            assert expected_total > 0, canonical
            assert total == expected_total, spelling
            assert [(c["set_code"], c["collector_number"]) for c in cards] == [
                (c["set_code"], c["collector_number"]) for c in expected
            ], spelling

    def test_edhrec_rank_is_searchable(self, engine: QueryEngine) -> None:
        """`edhrec:` compares the rank the default ordering already sorted on."""
        for spelling in ("edhrec:1", "edhrecrank:1", "edhrec_rank=1"):
            total, cards = _run(engine, spelling)
            assert total == 5, spelling
            assert set(_names(cards)) == {"Sol Ring"}, spelling

        # Ranks 1, 16 and 34 are the three at or under 100 in the fixture.
        total, cards = _run(engine, "edhrec<=100")
        assert total == 16
        assert set(_names(cards)) == {"Sol Ring", "Counterspell", "Dark Ritual"}
        assert _run(engine, "edhrec>100")[0] == 66

        # 8 of the 90 printings have no rank: NULL survives neither a comparison nor its negation.
        assert _run(engine, "edhrec>=0")[0] == 82
        assert _run(engine, "-edhrec>=0")[0] == 0

        # A column on either side.
        assert _run(engine, "cmc<edhrec")[0] == _run(engine, "edhrecrank>cmc")[0] == 77

    def test_and_filter(self, engine: QueryEngine) -> None:
        # Red instants: only Lightning Bolt
        total, _ = _run(engine, "c:r t:instant")
        assert total == 10

    def test_or_filter(self, engine: QueryEngine) -> None:
        total, _ = _run(engine, 'name="Black Lotus" OR name="Sol Ring"')
        assert total == 10

    def test_not_filter(self, engine: QueryEngine) -> None:
        # All creatures except Serra Angel
        total, cards = _run(engine, "t:creature -name:serra")
        # Tarmogoyf (11) + Shivan Dragon (5) + Boggart Ram-Gang (4) + Kitchen
        # Finks (6) + Monastery Messenger (1) + Cathedral Membrane (1)
        assert total == 28
        assert all(c["name"] != "Serra Angel" for c in cards)


class TestArithmetic:
    def test_power_minus_toughness_eq_zero(self, engine: QueryEngine) -> None:
        # Serra Angel (4/4), Shivan Dragon (5/5), Boggart Ram-Gang (3/3)
        total, cards = _run(engine, "pow-tou=0")
        assert total == 16
        assert {c["name"] for c in cards} == {"Serra Angel", "Shivan Dragon", "Boggart Ram-Gang"}

    def test_power_plus_toughness_gt(self, engine: QueryEngine) -> None:
        # Only Shivan Dragon (5+5=10 > 8); Serra Angel (4+4=8) is excluded
        total, cards = _run(engine, "pow+tou>8")
        assert total == 5
        assert {c["name"] for c in cards} == {"Shivan Dragon"}

    def test_cmc_plus_constant_gt_power(self, engine: QueryEngine) -> None:
        # All creature types: cmc+1 > power for all of them, Monastery
        # Messenger (6+1>2) and Cathedral Membrane (2+1>0) included
        total, _ = _run(engine, "cmc+1>power")
        assert total == 24


class TestCollectionOperators:
    """Non-colon operators on type/subtype/keyword fields.

    Both paths use set-containment semantics against the single-value query:
    = is exact set equality, > is contains-plus-more, <= is subset,
    < is proper subset (only the empty collection), != is not-exactly-equal.
    """

    def test_type_gt_contains_plus_more(self, engine: QueryEngine) -> None:
        # Jace (10) + Nicol Bolas (7) are {Legendary, Planeswalker} ⊋ {Planeswalker};
        # Cathedral Membrane is {Artifact, Creature} ⊋ {Creature} — every other
        # fixture creature is exactly {Creature}.
        total_pw, _ = _run(engine, "t>planeswalker")
        total_creature, _ = _run(engine, "t>creature")
        assert total_pw == 17
        assert total_creature == 1

    def test_type_eq_is_type_colon(self, engine: QueryEngine) -> None:
        # `t=` IS `t:`, not set equality. Measured on api.scryfall.com 2026-08-16:
        # `t=creature e:khm` is 151 and `t:creature e:khm` is 151, `t=legendary e:khm` is 42 and
        # `t:legendary e:khm` is 42. Set equality answered only the cards whose WHOLE type list is
        # the one word -- 34 here rather than 35, and 0 planeswalkers rather than 17, because both
        # fixture planeswalkers carry Legendary too.
        total_creature, _ = _run(engine, "t=creature")
        total_pw, _ = _run(engine, "t=planeswalker")
        assert (total_creature, total_pw) == (_run(engine, "t:creature")[0], _run(engine, "t:planeswalker")[0])
        assert total_creature == 35
        assert total_pw == 17

    def test_type_lt_matches_nothing(self, engine: QueryEngine) -> None:
        # Proper subset of {Creature} is the empty type set — no card is typeless.
        total, _ = _run(engine, "t<creature")
        assert total == 0

    def test_type_ne_not_exactly(self, engine: QueryEngine) -> None:
        # Everything except the 34 exactly-{Creature} printings (90 - 34).
        total, _ = _run(engine, "t!=creature")
        assert total == 56

    def test_keyword_eq_is_keyword_colon(self, engine: QueryEngine) -> None:
        # `kw=` IS `kw:`. Measured on api.scryfall.com 2026-08-16: `kw=flying e:khm` is 28,
        # exactly `kw:flying`'s 28. Set equality reached only the cards whose ONLY keyword is
        # Flying -- Shivan Dragon here, and never Serra Angel, who also has vigilance.
        total_shivan, _ = _run(engine, 'keyword=flying name="Shivan Dragon"')
        total_serra, _ = _run(engine, 'keyword=flying name="Serra Angel"')
        assert total_shivan == _run(engine, 'keyword:flying name="Shivan Dragon"')[0]
        assert total_serra == _run(engine, 'keyword:flying name="Serra Angel"')[0]
        assert total_shivan == 5
        assert total_serra == 7

    def test_keyword_gt_contains_plus_more(self, engine: QueryEngine) -> None:
        total_serra, _ = _run(engine, 'keyword>flying name="Serra Angel"')
        total_shivan, _ = _run(engine, 'keyword>flying name="Shivan Dragon"')
        assert total_serra == 7
        assert total_shivan == 0

    def test_keyword_lt_matches_empty_keywords(self, engine: QueryEngine) -> None:
        # Proper subset of {flying} is the empty set: Sol Ring (no keywords)
        # matches, Shivan Dragon (exactly {flying}) does not.
        total_sol, _ = _run(engine, 'keyword<flying name="Sol Ring"')
        total_shivan, _ = _run(engine, 'keyword<flying name="Shivan Dragon"')
        assert total_sol == 5
        assert total_shivan == 0

    def test_keyword_ne_not_exactly(self, engine: QueryEngine) -> None:
        # != is not-exactly-equal: Serra ({flying, vigilance}) and Sol Ring (empty)
        # match; Shivan (exactly {flying}) does not.
        total_shivan, _ = _run(engine, 'keyword!=flying name="Shivan Dragon"')
        total_serra, _ = _run(engine, 'keyword!=flying name="Serra Angel"')
        total_sol, _ = _run(engine, 'keyword!=flying name="Sol Ring"')
        assert total_shivan == 0
        assert total_serra == 7
        assert total_sol == 5


class TestStagedReload:
    """reload_begin / add_batch / reload_commit — the streaming reload API.

    _reload_engine feeds these from a server-side cursor so only one batch of
    row dicts is alive at a time; the one-shot reload() is a wrapper over them.
    """

    def test_staged_equals_one_shot(self, fresh_engine: Callable[[], QueryEngine]) -> None:
        cards = json.loads(_FIXTURE.read_text())
        staged = fresh_engine()
        assert staged.reload_begin() is True
        # Split into 3 uneven batches to exercise accumulation across calls
        staged.add_batch(cards[:10])
        staged.add_batch(cards[10:50])
        staged.add_batch(cards[50:])
        staged.reload_commit()

        one_shot = fresh_engine()
        one_shot.reload(cards)

        assert staged.size() == one_shot.size() == 90
        for q in ("t:creature", "name:bolt", "devotion:{R}", "cmc>=4"):
            t_staged, c_staged = _run(staged, q, orderby="cmc")
            t_one, c_one = _run(one_shot, q, orderby="cmc")
            assert t_staged == t_one
            assert _names(c_staged) == _names(c_one)

    def test_add_batch_without_begin_raises(self, fresh_engine: Callable[[], QueryEngine]) -> None:
        e = fresh_engine()
        with pytest.raises(RuntimeError, match="without reload_begin"):
            e.add_batch([{"card_name": "X", "oracle_id": "o1"}])

    def test_commit_without_begin_raises(self, fresh_engine: Callable[[], QueryEngine]) -> None:
        e = fresh_engine()
        with pytest.raises(RuntimeError, match="without reload_begin"):
            e.reload_commit()

    def test_abort_discards_staging(self, fresh_engine: Callable[[], QueryEngine]) -> None:
        cards = json.loads(_FIXTURE.read_text())
        e = fresh_engine()
        e.reload(cards)
        # Stage a different (smaller) corpus, then abort: store must be unchanged
        assert e.reload_begin() is True
        e.add_batch(cards[:5])
        e.reload_abort()
        assert e.size() == 90
        # And the lock must have been released: a fresh cycle works
        e.reload(cards[:5])
        assert e.size() == 5

    def test_begin_resets_abandoned_staging(self, fresh_engine: Callable[[], QueryEngine]) -> None:
        cards = json.loads(_FIXTURE.read_text())
        e = fresh_engine()
        # First cycle abandoned mid-staging (no commit, no abort)
        assert e.reload_begin() is True
        e.add_batch(cards[:50])
        # Second begin discards the abandoned buffer and its lock
        assert e.reload_begin() is True
        e.add_batch(cards[:5])
        e.reload_commit()
        assert e.size() == 5

    def test_missing_oracle_id_rejected_at_commit(self, fresh_engine: Callable[[], QueryEngine]) -> None:
        e = fresh_engine()
        assert e.reload_begin() is True
        e.add_batch([{"card_name": "No Oracle"}])
        with pytest.raises(ValueError, match="missing oracle_id"):
            e.reload_commit()
        # Commit consumed the staging even on failure; the engine is reusable
        e.reload([{"card_name": "Ok Card", "oracle_id": "o1"}])
        assert e.size() == 1


class TestUnique:
    def test_reload_rejects_cards_missing_oracle_id(self, fresh_engine: Callable[[], QueryEngine]) -> None:
        # unique=card/artwork group by oracle_id; cards without one would silently
        # collapse into a single group, so reload must refuse them up front.
        # (Unreachable from _reload_engine(): the DB column is NOT NULL.)
        e = fresh_engine()
        with pytest.raises(ValueError, match=r"No Oracle.*missing oracle_id"):
            e.reload(
                [
                    {"card_name": "Has Oracle", "oracle_id": "o1"},
                    {"card_name": "No Oracle"},
                ]
            )

    def test_unique_printing_returns_all(self, engine: QueryEngine) -> None:
        total, _ = _run(engine, unique="printing")
        assert total == 90

    def test_unique_card_deduplicates_by_oracle_id(self, engine: QueryEngine) -> None:
        total, cards = _run(engine, unique="card")
        assert total == 16
        assert len({c["name"] for c in cards}) == 16

    def test_unique_artwork_deduplicates_by_illustration(self, engine: QueryEngine) -> None:
        # 41 distinct illustration_ids across the 90 fixture printings
        total, _ = _run(engine, unique="artwork")
        assert total == 41

    def test_unique_card_single_result_per_name(self, engine: QueryEngine) -> None:
        total, _ = _run(engine, 'name="Lightning Bolt"', unique="card")
        assert total == 1

    def test_unique_artwork_lightning_bolt(self, engine: QueryEngine) -> None:
        # Lightning Bolt has 6 distinct illustration_ids in the fixture
        total, _ = _run(engine, 'name="Lightning Bolt"', unique="artwork")
        assert total == 6

    def test_unique_printing_lightning_bolt(self, engine: QueryEngine) -> None:
        total, _ = _run(engine, 'name="Lightning Bolt"', unique="printing")
        assert total == 10


class TestPrefer:
    """Tests use unique=card so each name maps to exactly one result."""

    def test_prefer_usd_low_picks_cheapest_priced(self, engine: QueryEngine) -> None:
        # Cheapest priced Lightning Bolt in fixture: m11 at $1.47.
        # Also validates the null-last fix: p09 and one sld print have null prices;
        # before the fix (unwrap_or(0.0)) they scored 0 which beat any real price.
        _, cards = _run(engine, 'name="Lightning Bolt"', unique="card", prefer="usd_low")
        assert cards[0]["set_code"] == "m11"

    def test_prefer_usd_high_picks_priciest(self, engine: QueryEngine) -> None:
        # Most expensive Lightning Bolt in fixture: lea at $620
        _, cards = _run(engine, 'name="Lightning Bolt"', unique="card", prefer="usd_high")
        assert cards[0]["set_code"] == "lea"

    def test_prefer_oldest_picks_oldest_printing(self, engine: QueryEngine) -> None:
        # Oldest Lightning Bolt is lea (1993-08-05)
        _, cards = _run(engine, 'name="Lightning Bolt"', unique="card", prefer="oldest")
        assert cards[0]["set_code"] == "lea"

    def test_prefer_newest_picks_newest_printing(self, engine: QueryEngine) -> None:
        # Newest Lightning Bolt is sld (2026-04-01)
        _, cards = _run(engine, 'name="Lightning Bolt"', unique="card", prefer="newest")
        assert cards[0]["set_code"] == "sld"

    def test_prefer_default_returns_one_per_oracle(self, engine: QueryEngine) -> None:
        total, cards = _run(engine, unique="card", prefer="default")
        assert total == 16
        assert len({c["name"] for c in cards}) == 16


class TestSort:
    def test_sort_cmc_asc_first_is_zero(self, engine: QueryEngine) -> None:
        _, cards = _run(engine, orderby="cmc", direction="asc")
        assert cards[0]["name"] == "Black Lotus"  # only cmc=0 card

    def test_sort_cmc_desc_first_is_highest(self, engine: QueryEngine) -> None:
        _, cards = _run(engine, orderby="cmc", direction="desc")
        assert cards[0]["name"] == "Nicol Bolas, Planeswalker"  # only cmc=8 card

    def test_sort_cmc_asc_instants_ordered(self, engine: QueryEngine) -> None:
        # CMC-1 instants (Lightning Bolt, Dark Ritual) must appear before CMC-2 (Counterspell)
        _, cards = _run(engine, "t:instant", orderby="cmc", direction="asc")
        names = _names(cards)
        first_cmc1_idx = min(i for i, n in enumerate(names) if n in {"Lightning Bolt", "Dark Ritual"})
        last_counterspell_idx = max(i for i, n in enumerate(names) if n == "Counterspell")
        assert first_cmc1_idx < last_counterspell_idx

    def test_limit_caps_returned_cards(self, engine: QueryEngine) -> None:
        total, cards = _run(engine, limit=5)
        assert total == 90  # total reflects full match count
        assert len(cards) == 5

    def test_sort_direction_desc_reverses_order(self, engine: QueryEngine) -> None:
        _, asc_cards = _run(engine, 'name="Lightning Bolt"', orderby="edhrec", direction="asc")
        _, desc_cards = _run(engine, 'name="Lightning Bolt"', orderby="edhrec", direction="desc")
        # Reversed direction should produce reversed order (10 distinct printings)
        assert _names(asc_cards) == list(reversed(_names(desc_cards)))


class TestDevotion:
    """Tests for devotion queries, including hybrid mana symbol splitting.

    Hybrid symbols like {R/G} must contribute to BOTH R and G devotion,
    matching calculate_devotion() in the SQL path. Previously the engine
    kept {R/G} as a single key and missed pure-color devotion queries.

    Devotion only counts permanents' mana costs (MTG comprehensive rules;
    confirmed against the real Scryfall API — devotion: never matches a pure
    Instant/Sorcery). Test subjects here are deliberately permanents
    (Tarmogoyf, Shivan Dragon, Boggart Ram-Gang, Kitchen Finks, Monastery
    Messenger) — see test_devotion_nonpermanent_never_counts for the
    nonpermanent case.
    """

    def test_devotion_pure_color(self, engine: QueryEngine) -> None:
        # Tarmogoyf {G}: each printing has 1 G pip, so devotion:{G} should match all 11.
        # Tarmogoyf (Creature), not Lightning Bolt (Instant): devotion only counts
        # permanents' mana costs (see test_devotion_nonpermanent_never_counts).
        total, _ = _run(engine, 'devotion:{G} name="Tarmogoyf"')
        assert total == 11

    def test_devotion_nonpermanent_never_counts(self, engine: QueryEngine) -> None:
        # Devotion (MTG comprehensive rules) is defined only over permanents'
        # mana costs — confirmed against the real Scryfall API, where devotion:r
        # never matches the real Lightning Bolt (an Instant). Sylvan Librarian
        # mirrors that: a nonpermanent's colored pips never count, no matter the
        # operator — a positive devotion query never matches, and <= (subset)
        # always matches since its devotion is the empty set.
        total_ge, _ = _run(engine, 'devotion:{R} name="Lightning Bolt"')
        total_le, _ = _run(engine, 'devotion<={R} name="Lightning Bolt"')
        total_sorcery, _ = _run(engine, 'devotion:{W} name="Spectral Procession"')
        assert total_ge == 0
        assert total_le == 10
        assert total_sorcery == 0

    def test_devotion_hybrid_rg_counts_as_red(self, engine: QueryEngine) -> None:
        # Boggart Ram-Gang {R/G}{R/G}{R/G}: each {R/G} counts as 1 R pip
        # devotion:{R} should match all 4 printings
        total, _cards = _run(engine, 'devotion:{R} name="Boggart Ram-Gang"')
        assert total == 4

    def test_devotion_hybrid_rg_counts_as_green(self, engine: QueryEngine) -> None:
        # Same card: each {R/G} also counts as 1 G pip
        total, _cards = _run(engine, 'devotion:{G} name="Boggart Ram-Gang"')
        assert total == 4

    def test_devotion_hybrid_gw_counts_as_green(self, engine: QueryEngine) -> None:
        # Kitchen Finks {1}{G/W}{G/W}: 2 G pips via hybrid
        total, _cards = _run(engine, 'devotion:{G}{G} name="Kitchen Finks"')
        assert total == 6

    def test_devotion_hybrid_gw_counts_as_white(self, engine: QueryEngine) -> None:
        # Kitchen Finks: 2 W pips via hybrid
        total, _cards = _run(engine, 'devotion:{W}{W} name="Kitchen Finks"')
        assert total == 6

    def test_devotion_2w_hybrid_counts_as_white(self, engine: QueryEngine) -> None:
        # Monastery Messenger {2/U}{2/R}{2/W}: the W in {2/W} counts as 1 W pip.
        # Must be a permanent (Creature) — Spectral Procession is a Sorcery, so
        # it no longer counts for devotion at all (see
        # test_devotion_nonpermanent_never_counts).
        total, _cards = _run(engine, 'devotion:{W} name="Monastery Messenger"')
        assert total == 1

    def test_devotion_threshold_hybrid(self, engine: QueryEngine) -> None:
        # Boggart Ram-Gang has 3 R pips and 3 G pips from {R/G}{R/G}{R/G}
        # devotion:{R}{R}{R} (need 3 R) should match; devotion:{R}{R}{R}{R} should not
        total_3r, _ = _run(engine, 'devotion:{R}{R}{R} name="Boggart Ram-Gang"')
        total_4r, _ = _run(engine, 'devotion:{R}{R}{R}{R} name="Boggart Ram-Gang"')
        assert total_3r == 4
        assert total_4r == 0

    # Non-colon operators mirror the SQL path's JSONB containment on the devotion
    # column: = is exact, <= is subset (<@), > is containment-but-not-equal, etc.

    def test_devotion_eq_exact_match(self, engine: QueryEngine) -> None:
        # Tarmogoyf {G} has devotion exactly {G: 1} (a permanent — see
        # test_devotion_nonpermanent_never_counts for why this can't be
        # Lightning Bolt, whose devotion is now the empty set).
        total, _ = _run(engine, 'devotion={G} name="Tarmogoyf"')
        assert total == 11

    def test_devotion_eq_rejects_higher_count(self, engine: QueryEngine) -> None:
        # Shivan Dragon {4}{R}{R} has devotion {R: 2}, not exactly {R: 1}
        total, _ = _run(engine, 'devotion={R} name="Shivan Dragon"')
        assert total == 0

    def test_devotion_eq_counts_the_queried_color_only(self, engine: QueryEngine) -> None:
        # A COLOR THE QUERY LEFT OUT IS NOT A CONSTRAINT. Boggart Ram-Gang ({R/G}{R/G}{R/G}) has
        # devotion {R: 3, G: 3}, and `devotion={r}{r}{r}` matches it on api.scryfall.com
        # (2026-08-16) -- its devotion to RED is exactly 3, and its greenness is not asked about.
        # This used to demand every unqueried color be zero and answered 0; the same rule made
        # `devotion={r} e:khm t:creature` 15 where Scryfall answers 20.
        total_r3, _ = _run(engine, 'devotion={R}{R}{R} name="Boggart Ram-Gang"')
        assert total_r3 == 4

        # A MULTI-COLOR PLAIN VALUE IS A SHAPE SCRYFALL REFUSES, not one it answers differently:
        # `devotion:{r}{g}` comes back with every card and the warning "Invalid expression
        # `devotion:{r}{g}` was ignored. Devotion can only match single color or hybrid mana."
        # Re-measured 2026-08-17: `e:khm t:creature devotion:{r}{g}` is the whole of
        # `e:khm t:creature`, and `!"Boggart Ram-Gang" devotion={r}{r}{r}{g}{g}{g}` comes back
        # with all five of its printings under that same warning.
        #
        # So the measure this leaf computes has no reference answer here and is not asserted
        # against one; what IS pinned is that the leaf does not crash and stays self-consistent.
        # Every value Scryfall DOES answer -- a single color, or a hybrid, whose two lanes are
        # equal by construction -- has one symbol count, which is the target it compares against.
        #
        # THE ANSWER MOVED WHEN THE MEASURE BECAME DISTINCT PIPS, and only on this refused shape.
        # Boggart Ram-Gang is {R/G}{R/G}{R/G}: three pips, each red AND green. The summed lanes
        # read 6 against a target of 3 and the row missed; the pip count reads 3, which is what
        # its devotion to red-or-green actually is, and the row matches. Neither number is
        # Scryfall's, because Scryfall answers this query with the whole corpus.
        total_r3g3, _ = _run(engine, 'devotion={R}{R}{R}{G}{G}{G} name="Boggart Ram-Gang"')
        total_r6, _ = _run(engine, 'devotion={R}{R}{R}{R}{R}{R} name="Boggart Ram-Gang"')
        assert total_r3g3 == 4, "three pips that are red or green, against a target of 3"
        # Red ALONE is a single-lane query, which the pip correction cannot touch -- one bit cannot
        # be matched twice by one pip -- so this stays exactly what it was: devotion to red is 3.
        assert total_r6 == 0, "and red alone is 3, not 6"

    def test_devotion_le_subset(self, engine: QueryEngine) -> None:
        # Shivan Dragon {R: 2} is a subset of {R: 2}; Boggart Ram-Gang {R: 3, G: 3} is not
        total_shivan, _ = _run(engine, 'devotion<={R}{R} name="Shivan Dragon"')
        total_boggart, _ = _run(engine, 'devotion<={R}{R} name="Boggart Ram-Gang"')
        assert total_shivan == 5
        assert total_boggart == 0

    def test_devotion_le_empty_devotion_matches(self, engine: QueryEngine) -> None:
        # Sol Ring {1} has empty devotion (generic pips don't count), and the empty
        # object is a subset of any query — matching SQL's devotion <@ query.
        total, _ = _run(engine, 'devotion<={R}{R} name="Sol Ring"')
        assert total == 5

    def test_devotion_gt_strict(self, engine: QueryEngine) -> None:
        # > means contains-but-not-equal: Boggart {R: 3, G: 3} > {R}; Bolt's
        # devotion is the empty set (Instant, not a permanent), which can't
        # satisfy any positive devotion query, > included.
        total_boggart, _ = _run(engine, 'devotion>{R} name="Boggart Ram-Gang"')
        total_bolt, _ = _run(engine, 'devotion>{R} name="Lightning Bolt"')
        assert total_boggart == 4
        assert total_bolt == 0

    def test_devotion_ne(self, engine: QueryEngine) -> None:
        # != is not-exactly-equal: Bolt's devotion is the empty set (Instant),
        # which is never exactly {R: 1}, so != matches all 10 printings; Shivan
        # {R: 2} is a permanent whose devotion isn't exactly {R: 1} either.
        total_bolt, _ = _run(engine, 'devotion!={R} name="Lightning Bolt"')
        total_shivan, _ = _run(engine, 'devotion!={R} name="Shivan Dragon"')
        assert total_bolt == 10
        assert total_shivan == 5

    def test_devotion_phyrexian_counts_as_color(self, engine: QueryEngine) -> None:
        # Cathedral Membrane {1}{W/P}: the W in {W/P} counts as 1 W pip, same
        # as any other hybrid — Phyrexian's "or 2 life" alternate cost doesn't
        # change how the color letter counts toward devotion.
        total, _ = _run(engine, 'devotion:{W} name="Cathedral Membrane"')
        assert total == 1


class TestManaCost:
    """Tests for mana= / mana: queries, which use the faithful pip map (not devotion).

    Key invariant: {R/G}{R/G}{R/G} must NOT match mana:{R} (the card has no pure-R
    pips), even though devotion:{R} does match. If the pip/devotion split regresses,
    these tests will catch it.
    """

    def test_mana_contains_pure_pip(self, engine: QueryEngine) -> None:
        # Lightning Bolt has exactly {R}; mana:{R} should match all 10 printings
        total, _ = _run(engine, 'mana:{R} name="Lightning Bolt"')
        assert total == 10

    def test_mana_contains_hybrid_symbol(self, engine: QueryEngine) -> None:
        # Boggart Ram-Gang costs {R/G}{R/G}{R/G}; mana:{R/G} matches
        total, _ = _run(engine, 'mana:{R/G} name="Boggart Ram-Gang"')
        assert total == 4

    def test_mana_hybrid_does_not_match_pure_color(self, engine: QueryEngine) -> None:
        # Boggart Ram-Gang has NO pure {R} pips — only {R/G}.
        # mana:{R} (contains pure red) must NOT match, even though devotion:{R} does.
        total, _ = _run(engine, 'mana:{R} name="Boggart Ram-Gang"')
        assert total == 0

    def test_mana_exact_match(self, engine: QueryEngine) -> None:
        # Lightning Bolt mana cost is exactly {R}
        total, _ = _run(engine, 'mana="{R}" name="Lightning Bolt"')
        assert total == 10

    def test_mana_exact_excludes_superset(self, engine: QueryEngine) -> None:
        # Shivan Dragon costs {4}{R}{R} — mana="{R}" must not match
        total, _ = _run(engine, 'mana="{R}" name="Shivan Dragon"')
        assert total == 0

    def test_mana_contains_2w_hybrid(self, engine: QueryEngine) -> None:
        # Spectral Procession costs {2/W}{2/W}{2/W}; mana:{2/W} matches
        total, _ = _run(engine, 'mana:{2/W} name="Spectral Procession"')
        assert total == 6

    def test_mana_2w_hybrid_does_not_match_pure_white(self, engine: QueryEngine) -> None:
        # Spectral Procession has no pure {W} pips
        total, _ = _run(engine, 'mana:{W} name="Spectral Procession"')
        assert total == 0

    def test_mana_contains_phyrexian_symbol(self, engine: QueryEngine) -> None:
        # Cathedral Membrane costs {1}{W/P}; mana:{W/P} matches. Like any
        # other hybrid, {W/P} is an opaque key for mana: (no color/devotion
        # splitting — see test_mana_phyrexian_does_not_match_pure_white).
        total, _ = _run(engine, 'mana:{W/P} name="Cathedral Membrane"')
        assert total == 1

    def test_mana_phyrexian_does_not_match_pure_white(self, engine: QueryEngine) -> None:
        # Cathedral Membrane has no pure {W} pips — only {W/P}.
        total, _ = _run(engine, 'mana:{W} name="Cathedral Membrane"')
        assert total == 0

    def test_mana_x_is_its_own_symbol(self, engine: QueryEngine) -> None:
        # Fireball costs {X}{R}. X is a real pip symbol (its own lane), not a
        # hybrid — mana:{X} matches it and must not match a card with no X.
        total_fireball, _ = _run(engine, 'mana:{X} name="Fireball"')
        total_bolt, _ = _run(engine, 'mana:{X} name="Lightning Bolt"')
        assert total_fireball == 1
        assert total_bolt == 0

    def test_mana_x_bare_same_as_braced(self, engine: QueryEngine) -> None:
        # Bare (unbraced) x must behave identically to braced {X} — confirmed
        # against the real Scryfall API (mana:x == mana:{x}). This regresses
        # a real bug: the query-string parser used to silently drop X, braced
        # or not.
        total_braced, _ = _run(engine, 'mana:{X} name="Fireball"')
        total_bare, _ = _run(engine, 'mana:x name="Fireball"')
        assert total_braced == total_bare == 1

    def test_mana_x_excluded_from_cmc(self, engine: QueryEngine) -> None:
        # X contributes 0 to cmc (real Scryfall: Fireball {X}{R} has cmc 1.0,
        # not 2.0) — mana:{X}{R} (implied cmc 1) matches; mana:{X}{R}{R}
        # (implied cmc 2) must not, since Fireball's actual cmc is 1.
        total_cmc1, _ = _run(engine, 'mana:{X}{R} name="Fireball"')
        total_cmc2, _ = _run(engine, 'mana:{X}{R}{R} name="Fireball"')
        assert total_cmc1 == 1
        assert total_cmc2 == 0


class TestColorIdentity:
    def test_identity_subset_green(self, engine: QueryEngine) -> None:
        # id:g = "fits in a mono-green deck" = identity ⊆ {G}
        # Tarmogoyf (11) + colorless (Black Lotus 5 + Sol Ring 5)
        total, _ = _run(engine, "id:g")
        assert total == 21

    def test_identity_subset_blue(self, engine: QueryEngine) -> None:
        # Counterspell (6) + Jace (10) + colorless (10)
        total, _ = _run(engine, "id:u")
        assert total == 26

    def test_identity_superset_matches_all(self, engine: QueryEngine) -> None:
        # Every card fits in a 5-color deck
        total, _ = _run(engine, "id:wubrg")
        assert total == 90

    def test_identity_differs_from_color(self, engine: QueryEngine) -> None:
        # Nicol Bolas (UBR) has c:r but only cards with identity ⊆ {R} fit in a mono-red deck
        # Nicol Bolas has B+U+R identity so does NOT match id:r
        total_color, _ = _run(engine, "c:r")  # includes Nicol Bolas
        total_identity, _ = _run(engine, "id:r")  # excludes Nicol Bolas
        assert total_color > total_identity


class TestRarityAndLoyalty:
    def test_rarity_common(self, engine: QueryEngine) -> None:
        # +2: Monastery Messenger and Cathedral Membrane are both common
        total, _ = _run(engine, "r=common")
        assert total == 17

    def test_rarity_rare(self, engine: QueryEngine) -> None:
        total, _ = _run(engine, "r=rare")
        assert total == 22

    def test_rarity_mythic(self, engine: QueryEngine) -> None:
        # Jace (10) + Nicol Bolas (7) + Tarmogoyf mythic prints (8) + Kitchen Finks rare? (1) + Lightning Bolt mythic (1)
        total, _ = _run(engine, "r=mythic")
        assert total == 27

    def test_rarity_gte_rare(self, engine: QueryEngine) -> None:
        # rare (22) + mythic (27)
        total, _ = _run(engine, "r>=rare")
        assert total == 49

    def test_loyalty_exact(self, engine: QueryEngine) -> None:
        # Jace, the Mind Sculptor starts at 3 loyalty — all 10 printings
        total, cards = _run(engine, "loy=3")
        assert total == 10
        assert all(c["name"] == "Jace, the Mind Sculptor" for c in cards)

    def test_loyalty_gte(self, engine: QueryEngine) -> None:
        # Jace (loy=3, 10) + Nicol Bolas (loy=5, 7)
        total, _ = _run(engine, "loy>=3")
        assert total == 17

    def test_loyalty_nonzero(self, engine: QueryEngine) -> None:
        # Only planeswalkers have loyalty
        total, _ = _run(engine, "loy>0")
        assert total == 17


class TestKeywordsAndSubtypes:
    def test_keyword_flying(self, engine: QueryEngine) -> None:
        # Serra Angel (7) + Shivan Dragon (5)
        total, _ = _run(engine, "keyword:flying")
        assert total == 12

    def test_keyword_vigilance(self, engine: QueryEngine) -> None:
        total, cards = _run(engine, "keyword:vigilance")
        assert total == 7
        assert all(c["name"] == "Serra Angel" for c in cards)

    def test_keyword_and(self, engine: QueryEngine) -> None:
        # Cards with BOTH flying AND vigilance: only Serra Angel
        total, _ = _run(engine, "keyword:flying keyword:vigilance")
        assert total == 7

    def test_subtype_angel(self, engine: QueryEngine) -> None:
        total, cards = _run(engine, "t:angel")
        assert total == 7
        assert all(c["name"] == "Serra Angel" for c in cards)

    def test_subtype_dragon(self, engine: QueryEngine) -> None:
        total, cards = _run(engine, "t:dragon")
        assert total == 5
        assert all(c["name"] == "Shivan Dragon" for c in cards)

    def test_subtype_goblin(self, engine: QueryEngine) -> None:
        # Boggart Ram-Gang is a Goblin Warrior
        total, cards = _run(engine, "t:goblin")
        assert total == 4
        assert all(c["name"] == "Boggart Ram-Gang" for c in cards)

    def test_subtype_no_match(self, engine: QueryEngine) -> None:
        total, _ = _run(engine, "t:elf")
        assert total == 0

    def test_subtype_le_empty_collection_matches(self, engine: QueryEngine) -> None:
        # SQL: col <@ ARRAY['Dragon'] is true for an empty array (vacuously).
        # Cards with no subtypes should match t<="Dragon" on both paths.
        total_le, _ = _run(engine, 't<="Dragon"')
        total_dragon, _ = _run(engine, "t:dragon")
        # LE includes Dragon-only cards plus all cards with no subtypes (38 in
        # fixture; Fireball has no subtypes)
        assert total_le == total_dragon + 38


class TestLegalityAndFormats:
    def test_legal_in_legacy(self, engine: QueryEngine) -> None:
        # Black Lotus is banned in legacy — 80 cards are legal (Monastery
        # Messenger, Cathedral Membrane, and Fireball are all legacy-legal)
        total, _ = _run(engine, "f:legacy")
        assert total == 80

    def test_legal_in_pauper(self, engine: QueryEngine) -> None:
        # Only commons are legal in pauper; Monastery Messenger is pauper-legal,
        # Cathedral Membrane is not
        total, _ = _run(engine, "f:pauper")
        assert total == 22

    def test_banned_in_commander(self, engine: QueryEngine) -> None:
        # Black Lotus (5 printings) is banned in commander
        total, cards = _run(engine, "banned:commander")
        assert total == 5
        assert all(c["name"] == "Black Lotus" for c in cards)

    def test_restricted_in_vintage(self, engine: QueryEngine) -> None:
        # Black Lotus (5) + Sol Ring (5) are restricted in vintage
        total, _ = _run(engine, "restricted:vintage")
        assert total == 10


class TestCardProperties:
    def test_border_black(self, engine: QueryEngine) -> None:
        # +3: Monastery Messenger, Cathedral Membrane, and Fireball are all black-bordered
        total, _ = _run(engine, "border:black")
        assert total == 73

    def test_border_borderless(self, engine: QueryEngine) -> None:
        total, _ = _run(engine, "border:borderless")
        assert total == 10

    def test_layout_normal(self, engine: QueryEngine) -> None:
        # All fixture cards are normal layout
        total, _ = _run(engine, "layout:normal")
        assert total == 90

    def test_frame_2015(self, engine: QueryEngine) -> None:
        total_2015, _ = _run(engine, "frame:2015")
        total_1993, _ = _run(engine, "frame:1993")
        assert total_2015 > 0
        assert total_1993 > 0
        assert total_2015 + total_1993 < 87  # other frames exist too

    def test_watermark_fnm(self, engine: QueryEngine) -> None:
        # Kitchen Finks f09 has FNM watermark
        total, cards = _run(engine, "watermark:fnm")
        assert total == 1
        assert cards[0]["name"] == "Kitchen Finks"

    def test_year_filter_with_date_objects(self, fresh_engine: Callable[[], QueryEngine]) -> None:
        # _reload_engine() feeds rows straight from psycopg, which returns date
        # columns as datetime.date (not str). The engine must extract those, or
        # released_at silently becomes "" and every date/year filter goes empty.
        # Card "c" keeps a string date on purpose: JSON-sourced reloads (e.g. the
        # engine_cards.json fixture) still send strings, so both forms must work.
        base = {
            "card_name": "Test Beater",
            "type_line": "Creature",
            "creature_power": 9,
            "creature_power_text": "9",
        }
        e = fresh_engine()
        e.reload(
            [
                {**base, "oracle_id": "a", "released_at": datetime.date(2026, 3, 15)},
                {**base, "oracle_id": "b", "released_at": datetime.date(2024, 1, 1)},
                {**base, "oracle_id": "c", "released_at": "2026-07-04"},
            ]
        )
        total, _ = _run(e, "power>8 year=2026")
        assert total == 2
        total_date, _ = _run(e, "date>=2026-01-01")
        assert total_date == 2

    def test_uuid_objects_accepted_for_oracle_scryfall_illustration(self, fresh_engine: Callable[[], QueryEngine]) -> None:
        # psycopg returns uuid.UUID objects (not str) for UUID columns once the
        # UUIDToStringLoader shim is removed. The engine must accept both forms:
        # UUID objects from DB rows and strings from JSON-sourced test fixtures.
        oid_a = uuid.uuid4()
        oid_b = uuid.uuid4()
        sid_a = uuid.uuid4()
        sid_b = uuid.uuid4()
        iid_shared = uuid.uuid4()
        cards = [
            {
                "card_name": "UUID Card A",
                "type_line": "Instant",
                "oracle_id": oid_a,
                "scryfall_id": sid_a,
                "illustration_id": iid_shared,
            },
            {
                "card_name": "UUID Card B",
                "type_line": "Instant",
                "oracle_id": oid_b,
                "scryfall_id": sid_b,
                "illustration_id": iid_shared,
            },
        ]
        e = fresh_engine()
        e.reload(cards)
        # Both cards are in the store
        total, results = _run(e, "", unique="printing", fields=["name", "scryfall_id", "illustration_id"])
        assert total == 2
        names = {c["name"] for c in results}
        assert names == {"UUID Card A", "UUID Card B"}
        # scryfall_id and illustration_id come back as canonical lowercase-hyphenated text, not
        # uuid.UUID: the object cost 76 ns/row to build against 22 for the string, and the serializer only
        # turned it back into this text anyway. _search_sql casts both with ::text to match.
        for c in results:
            assert isinstance(c["scryfall_id"], str)
            assert c["scryfall_id"] == str(uuid.UUID(c["scryfall_id"]))
            assert isinstance(c["illustration_id"], str)
            assert c["illustration_id"] == str(uuid.UUID(c["illustration_id"]))
        # unique=artwork groups by illustration_id *within an oracle card*. Scryfall
        # assigns each illustration_id to exactly one oracle_id, so two different
        # oracle cards sharing one (as this synthetic fixture does) is impossible in
        # real data; the store groups them per card and reports two artwork groups.
        total_art, _ = _run(e, "", unique="artwork")
        assert total_art == 2

    def test_year_1993(self, engine: QueryEngine) -> None:
        # Alpha/Beta/Unlimited/CED/CEI all released in 1993
        total, _ = _run(engine, "year=1993")
        assert total == 27

    def test_date_gte_2025(self, engine: QueryEngine) -> None:
        total, _ = _run(engine, "date>=2025-01-01")
        assert total > 0

    def test_collector_number_exact(self, engine: QueryEngine) -> None:
        # Black Lotus in Alpha is collector number 232
        total, cards = _run(engine, "number=232")
        assert total == 1
        assert cards[0]["name"] == "Black Lotus"

    def test_collector_number_lte(self, engine: QueryEngine) -> None:
        # +1: Cathedral Membrane is cn 5 (Monastery Messenger is cn 208, excluded)
        total, _ = _run(engine, "cn<=10")
        assert total == 7

    def test_flavor_text_contains(self, engine: QueryEngine) -> None:
        # Shivan Dragon flavor text mentions "dragon"
        total, cards = _run(engine, "ft:dragon")
        assert total == 5
        assert all(c["name"] == "Shivan Dragon" for c in cards)


class TestPriceFilters:
    def test_usd_lt(self, engine: QueryEngine) -> None:
        total, _ = _run(engine, "usd<2")
        assert total == 17

    def test_usd_gt(self, engine: QueryEngine) -> None:
        # High-value Alpha/Beta/special prints
        total, _ = _run(engine, "usd>100")
        assert total == 13

    def test_usd_filter_excludes_null(self, engine: QueryEngine) -> None:
        # Cards with null price should not match any usd comparison
        total_lt, _ = _run(engine, "usd<999")
        total_all, _ = _run(engine)
        assert total_lt < total_all  # some cards have null price


class TestProduces:
    def test_produces_white(self, engine: QueryEngine) -> None:
        # Only Black Lotus produces white mana in our fixture
        total, cards = _run(engine, "produces:w")
        assert total == 5
        assert all(c["name"] == "Black Lotus" for c in cards)

    def test_produces_black(self, engine: QueryEngine) -> None:
        # Black Lotus (5) + Dark Ritual (5) both produce black mana
        total, _ = _run(engine, "produces:b")
        assert total == 10


class TestTags:
    """Tests for is: (card_is_tags) and otag: (card_oracle_tags).

    Tags are not populated by the Scryfall tagger in this DB; the fixture
    was patched with representative values:
      card_is_tags: {"spell": true} for instants/sorceries, {"permanent": true} for others
      card_oracle_tags: {"burn": true} for Lightning Bolt, {"counter-spell": true} for Counterspell
    """

    def test_is_spell(self, engine: QueryEngine) -> None:
        # Instants (Lightning Bolt 10 + Counterspell 6 + Dark Ritual 5)
        # + Sorceries (Spectral Procession 6)
        total, _ = _run(engine, "is:spell")
        assert total == 27

    def test_is_permanent(self, engine: QueryEngine) -> None:
        # is:permanent is rewritten to a type-union (api/parsing/rewrite.py), so it no longer
        # consults the synthetic "permanent" tag -- it matches every permanent-type card,
        # including 2 the fixture left untagged (hence 62, not the 60 tagged "permanent").
        total, _ = _run(engine, "is:permanent")
        assert total == 62

    def test_otag_burn(self, engine: QueryEngine) -> None:
        total, cards = _run(engine, "otag:burn")
        assert total == 10
        assert all(c["name"] == "Lightning Bolt" for c in cards)

    def test_otag_counter_spell(self, engine: QueryEngine) -> None:
        total, cards = _run(engine, "otag:counter-spell")
        assert total == 6
        assert all(c["name"] == "Counterspell" for c in cards)

    def test_otag_no_match(self, engine: QueryEngine) -> None:
        total, _ = _run(engine, "otag:ramp")
        assert total == 0


class TestCommonCardTypes:
    """Tests for engine.common_card_types().

    Counts types and subtypes across preferred printings only (one per oracle card).
    The fixture has 13 oracle cards; expected counts reflect the preferred printing
    of each group, not all 87 printings.
    """

    def test_returns_dict(self, engine: QueryEngine) -> None:
        result = engine.common_card_types()
        assert isinstance(result, dict)

    def test_type_counts(self, engine: QueryEngine) -> None:
        result = engine.common_card_types()
        # 16 oracle groups: 3 artifacts, 7 creatures, 3 instants, 2 legendary
        # planeswalkers, 2 sorceries. Jace and Nicol Bolas are both
        # Legendary+Planeswalker; Cathedral Membrane is Artifact+Creature
        # (counts toward both); Monastery Messenger is a plain Creature;
        # Fireball is a plain Sorcery (alongside Spectral Procession).
        assert result["Artifact"] == 3
        assert result["Creature"] == 7
        assert result["Instant"] == 3
        assert result["Legendary"] == 2
        assert result["Planeswalker"] == 2
        assert result["Sorcery"] == 2

    def test_subtype_counts(self, engine: QueryEngine) -> None:
        result = engine.common_card_types()
        # One preferred printing per oracle group; each group has a unique subtype.
        assert result["Angel"] == 1
        assert result["Dragon"] == 1
        assert result["Goblin"] == 1
        assert result["Lhurgoyf"] == 1
        assert result["Ouphe"] == 1
        assert result["Warrior"] == 1

    def test_absent_types_not_present(self, engine: QueryEngine) -> None:
        result = engine.common_card_types()
        # No lands, snow, or basic cards in the fixture.
        assert "Land" not in result
        assert "Basic" not in result
        assert "Snow" not in result
        assert "Battle" not in result

    def test_empty_engine_size_is_zero(self, fresh_engine: Callable[[], QueryEngine]) -> None:
        e = fresh_engine()
        # get_catalog checks size() == 0 and raises HTTPServiceUnavailable.
        assert e.size() == 0


class TestCommonCardKeywords:
    """Tests for engine.common_card_keywords().

    Counts keyword occurrences across preferred printings only (one per oracle card).
    The fixture cards include keywords: flying, haste, persist, vigilance, wither.
    """

    def test_returns_dict(self, engine: QueryEngine) -> None:
        result = engine.common_card_keywords()
        assert isinstance(result, dict)

    def test_known_keywords_present(self, engine: QueryEngine) -> None:
        result = engine.common_card_keywords()
        # The fixture includes cards with flying, haste, persist, vigilance, wither keywords.
        known = {"flying", "haste", "persist", "vigilance", "wither"}
        assert known & result.keys(), "Expected at least one known keyword in the result"

    def test_counts_are_positive(self, engine: QueryEngine) -> None:
        result = engine.common_card_keywords()
        for keyword, count in result.items():
            assert count > 0, f"Keyword {keyword!r} has non-positive count {count}"


class TestOffsetPagination:
    """offset skips rows in sort order; total_cards stays the unpaginated count."""

    def test_offset_windows_tile_the_full_ordering(self, engine: QueryEngine) -> None:
        _, full = _run(engine, "t:creature", unique="card", limit=20)
        _, first = _run(engine, "t:creature", unique="card", limit=10)
        _, second = _run(engine, "t:creature", unique="card", limit=10, offset=10)
        names = [c["name"] for c in full]
        assert [c["name"] for c in first] == names[:10]
        assert [c["name"] for c in second] == names[10:20]

    def test_total_cards_ignores_offset(self, engine: QueryEngine) -> None:
        total_plain, _ = _run(engine, "t:creature", unique="card", limit=5)
        total_offset, _ = _run(engine, "t:creature", unique="card", limit=5, offset=50)
        assert total_offset == total_plain

    def test_offset_past_the_end_is_empty(self, engine: QueryEngine) -> None:
        total, cards = _run(engine, 'name="Lightning Bolt"', unique="card", offset=1000)
        assert cards == []
        assert total >= 1


class TestSamplePreferred:
    """The random draw takes a FILTER, and the pool it samples is that filter's own answer."""

    @staticmethod
    def _corpus() -> list[dict]:
        """Twelve cards, every third one an extra — close to the real store's share of the class."""
        return [
            {
                "card_name": f"Card {i}",
                "oracle_id": f"o{i}",
                "scryfall_id": str(uuid.UUID(int=i)),
                "card_is_tags": {"extra": True} if i % 3 == 0 else {},
            }
            for i in range(12)
        ]

    def test_unfiltered_draw_reaches_every_card(self, fresh_engine: Callable[[], QueryEngine]) -> None:
        e = fresh_engine()
        e.reload(self._corpus())
        drawn = list(e.sample_preferred(12))
        assert len(drawn) == 12, "no filter means the whole corpus is the pool, extras included"

    def test_a_filtered_draw_samples_only_matching_cards(self, fresh_engine: Callable[[], QueryEngine]) -> None:
        """Over enough seeds that a leak shows: the draw is random, the membership is not.

        This is the assertion the front page needed and could not have: `/random_search` sampled
        `0..n_cards` inside the store, so no route above it could exclude anything.
        """
        e = fresh_engine()
        e.reload(self._corpus())
        allowed = {c["name"] for c in _run(e, "-is:extra", unique="card")[1]}
        assert len(allowed) == 8, "8 of the 12 fixture cards are not extras"

        for _ in range(40):
            drawn = list(e.sample_preferred(3, filters=parse_scryfall_query("-is:extra")))
            assert len(drawn) == 3, "the filter admits 8 cards, so 3 are always available"
            for card in drawn:
                assert card["name"] in allowed, f"{card['name']} is an is:extra card the filter excluded"

    def test_the_pool_is_the_querys_answer(self, fresh_engine: Callable[[], QueryEngine]) -> None:
        """Asking for more than the filter admits yields the filter's answer EXACTLY.

        The equality is the point: "what may this draw return" and "what does a search for that
        query return" are one question with one implementation, so the two cannot drift apart.
        """
        e = fresh_engine()
        e.reload(self._corpus())
        total, matching = _run(e, "-is:extra", unique="card")
        drawn = list(e.sample_preferred(12, filters=parse_scryfall_query("-is:extra")))
        assert len(drawn) == total == 8, "the pool is the match set, not the corpus"
        assert sorted(c["name"] for c in drawn) == sorted(c["name"] for c in matching)


class TestFieldSelection:
    """fields= selects which keys come back per card; None keeps the historical 9."""

    def test_default_fields_omit_illustration_and_price(self, engine: QueryEngine) -> None:
        _, cards = _run(engine, 'name="Lightning Bolt"', unique="printing", limit=1)
        assert cards[0].keys() == {
            "name",
            "set_code",
            "collector_number",
            "power",
            "toughness",
            "mana_cost",
            "oracle_text",
            "set_name",
            "type_line",
        }

    def test_loyalty_is_the_printed_string_from_the_engine(self, engine: QueryEngine) -> None:
        """`loyalty` comes from planeswalker_loyalty_text, not the u8 the planner filters on.

        The numeric column is an `Option<u8>` -- "always 1-12" -- so it cannot carry "X" (Nissa,
        Steward of Elements) or "1+*". Before this field existed the key was served by nothing, and
        every planeswalker's card object came back without it.
        """
        _, cards = _run(engine, "t:planeswalker", unique="card", fields=["name", "loyalty"])
        assert cards, "the fixture corpus has planeswalkers"
        assert all(c["loyalty"] for c in cards), f"every planeswalker reports a loyalty: {cards}"
        assert {c["name"]: c["loyalty"] for c in cards} == {
            "Jace, the Mind Sculptor": "3",
            "Nicol Bolas, Planeswalker": "5",
        }

        # A card with no loyalty reports none, rather than a zero the u8 would have implied.
        _, bolt = _run(engine, 'name="Lightning Bolt"', unique="card", limit=1, fields=["name", "loyalty"])
        assert bolt[0]["loyalty"] is None

    def test_engine_columns_feed_every_key_the_loader_reads(self, fresh_engine: Callable[[], QueryEngine]) -> None:
        """A reload from rows projected to exactly ENGINE_COLUMNS still answers `loyalty`.

        The production reload SELECTs ENGINE_COLUMNS and nothing else, so a key card_from_pydict()
        reads that is missing from the list is silently None on every card -- the archive builds,
        every query answers, and the field is just absent. The test above cannot see that: it
        reloads from the raw fixture dicts, which carry every key regardless of the list.

        This one simulates the SQL row shape -- each fixture card cut down to ENGINE_COLUMNS, with
        None where the fixture has no value, exactly as psycopg returns a row -- and asserts the
        printed loyalty survives. It failed before planeswalker_loyalty_text joined the list: the
        column existed, the import filled it, and the SELECT never fetched it.
        """
        cards = json.loads(_FIXTURE.read_text())
        projected = [{col: card.get(col) for col in ENGINE_COLUMNS} for card in cards]
        e = fresh_engine()
        e.reload(projected)

        _, walkers = _run(e, "t:planeswalker", unique="card", fields=["name", "loyalty"])
        assert {c["name"]: c["loyalty"] for c in walkers} == {
            "Jace, the Mind Sculptor": "3",
            "Nicol Bolas, Planeswalker": "5",
        }, "a field the SELECT list does not fetch is silently absent from every card object"

    def test_every_card_object_field_resolves_and_flavor_name_is_the_printings(
        self, fresh_engine: Callable[[], QueryEngine]
    ) -> None:
        """CARD_OBJECT_FIELDS is served in full, and `flavor_name` is the printing's own.

        `resolve_fields` refuses the WHOLE list on one unknown name, and routes.py treats any
        engine exception as "fall back to SQL" -- so a single field the table does not serve turns
        every engine card-object lookup into a silent, permanent SQL fallback with nothing red
        anywhere. That is what `flavor_name` did: the store carried Printing.flavor_name_id and the
        list asked for the key, but no FIELD_TABLE row emitted it.
        """
        cards = json.loads(_FIXTURE.read_text())
        godzilla = dict(cards[0], flavor_name="Godzilla, King of the Monsters")
        e = fresh_engine()
        e.reload([godzilla, *cards[1:]])

        row = e.card_by_scryfall_id(godzilla["scryfall_id"], list(CARD_OBJECT_FIELDS))
        assert row is not None
        assert row.keys() == set(CARD_OBJECT_FIELDS), "every card-object field is served by the engine"
        assert row["flavor_name"] == "Godzilla, King of the Monsters"

        # Absent where Scryfall omits the key, not "" -- the object builder splats the key in only
        # when the value is truthy, so None is what keeps it off the ~99.5% of printings without one.
        plain = e.card_by_scryfall_id(cards[1]["scryfall_id"], list(CARD_OBJECT_FIELDS))
        assert plain is not None
        assert plain["flavor_name"] is None

    def test_a_foreign_printing_is_found_by_its_id(self, fresh_engine: Callable[[], QueryEngine]) -> None:
        """Every id a widened query returns resolves by id, to the row the query returned."""
        cards = json.loads(_FIXTURE.read_text())
        english = cards[0]
        foreign = dict(
            english,
            scryfall_id="0f0f0f0f-1111-4111-8111-0f0f0f0f0f0f",
            is_canonical=False,
            card_lang="ja",
            printed_name="ブラック・ロータス",
        )
        e = fresh_engine()
        e.reload([*cards, foreign])
        fields = list(CARD_OBJECT_FIELDS)

        total, rows = e.query(
            filters=parse_scryfall_query('name="Black Lotus"'),
            unique="printing",
            limit=200,
            fields=fields,
            include_multilingual=True,
        )
        assert total == len(rows) == 1 + sum(card["card_name"] == "Black Lotus" for card in cards)
        assert [e.card_by_scryfall_id(row["scryfall_id"], fields) for row in rows] == list(rows)

        found = e.card_by_scryfall_id(foreign["scryfall_id"], ["name", "printed_name"])
        assert found == {"name": "Black Lotus", "printed_name": "ブラック・ロータス"}
        # Its English twin is still its own row, and an id nothing carries is still None.
        assert e.card_by_scryfall_id(english["scryfall_id"], ["name", "printed_name"]) == {
            "name": "Black Lotus",
            "printed_name": None,
        }
        assert e.card_by_scryfall_id(str(uuid.uuid4()), fields) is None

    def test_requested_fields_returned_exactly(self, engine: QueryEngine) -> None:
        _, cards = _run(
            engine,
            'name="Lightning Bolt"',
            unique="printing",
            limit=1,
            fields=["name", "illustration_id", "price_usd", "prefer_score"],
        )
        assert cards[0].keys() == {"name", "illustration_id", "price_usd", "prefer_score"}

    def test_illustration_id_groups_shared_art(self, engine: QueryEngine) -> None:
        # Lightning Bolt has 10 printings across 6 distinct illustration_ids.
        _, cards = _run(
            engine,
            'name="Lightning Bolt"',
            unique="printing",
            fields=["set_code", "illustration_id"],
        )
        assert len({c["illustration_id"] for c in cards}) == 6

    def test_price_usd_matches_prefer_ordering(self, engine: QueryEngine) -> None:
        # Cheapest Lightning Bolt is m11 at $1.47 (see TestPrefer.test_prefer_usd_low...).
        _, cards = _run(
            engine,
            'name="Lightning Bolt"',
            unique="card",
            prefer="usd_low",
            fields=["set_code", "price_usd"],
        )
        assert cards[0]["set_code"] == "m11"
        assert cards[0]["price_usd"] == pytest.approx(1.47)

    def test_unknown_field_raises(self, engine: QueryEngine) -> None:
        with pytest.raises(UnknownFieldError):
            _run(engine, unique="printing", fields=["not_a_real_field"])

    def test_card_data_fields_ship_scryfall_shapes(self, engine: QueryEngine) -> None:
        """layout/cmc/rarity/color_identity/legalities come back Scryfall-shaped."""
        _, cards = _run(
            engine,
            'name="Lightning Bolt"',
            unique="card",
            limit=1,
            fields=["name", "layout", "cmc", "rarity", "color_identity", "legalities"],
        )
        card = cards[0]
        assert card["layout"] == "normal"
        assert card["cmc"] == 1
        assert card["rarity"] == "common"
        # WUBRG-ordered letter tuple, not the raw JSONB object. A tuple because the engine serves
        # this field from one cached object per color mask, which only an immutable type allows;
        # the SQL path's _identity_letters matches it, and the serializer writes either as a JSON array.
        assert card["color_identity"] == ("R",)
        legalities = card["legalities"]
        assert legalities["modern"] == "legal"
        assert set(legalities.values()) <= {"legal", "not_legal", "restricted", "banned"}

    def test_color_identity_is_alphabetically_ordered(self, engine: QueryEngine) -> None:
        # Any multicolor card: letters come back ALPHABETICALLY, regardless of storage order.
        #
        # This read WUBRG until it was checked against the data. Of the 540,484 printings in the
        # 2026-08-16 all_cards bulk, every one of the 54,463 multi-colour `colors` arrays, all
        # 96,030 multi-colour `color_identity` arrays and all 37,956 multi-symbol `produced_mana`
        # arrays is in ascending letter order — and only 10,663 of the `colors` arrays are ALSO
        # WUBRG-ordered. Scryfall serves ["R","U"] for Fire // Ice and ["B","G","R","U","W"] for
        # Invasion of Alara; WUBRG was the coincidence and the alphabet is the rule.
        _, cards = _run(engine, "id>=rg", unique="card", limit=5, fields=["name", "color_identity"])
        for card in cards:
            letters = card["color_identity"]
            assert letters == tuple(sorted(letters))
            assert {"R", "G"} <= set(letters)


class TestCardsByScryfallIds:
    """`cards_by_scryfall_ids`: a page of cards by id in one call, as `card_by_scryfall_id` answers each."""

    FOREIGN_ID = "0f0f0f0f-2222-4222-8222-0f0f0f0f0f0f"
    ABSENT_ID = "dededede-2222-4222-8222-dededededede"

    @pytest.fixture(name="multilingual_engine")
    def multilingual_engine_fixture(self, fresh_engine: Callable[[], QueryEngine]) -> QueryEngine:
        """The fixture corpus plus one foreign printing, which the store keeps apart from the canonical ones."""
        cards = json.loads(_FIXTURE.read_text())
        foreign = dict(cards[0], scryfall_id=self.FOREIGN_ID, is_canonical=False, card_lang="ja", printed_name="外国語版")
        e = fresh_engine()
        e.reload([*cards, foreign])
        return e

    def test_every_printing_is_the_row_its_own_lookup_answers(self, multilingual_engine: QueryEngine) -> None:
        fields = list(CARD_OBJECT_FIELDS)
        ids = [card["scryfall_id"] for card in reversed(json.loads(_FIXTURE.read_text()))]
        ids.insert(1, self.FOREIGN_ID)
        rows = multilingual_engine.cards_by_scryfall_ids(ids, fields)
        assert [row["scryfall_id"] for row in rows] == ids
        assert rows == [multilingual_engine.card_by_scryfall_id(card_id, fields) for card_id in ids]
        assert rows[1]["printed_name"] == "外国語版"

    def test_an_absent_id_holds_its_place_and_a_repeated_one_is_answered_twice(self, multilingual_engine: QueryEngine) -> None:
        bolt, sol = "Lightning Bolt", "Sol Ring"
        by_name = {card["card_name"]: card["scryfall_id"] for card in json.loads(_FIXTURE.read_text())}
        ids = [by_name[sol], self.ABSENT_ID, by_name[bolt], "", by_name[sol]]
        rows = multilingual_engine.cards_by_scryfall_ids(ids, ["name"])
        assert rows == [{"name": sol}, None, {"name": bolt}, None, {"name": sol}]

    def test_no_ids_is_no_rows(self, multilingual_engine: QueryEngine) -> None:
        assert multilingual_engine.cards_by_scryfall_ids([], ["name"]) == []

    def test_an_unknown_field_is_refused(self, multilingual_engine: QueryEngine) -> None:
        """Refused for the call, whatever it asks for, so a bad list cannot hide behind a page of misses."""
        with pytest.raises(UnknownFieldError):
            multilingual_engine.cards_by_scryfall_ids([self.ABSENT_ID], ["name", "no_such_field"])


class TestExplain:
    """explain()/explain_analyze() (#745): the router's own cost model as an on-demand diagnostic.

    Not a search result — see docs/issues/00745-engine-explain-analyze.md.
    """

    def test_explain_ranks_applicable_plans_ascending(self, engine: QueryEngine) -> None:
        filters = parse_scryfall_query("t:creature")
        result = engine.explain(filters=filters, unique="card", orderby="edhrec", direction="asc", limit=50, offset=0)
        rows = result["plans"]

        assert rows, "GatheredScan is always applicable"
        assert {"plan", "predicted_ns"} <= rows[0].keys()
        predicted_ns = [row["predicted_ns"] for row in rows]
        assert predicted_ns == sorted(predicted_ns)
        assert any(row["plan"] == "GatheredScan" for row in rows)

    def test_explain_reports_the_features_the_cost_model_consumes(self, engine: QueryEngine) -> None:
        """The acquire vector is the point of the diagnostic.

        A calibration fit regresses on exactly what `cost::plan_cost` reads, rather than on a
        reconstruction of it that can drift.
        """
        filters = parse_scryfall_query("t:creature")
        acquire = engine.explain(filters=filters, unique="card", orderby="edhrec", direction="asc", limit=50, offset=0)["acquire"]

        assert acquire["count_source"], "every query is acquired through some branch"
        # The cost model's own inputs, so a mis-counted feature is visible as itself.
        assert {"eval_domain", "scan_units", "matches", "n_cards", "n_printings", "residual_tier_ns100"} <= acquire.keys()
        assert acquire["limit"] == 50
        assert acquire["offset"] == 0
        assert acquire["n_cards"] > 0
        assert acquire["eval_domain"] <= acquire["n_cards"], "candidates cannot exceed the card universe"

    def test_explain_analyze_matches_explain_and_times_every_plan(self, engine: QueryEngine) -> None:
        filters = parse_scryfall_query("t:creature")
        explained = engine.explain(filters=filters, unique="card", orderby="edhrec", direction="asc", limit=50, offset=0)
        analyzed = engine.explain_analyze(
            filters=filters,
            unique="card",
            prefer="default",
            orderby="edhrec",
            direction="asc",
            limit=50,
            offset=0,
            num_warmups=1,
            num_trials=3,
        )

        # Same plans, same order, same predicted_ns -- explain_analyze must never
        # diverge from explain (they share the engine's acquire_plan_features step).
        assert [row["plan"] for row in analyzed["plans"]] == [row["plan"] for row in explained["plans"]]
        assert [row["predicted_ns"] for row in analyzed["plans"]] == [row["predicted_ns"] for row in explained["plans"]]
        # The features must agree too, not just the predictions: they are the inputs those
        # predictions are computed from, and a harness that reads one and times the other would be
        # silently comparing two different queries.
        assert analyzed["acquire"]["count_source"] == explained["acquire"]["count_source"]
        for key in ("eval_domain", "scan_units", "matches"):
            assert analyzed["acquire"][key] == explained["acquire"][key]
        for row in analyzed["plans"]:
            # A structurally-applicable plan's fastpath can still decline at runtime
            # (empty trials_ns); otherwise warmups are discarded and exactly
            # num_trials recorded.
            assert row["trials_ns"] == [] or len(row["trials_ns"]) == 3
            assert all(t >= 0 for t in row["trials_ns"])
            # A decline is reported as its own thing rather than as an absence: it produced no page,
            # so it is not a trial, but it still cost wall time and named the gate that fired. The
            # two are mutually exclusive because a decline is deterministic for one query and store.
            assert not (row["trials_ns"] and row["declined_ns"]), f"{row['plan']} reported both trials and declines"
            if row["declined_ns"]:
                assert len(row["declined_ns"]) == 3
                # Nothing executed, so a non-zero counter here would be another plan's.
                assert (row["cards_visited"], row["matches_pushed"], row["ns_round_total"]) == (0, 0, 0)
        assert any(row["plan"] == "GatheredScan" and len(row["trials_ns"]) == 3 for row in analyzed["plans"])

    def test_explain_analyze_counters_track_the_features_that_predict_them(self, engine: QueryEngine) -> None:
        """Each counter exists to check the feature that is supposed to predict it.

        A mis-counted feature then shows up as itself rather than as a rate that will not calibrate.
        `t:creature`/card narrows, so the plan that runs must visit candidates and push results, and
        the phase split must account for the round it reports.
        """
        filters = parse_scryfall_query("t:creature")
        result = engine.explain_analyze(
            filters=filters,
            unique="card",
            # `prefer` is the PRINTING preference, not a plan selector -- `prefer_from_str` maps
            # anything unrecognised to `Prefer::Default`. explain_analyze times every applicable plan
            # regardless, so the plan under test is looked up by name from the results below.
            prefer="default",
            orderby="edhrec",
            direction="asc",
            limit=50,
            offset=0,
            num_warmups=1,
            num_trials=2,
        )
        acquire = result["acquire"]
        gathered = next(row for row in result["plans"] if row["plan"] == "GatheredScan")
        assert gathered["trials_ns"], "GatheredScan always runs"

        assert gathered["cards_visited"] > 0
        assert gathered["matches_pushed"] > 0
        # Card mode returns one row per matching card, so the pushes ARE the distinct-card total.
        assert gathered["matches_pushed"] <= acquire["n_cards"]
        # The phase split must account for the round, or a phase's cost is attributed to nothing.
        # The phases are disjoint sub-intervals of the round, so they can only sum to less than it --
        # the shortfall is the unmodelled remainder this instrumentation exists to size.
        # NOT asserted individually as > 0: they are timings, and on a corpus this small
        # `prepare_candidates` really does complete inside the clock's granularity and report 0.
        assert gathered["ns_round_total"] >= gathered["ns_loop"]
        phases = gathered["ns_prepare"] + gathered["ns_setup"] + gathered["ns_loop"] + gathered["ns_finish"]
        assert phases <= gathered["ns_round_total"], "phase split exceeds the round it came from"

        # `result_total` is ground truth for the analyzed run itself, which is the whole reason it
        # exists: before it, a harness wanting the true cardinality made a SECOND `query()` call and
        # ASSUMED the two agreed. Check the assumption once here, since every plan is supposed to
        # return the same total for one query -- that is a correctness invariant, not a measurement.
        expected_total, _ = _run(engine, "t:creature", unique="card", orderby="edhrec", limit=50)
        for row in result["plans"]:
            if not row["trials_ns"]:
                continue  # declined at runtime, so it produced no total
            assert row["result_total"] == expected_total, f"{row['plan']} disagrees with query()'s total"


class TestRouterDispatchScope:
    """The router may only pick a plan the dispatch arm for its acquire can execute.

    `PhysicalPlan::applicable` answers "is this plan correct for this query"; it says nothing about
    which artifact the acquire step materialized. A `Prep::Plane` acquire holds the plane bitmap and
    can run that plan's order walk or either candidate-list executor over it — nothing else. The
    router's argmin was unrestricted, so it could hand that arm a plan with no executor there, which
    `exec_from_candidates` met with `unreachable!` — a panic, and one that escapes the SQL fallback
    (`PanicException` derives from `BaseException`), turning a valid query into a bare 500.

    See docs/issues/ for the plane-acquire/plan-mismatch write-up. These queries are the ones that
    panicked on this fixture before `PlanScope` existed, so this class is the regression that fails
    on an engine without it.
    """

    # A bare border or rarity leaf under `unique=card` folds into a plane, so these acquire as
    # `Prep::Plane`; `f:` does too via the legality fold. The limit matters: it is what tipped the
    # cost model onto PrintingCompose, which the plane arm cannot run.
    PLANE_QUERIES = ("f:pauper", "border:borderless", "border:black", "r:mythic", "f:legacy")

    @pytest.mark.parametrize("query", PLANE_QUERIES)
    @pytest.mark.parametrize("limit", [10, 200, 1_000_000])
    def test_plane_acquired_query_never_panics(self, engine: QueryEngine, query: str, limit: int) -> None:
        """1_000_000 is not a synthetic limit — it is what `_search` sends when a request has none."""
        total, cards = _run(engine, query, unique="card", limit=limit)
        assert total >= 0
        assert len(cards) <= min(limit, total)

    @pytest.mark.parametrize("query", PLANE_QUERIES)
    def test_page_size_does_not_change_what_a_query_matches(self, engine: QueryEngine, query: str) -> None:
        """The panic was reachable only at a large limit, so the totals either side of it must agree.

        A plan swap is a performance decision; if the total moves with `limit`, the router swapped in
        a plan that answers a different question.
        """
        small_total, _ = _run(engine, query, unique="card", limit=10)
        large_total, large_cards = _run(engine, query, unique="card", limit=1_000_000)
        assert small_total == large_total
        assert len(large_cards) == large_total, "a limit past the total must return every match"

    def test_the_router_picks_a_plan_its_acquire_can_run(self, engine: QueryEngine) -> None:
        """`explain` marks `picked` as the in-scope argmin, not the cheapest plan overall.

        The full ranking still lists every applicable plan — out-of-scope rows are real calibration
        data for `explain_analyze`, which forces plans and does not route — so `picked` is the only
        field that reports what `run_query_routed` would actually do.
        """
        candidate_plans = {"StreamedSelect", "GatheredScan"}
        scope_of = {"plane": candidate_plans | {"PlanePopcountOrder"}, "candidates": candidate_plans}
        checked = 0
        for query in self.PLANE_QUERIES:
            filters = parse_scryfall_query(query)
            for limit in (10, 200, 1_000_000):
                result = engine.explain(filters=filters, unique="card", limit=limit)
                scope = scope_of.get(result["acquire"]["count_source"])
                if scope is None:
                    continue  # a Prep::Range acquire, whose arm runs every plan
                picked = [row["plan"] for row in result["plans"] if row["picked"]]
                assert len(picked) == 1, f"{query}@{limit}: exactly one plan is picked, got {picked}"
                assert picked[0] in scope, f"{query}@{limit}: picked {picked[0]}, which this acquire cannot run"
                checked += 1
        assert checked, "no query in PLANE_QUERIES acquired through a plane or candidate list"


class TestManyFacedText:
    """A card with more than two faces has no searchable rules text.

    Measured on api.scryfall.com 2026-10-04, each scoped `!"Who // What // When // Where // Why"`
    (five instants): `o:target`, `o:destroy`, `o:"destroy target artifact"`, `o:/target/` and `o:/./`
    are 404, and `o:/^$/` is 1 -- the text is there, and empty. The three-faced Smelt // Herd // Saw
    is the same, and a two-faced split card is searched through its faces as ever.
    """

    _FACES = (
        ("Who", "Target player gains X life."),
        ("What", "Destroy target artifact."),
        ("When", "Counter target creature spell."),
        ("Where", "Destroy target land."),
        ("Why", "Destroy target enchantment."),
    )

    @classmethod
    def _row(cls, face_count: int) -> dict:
        """A split card of the first `face_count` faces, shaped as the import writes a merged row."""
        faces = cls._FACES[:face_count]
        name = " // ".join(face_name for face_name, _text in faces)
        return {
            "card_name": name,
            "card_name_folded": name.lower(),
            "card_layout": "split",
            "type_line": " // ".join(["Instant"] * face_count),
            "card_types": ["Instant"],
            "oracle_id": str(uuid.uuid4()),
            "scryfall_id": str(uuid.uuid4()),
            "oracle_text": "\n//\n".join(text for _face_name, text in faces),
            "card_faces": [
                {"name": face_name, "type_line": "Instant", "oracle_text": text, "mana_cost": "{W}"} for face_name, text in faces
            ],
        }

    @pytest.fixture(name="faced_engine")
    def faced_engine_fixture(self, fresh_engine: Callable[[], QueryEngine]) -> QueryEngine:
        e = fresh_engine()
        e.reload([self._row(face_count) for face_count in (2, 3, 5)])
        return e

    @staticmethod
    def _found(engine: QueryEngine, query: str) -> set[str]:
        return set(_names(_run(engine, query, fields=["name"])[1]))

    @pytest.mark.parametrize("query", ["o:target", "o:destroy", 'o:"destroy target artifact"', "o:/target/", "o:/./"])
    def test_only_the_two_faced_card_is_found_through_its_text(self, faced_engine: QueryEngine, query: str) -> None:
        assert self._found(faced_engine, query) == {"Who // What"}

    def test_the_text_of_the_others_is_there_and_empty(self, faced_engine: QueryEngine) -> None:
        assert self._found(faced_engine, "o:/^$/") == {"Who // What // When", "Who // What // When // Where // Why"}

    def test_a_negated_term_keeps_them(self, faced_engine: QueryEngine) -> None:
        assert self._found(faced_engine, "-o:target") == {"Who // What // When", "Who // What // When // Where // Why"}

    def test_the_name_and_the_type_still_find_all_three(self, faced_engine: QueryEngine) -> None:
        assert len(self._found(faced_engine, "name:what")) == 3
        assert len(self._found(faced_engine, "t:instant")) == 3

    def test_the_emitted_text_is_untouched(self, faced_engine: QueryEngine) -> None:
        _total, cards = _run(faced_engine, 'name:"why"', fields=["name", "oracle_text"])
        assert cards == [{"name": "Who // What // When // Where // Why", "oracle_text": self._row(5)["oracle_text"]}]
