"""Shared test cases for implicit-AND behaviour, used by multiple test modules."""

TESTCASES = [
    # Basic: adjacent words get AND
    {"query": "a b", "expected": "a AND b", "id": "two_words"},
    {"query": "foo bar", "expected": "foo AND bar", "id": "two_words_long"},
    {"query": "a b c", "expected": "a AND b AND c", "id": "three_words"},
    # Single token unchanged
    {"query": "a", "expected": "a", "id": "single_word"},
    {"query": "name:bolt", "expected": "name:bolt", "id": "single_attr_value"},
    # Already explicit AND/OR — no extra AND between them and operands
    {"query": "a AND b", "expected": "a AND b", "id": "explicit_and"},
    {"query": "a OR b", "expected": "a OR b", "id": "explicit_or"},
    {"query": "a AND b AND c", "expected": "a AND b AND c", "id": "and_chain"},
    {"query": "a OR b OR c", "expected": "a OR b OR c", "id": "or_chain"},
    {"query": "a AND b OR c", "expected": "a AND b OR c", "id": "and_or_mixed_1"},
    {"query": "a OR b AND c", "expected": "a OR b AND c", "id": "and_or_mixed_2"},
    # Case-insensitive AND/OR keywords — normalised to uppercase
    {"query": "a and b", "expected": "a AND b", "id": "lowercase_and"},
    {"query": "a And b", "expected": "a AND b", "id": "mixed_case_and"},
    {"query": "a or b", "expected": "a OR b", "id": "lowercase_or"},
    {"query": "a Or b", "expected": "a OR b", "id": "mixed_case_or"},
    {"query": "a and b and c", "expected": "a AND b AND c", "id": "lowercase_and_chain"},
    {"query": "a or b or c", "expected": "a OR b OR c", "id": "lowercase_or_chain"},
    {"query": "a and b OR c", "expected": "a AND b OR c", "id": "lowercase_and_uppercase_or"},
    {"query": "name:foo and type:creature", "expected": "name:foo AND type:creature", "id": "lowercase_and_with_attrs"},
    {"query": "cmc>2 and power<5", "expected": "cmc>2 AND power<5", "id": "lowercase_and_comparisons"},
    {"query": "cmc>2 or power<5", "expected": "cmc>2 OR power<5", "id": "lowercase_or_comparisons"},
    # Attribute:value pairs — AND between pairs, not inside pair
    {"query": "name:foo type:creature", "expected": "name:foo AND type:creature", "id": "two_attr_pairs"},
    {"query": "cmc:3 power:2", "expected": "cmc:3 AND power:2", "id": "cmc_power"},
    {"query": "set:iko name:bolt", "expected": "set:iko AND name:bolt", "id": "set_name"},
    # Parentheses
    {"query": "(a b)", "expected": "(a AND b)", "id": "parens_two_words"},
    {"query": "(foo bar) baz", "expected": "(foo AND bar) AND baz", "id": "parens_then_word"},
    {"query": "a (b c)", "expected": "a AND (b AND c)", "id": "word_then_parens"},
    {"query": "(a AND b) c", "expected": "(a AND b) AND c", "id": "parens_with_and_then_word"},
    # Quoted strings (single token, AND around them)
    {"query": '"Lightning Bolt"', "expected": '"Lightning Bolt"', "id": "quoted_single"},
    {"query": 'a "b c" d', "expected": 'a AND "b c" AND d', "id": "quoted_between_words"},
    {"query": 'name:"Lightning Bolt"', "expected": 'name:"Lightning Bolt"', "id": "attr_quoted_value"},
    {"query": '"a" "b"', "expected": '"a" AND "b"', "id": "two_quoted"},
    # Single-quoted strings
    {"query": "'full art'", "expected": "'full art'", "id": "single_quoted"},
    {"query": "a 'b c' d", "expected": "a AND 'b c' AND d", "id": "single_quoted_between"},
    # Regex patterns (slash-delimited, single token)
    {"query": "name:/bolt/", "expected": "name:/bolt/", "id": "regex_single"},
    # A regex only opens in value position, so two of them means two conditions. The bare form
    # ("/foo/ /bar/") is not a supported shape — see the raises coverage in
    # test_pyparsing_preprocess.py and test_regex_patterns.py.
    {"query": "name:/foo/ o:/bar/", "expected": "name:/foo/ AND o:/bar/", "id": "two_regex"},
    {"query": "name:/bolt/ type:instant", "expected": "name:/bolt/ AND type:instant", "id": "regex_and_attr"},
    # Regex with escaped slash (searching for "/" in pattern, e.g. "life/death")
    {"query": r"name:/life\/death/", "expected": r"name:/life\/death/", "id": "regex_escaped_slash"},
    {"query": r"name:/a\/b/ type:/c\/d/", "expected": r"name:/a\/b/ AND type:/c\/d/", "id": "two_regex_escaped_slash"},
    # Comparison operators — no AND between attr op value
    {"query": "cmc=3", "expected": "cmc=3", "id": "cmp_eq"},
    {"query": "cmc<1r", "expected": "cmc<1r", "id": "cmp_lt_1r_no_space"},
    {"query": "cmc<1 r", "expected": "cmc<1 AND r", "id": "cmp_lt_1_r_with_space"},
    {"query": "cmc>2 power<5", "expected": "cmc>2 AND power<5", "id": "cmp_gt_lt"},
    {"query": "cmc>=3 cmc<=5", "expected": "cmc>=3 AND cmc<=5", "id": "cmp_gte_lte"},
    {"query": "color!=W", "expected": "color!=W", "id": "cmp_neq"},
    # Arithmetic in comparison — no AND inside expression
    {"query": "power+toughness>cmc+cmc", "expected": "power+toughness>cmc+cmc", "id": "arithmetic_comparison"},
    {
        "query": "power+toughness>cmc+cmc+1 fire",
        "expected": "power+toughness>cmc+cmc+1 AND fire",
        "id": "arithmetic_comparison_and_word",
    },
    # Negation: word then - (minus) gets AND so "-" is separate factor
    {"query": "a -b", "expected": "a AND -b", "id": "negation_word_minus"},
    {"query": "flying -t:creature", "expected": "flying AND -t:creature", "id": "negation_keyword_minus"},
    {"query": "id=r -o:enchantment", "expected": "id=r AND -o:enchantment", "id": "attr_negation_attr"},
    # Arithmetic subtraction: numeric-attr - numeric-attr must not get AND (regression guard)
    # No comparison operator — subtraction is still binary, not negation
    {"query": "power - cmc", "expected": "power-cmc", "id": "arith_sub_attr_attr_no_cmp"},
    {"query": "cmc - power", "expected": "cmc-power", "id": "arith_sub_cmc_power_no_cmp"},
    {"query": "power - cmc>1", "expected": "power-cmc>1", "id": "arith_sub_attr_attr_space"},
    {"query": "power - cmc > 1", "expected": "power-cmc>1", "id": "arith_sub_attr_attr_spaces"},
    {"query": "toughness - power > 0", "expected": "toughness-power>0", "id": "arith_sub_toughness_power"},
    {"query": "cmc - 1 > 0", "expected": "cmc-1>0", "id": "arith_sub_attr_literal"},
    {"query": "5 - cmc > 0", "expected": "5-cmc>0", "id": "arith_sub_literal_attr"},
    # Case-insensitive numeric attribute names: uppercase/mixed-case must still be treated as
    # numeric operands so binary '-' is not mistaken for negation (exercises t.lower() fix)
    {"query": "CMC - Power > 1", "expected": "CMC-Power>1", "id": "arith_sub_uppercase_attrs"},
    {"query": "POWER - TOUGHNESS > 0", "expected": "POWER-TOUGHNESS>0", "id": "arith_sub_all_caps_attrs"},
    {"query": "Power > CMC - 1", "expected": "Power>CMC-1", "id": "cmp_rhs_arith_sub_mixed_case"},
    # Arithmetic subtraction after a closing paren (e.g. (expr)-literal>value)
    {"query": "(2*power)-1>3", "expected": "(2*power)-1>3", "id": "arith_sub_paren_minus_literal"},
    {"query": "(2*power) - 1 > 3", "expected": "(2*power)-1>3", "id": "arith_sub_paren_minus_literal_spaces"},
    {"query": "(power+toughness)-cmc>0", "expected": "(power+toughness)-cmc>0", "id": "arith_sub_paren_minus_attr"},
    {"query": "(power+toughness) - cmc > 0", "expected": "(power+toughness)-cmc>0", "id": "arith_sub_paren_minus_attr_spaces"},
    # Arithmetic subtraction with a paren group on the right (e.g. attr-(expr)>value)
    {"query": "power-(cmc-1)>2", "expected": "power-(cmc-1)>2", "id": "arith_sub_attr_minus_paren"},
    {"query": "power - (cmc - 1) > 2", "expected": "power-(cmc-1)>2", "id": "arith_sub_attr_minus_paren_spaces"},
    {"query": "(power+1)-(cmc-1)>0", "expected": "(power+1)-(cmc-1)>0", "id": "arith_sub_paren_minus_paren"},
    {"query": "(power + 1) - (cmc - 1) > 0", "expected": "(power+1)-(cmc-1)>0", "id": "arith_sub_paren_minus_paren_spaces"},
    # Arithmetic subtraction on the RHS of a comparison: must NOT get AND (regression guard)
    {"query": "power>cmc-1", "expected": "power>cmc-1", "id": "cmp_rhs_arith_sub"},
    # Comparison LHS, minus, then a paren group whose comparison operator is nested one level
    # deep (#903 cause A): the group is a filter to negate, not an arithmetic term, even though
    # the ':'/'=' is invisible to a scan that only looks at depth 0.
    {"query": "cmc>1 -(t:elf)", "expected": "cmc>1 AND -(t:elf)", "id": "cmp_then_group_with_nested_comparison"},
    {
        "query": "pow=3 -(name:force or type:elf)",
        "expected": "pow=3 AND -(name:force OR type:elf)",
        "id": "cmp_then_group_with_nested_comparison_or",
    },
    {
        "query": "year:2019 -(oracle:exile or type:enchantment)",
        "expected": "year:2019 AND -(oracle:exile OR type:enchantment)",
        "id": "cmp_then_group_with_nested_comparison_year_lhs",
    },
    {"query": "power > cmc - 1", "expected": "power>cmc-1", "id": "cmp_rhs_arith_sub_spaces"},
    {"query": "toughness>=power-cmc", "expected": "toughness>=power-cmc", "id": "cmp_rhs_arith_sub_attrs"},
    {"query": "toughness >= power - cmc", "expected": "toughness>=power-cmc", "id": "cmp_rhs_arith_sub_attrs_spaces"},
    # Comparison with negation on right-hand side: power > -cmc+5 must NOT get AND
    {"query": "power>-cmc+5", "expected": "power>-cmc+5", "id": "cmp_rhs_negation"},
    {"query": "power > -cmc + 5", "expected": "power>-cmc+5", "id": "cmp_rhs_negation_spaces"},
    # Comparison then an expression starting with '-': must insert AND (not treat as arithmetic)
    {"query": "Power>2 -1+CMC<2", "expected": "Power>2 AND -1+CMC<2", "id": "cmp_then_arith_leading_minus"},
    {"query": "power>2 -cmc>0", "expected": "power>2 AND -cmc>0", "id": "cmp_then_neg_numeric_attr"},
    {"query": "power>2 -toughness>0", "expected": "power>2 AND -toughness>0", "id": "cmp_then_neg_toughness"},
    {"query": "power>2 -(cmc-1)>0", "expected": "power>2 AND -(cmc-1)>0", "id": "cmp_then_neg_paren"},
    {"query": "power>2 cmc<3", "expected": "power>2 AND cmc<3", "id": "two_comparisons_and"},
    # Negative literal as a comparison value (#891): the '-' is a sign, so no AND is inserted
    {"query": "power>-1", "expected": "power>-1", "id": "cmp_negative_literal"},
    {"query": "power > -1", "expected": "power>-1", "id": "cmp_negative_literal_spaces"},
    {"query": "power>-1.5", "expected": "power>-1.5", "id": "cmp_negative_float_literal"},
    {"query": "t:creature power>-1", "expected": "t:creature AND power>-1", "id": "attr_then_cmp_negative_literal"},
    {"query": "power>-1 t:creature", "expected": "power>-1 AND t:creature", "id": "cmp_negative_literal_then_attr"},
    {"query": "power>-1+2", "expected": "power>-1+2", "id": "cmp_negative_literal_arith_tail"},
    # Arithmetic within comparison (not after comparison RHS): must not insert AND
    {"query": "power*2 - 1 > 0", "expected": "power*2-1>0", "id": "arith_mul_sub_lit"},
    # Multi-term arithmetic chains (compact / no spaces): tokenizer absorbs as single tokens
    {
        "query": "power-cmc-1-toughness>loyalty-cmc-1",
        "expected": "power-cmc-1-toughness>loyalty-cmc-1",
        "id": "deep_arith_chain_compact",
    },
    # Two consecutive arithmetic comparisons separated by space: AND between them
    {"query": "power-cmc>1 toughness-loyalty>0", "expected": "power-cmc>1 AND toughness-loyalty>0", "id": "two_arith_comparisons"},
    {"query": "power-1>3 cmc-1<2", "expected": "power-1>3 AND cmc-1<2", "id": "two_arith_cmp_sub_lit"},
    # a-b-c-d-e>f-g-h-i -j-k+l>1+2+3 style (with numeric names, space before - signals AND)
    {
        "query": "power-cmc-1-toughness>loyalty-cmc-1 -power+toughness>1+2+3",
        "expected": "power-cmc-1-toughness>loyalty-cmc-1 AND -power+toughness>1+2+3",
        "id": "deep_arith_chain_then_arith_expr",
    },
    # Negation with non-numeric attribute on right: must still insert AND
    {"query": "power -type:creature", "expected": "power AND -type:creature", "id": "arith_not_text_attr"},
    # Leading arithmetic expression starting with '-': no implicit AND
    {"query": "-cmc+5>1", "expected": "-cmc+5>1", "id": "leading_arith_minus_cmc"},
    {"query": "-power>0", "expected": "-power>0", "id": "leading_arith_minus_power"},
    # Word then arithmetic expression starting with '-': implicit AND between word and expression
    {"query": "fire -cmc+5>1", "expected": "fire AND -cmc+5>1", "id": "word_then_arith_leading_minus"},
    {"query": "flying -cmc+5>1", "expected": "flying AND -cmc+5>1", "id": "word_then_arith_leading_minus_flying"},
    # Leading negation and multiple negations
    {"query": "-t:creature", "expected": "-t:creature", "id": "leading_negation"},
    {"query": "a -b -c", "expected": "a AND -b AND -c", "id": "multiple_negations"},
    # Single item in parens then word
    {"query": "(a) b", "expected": "(a) AND b", "id": "single_in_parens_then_word"},
    # Hyphenated words stay one token
    {"query": "some-word", "expected": "some-word", "id": "hyphenated_one"},
    {"query": "some-word other", "expected": "some-word AND other", "id": "hyphenated_and_word"},
    {"query": "a well-known card", "expected": "a AND well-known AND card", "id": "hyphenated_phrase"},
    # Multi-hyphen and card-like terms (from parser hyphenated-word tests)
    {"query": "old-growth-troll", "expected": "old-growth-troll", "id": "multi_hyphen_word"},
    {"query": "dual-land", "expected": "dual-land", "id": "dual_land_word"},
    {"query": "a-b-c", "expected": "a-b-c", "id": "multi_hyphen_a_b_c"},
    # A hyphenated word that OPENS with a numeric alias is still one name word: the hyphen has no
    # numeric term after it, so it is not arithmetic (the hand parser returned the bare attribute
    # and failed on the dangling `-`). api.scryfall.com 2026-10-04: `power-sink` is Power Sink.
    {"query": "power-sink", "expected": "power-sink", "id": "hyphenated_numeric_alias"},
    {"query": "pow-sink other", "expected": "pow-sink AND other", "id": "hyphenated_numeric_alias_and_word"},
    {"query": "power-word-kill", "expected": "power-word-kill", "id": "multi_hyphen_numeric_alias"},
    {"query": "cn-a", "expected": "cn-a", "id": "hyphenated_dual_class_alias"},
    {"query": "usd-a t:creature", "expected": "usd-a AND t:creature", "id": "hyphenated_price_alias_and_attr"},
    # A run of hyphens glues what follows it the way one hyphen does. pyparsing's word pattern takes
    # any run of hyphens between two word characters; the hand parser stopped at the second one and
    # failed the query. api.scryfall.com 2026-10-04: `fire--ice` and `fire---ice` are Fire // Ice,
    # `power--sink` is Power Sink, `usd--a` is `usd-a`'s 4.
    {"query": "some--word", "expected": "some--word", "id": "double_hyphen_word"},
    {"query": "fire--ice", "expected": "fire--ice", "id": "double_hyphen_card_like"},
    {"query": "fire---ice other", "expected": "fire---ice AND other", "id": "triple_hyphen_and_word"},
    {"query": "old-growth--troll", "expected": "old-growth--troll", "id": "single_then_double_hyphen"},
    {"query": "power--sink", "expected": "power--sink", "id": "double_hyphen_numeric_alias"},
    {"query": "cmc--1", "expected": "cmc--1", "id": "double_hyphen_numeric_alias_number"},
    {"query": "-fire--ice t:instant", "expected": "-fire--ice AND t:instant", "id": "negated_double_hyphen_and_attr"},
    # Attribute value with hyphen (otag, is, oracle_tags, name)
    {"query": "name:Jace-the-mind", "expected": "name:Jace-the-mind", "id": "attr_value_hyphenated"},
    {"query": "name:test-word", "expected": "name:test-word", "id": "name_hyphenated_value"},
    {"query": "otag:dual-land", "expected": "otag:dual-land", "id": "otag_dual_land"},
    {"query": "otag:40k-model", "expected": "otag:40k-model", "id": "otag_40k_model"},
    {
        "query": "otag:cycle-shm-common-hybrid-1-drop",
        "expected": "otag:cycle-shm-common-hybrid-1-drop",
        "id": "otag_complex_hyphenated",
    },
    {"query": "oracle_tags:dual-land", "expected": "oracle_tags:dual-land", "id": "oracle_tags_dual_land"},
    {"query": "is:modal-dfc", "expected": "is:modal-dfc", "id": "is_modal_dfc"},
    # Hyphenated attr pairs with AND between
    {"query": "otag:dual-land cmc=3", "expected": "otag:dual-land AND cmc=3", "id": "otag_dual_land_and_cmc"},
    {"query": "otag:dual-land is:modal-dfc", "expected": "otag:dual-land AND is:modal-dfc", "id": "otag_dual_land_and_is_modal"},
    # Numerics
    {"query": "cmc:3.5", "expected": "cmc:3.5", "id": "numeric_float"},
    {"query": "1 2 3", "expected": "1 AND 2 AND 3", "id": "numeric_sequence"},
    # Mana symbols / curly (including complex symbols with slash)
    {"query": "c:{w}{u}", "expected": "c:{w}{u}", "id": "mana_curly"},
    {"query": "c:{W/U}", "expected": "c:{W/U}", "id": "mana_complex_slash"},
    {"query": "c:{1}{G} c:{2}{G}", "expected": "c:{1}{G} AND c:{2}{G}", "id": "mana_two_pairs"},
    # Mixed mana notation (digit + curly, letter + curly — no AND inside value)
    {"query": "m:2{R}{G}", "expected": "m:2{R}{G}", "id": "mana_mixed_2RG"},
    {"query": "mana=1{G}", "expected": "mana=1{G}", "id": "mana_eq_1G"},
    {"query": "mana=W{U/R}", "expected": "mana=W{U/R}", "id": "mana_eq_WUR"},
    # Date/year (numeric-looking values)
    {"query": "date:2025", "expected": "date:2025", "id": "date_value"},
    {"query": "year:2024", "expected": "year:2024", "id": "year_value"},
    # Dots in attribute values (e.g. sentence-ending period in oracle text search)
    {"query": "o:token.", "expected": "o:token.", "id": "oracle_value_trailing_dot"},
    {"query": "o:token. -o:counter", "expected": "o:token. AND -o:counter", "id": "oracle_value_trailing_dot_with_negation"},
    # Whitespace normalization (multiple spaces between tokens)
    {"query": "a   b", "expected": "a AND b", "id": "multiple_spaces"},
    {"query": "  a  b  ", "expected": "a AND b", "id": "leading_trailing_space"},
    # Empty and single-space (edge cases)
    {"query": "", "expected": "", "id": "empty"},
    {"query": "   ", "expected": "", "id": "only_spaces"},
    # Bare (unquoted) accented words — #649
    {"query": "Éowyn", "expected": "Éowyn", "id": "bare_accented_word"},
    {"query": "name:Éowyn", "expected": "name:Éowyn", "id": "attr_bare_accented_value"},
    {"query": "name:Éowyn type:creature", "expected": "name:Éowyn AND type:creature", "id": "bare_accented_value_with_attr"},
    {"query": "Éowyn Dúnedain", "expected": "Éowyn AND Dúnedain", "id": "two_bare_accented_words"},
    # A slash no term has taken is nothing, whatever its spacing: `fire // ice` is `fire ice`
    {"query": "fire // ice", "expected": "fire AND ice", "id": "stray_double_slash_between_words"},
    {"query": "fire / ice", "expected": "fire AND ice", "id": "stray_slash_between_words"},
    {"query": "fire /ice", "expected": "fire AND ice", "id": "stray_slash_before_word"},
    {"query": "fire/ ice", "expected": "fire AND ice", "id": "stray_slash_after_word"},
    {"query": "fire/ice", "expected": "fire AND ice", "id": "slash_ends_a_bare_word"},
    {"query": "fire//ice", "expected": "fire AND ice", "id": "double_slash_ends_a_bare_word"},
    {"query": "power/sink", "expected": "power AND sink", "id": "slash_ends_a_numeric_alias_word"},
    {"query": "(fire // ice)", "expected": "(fire AND ice)", "id": "stray_slash_in_group"},
    {"query": "( fire /)", "expected": "(fire)", "id": "stray_slash_closing_group"},
    {"query": "-fire // ice", "expected": "-fire AND ice", "id": "stray_slash_after_negated_word"},
    {"query": "fire/-ice", "expected": "fire AND -ice", "id": "stray_slash_before_negation"},
    {"query": "fire or // ice", "expected": "fire OR ice", "id": "stray_slash_after_or"},
    {"query": "fire / or ice", "expected": "fire OR ice", "id": "stray_slash_before_or"},
    {"query": "//fire", "expected": "fire", "id": "leading_stray_slashes"},
    {"query": "fire //", "expected": "fire", "id": "trailing_stray_slashes"},
    {"query": "/fire/", "expected": "fire", "id": "stray_slashes_around_word"},
    {"query": "t:goblin // fire", "expected": "t:goblin AND fire", "id": "stray_slash_after_attr"},
    {"query": "t:goblin /", "expected": "t:goblin", "id": "trailing_stray_slash_after_attr"},
    {"query": 'o:"fire" /', "expected": 'o:"fire"', "id": "trailing_stray_slash_after_quoted_value"},
    {"query": "name:fire / ice", "expected": "name:fire AND ice", "id": "spaced_slash_after_text_value_is_stray"},
    {"query": "o:/fire/ // ice", "expected": "o:/fire/ AND ice", "id": "stray_slash_after_regex"},
    {"query": "cmc>=3 /", "expected": "cmc>=3", "id": "trailing_stray_slash_after_number"},
    {"query": "cmc>=3/", "expected": "cmc>=3", "id": "glued_trailing_slash_after_number"},
    {"query": "pow>=2/ fire", "expected": "pow>=2 AND fire", "id": "slash_with_no_numeric_term_behind_it"},
    {"query": "pow>=2/-power", "expected": "pow>=2 AND -power", "id": "stray_slash_is_not_subtraction"},
    {"query": "!fire // ice", "expected": "!fire AND ice", "id": "stray_slash_after_exact_name"},
    {"query": "power/2>1 // fire", "expected": "power/2>1 AND fire", "id": "division_then_stray_slash"},
    # A slash glued inside or behind a text value or an exact name is a character of it
    {"query": "o:1/1", "expected": "o:1/1", "id": "slash_in_text_value"},
    {"query": "o:fire/ice", "expected": "o:fire/ice", "id": "slash_between_value_words"},
    {"query": "o:fire/ ice", "expected": "o:fire/ AND ice", "id": "slash_behind_text_value"},
    {"query": "o:a/b-c", "expected": "o:a/b-c", "id": "slash_then_hyphen_in_text_value"},
    {"query": "o:a-b/c", "expected": "o:a-b/c", "id": "hyphen_then_slash_in_text_value"},
    {"query": "name:colossus//dark", "expected": "name:colossus//dark", "id": "double_slash_in_text_value"},
    {"query": "o:1 / 2", "expected": "o:1 AND 2", "id": "spaced_slash_after_text_number_is_not_division"},
    {"query": "!fire//ice", "expected": "!fire//ice", "id": "slash_in_exact_name"},
    {"query": "!fire/ ice", "expected": "!fire/ AND ice", "id": "slash_behind_exact_name"},
]
