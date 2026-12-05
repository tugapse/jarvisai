"""Fixers of ai.modules.knowledge.json_repair (ported from the json_repair.py tool's own tests)."""
import json
import unittest

import ai.modules.knowledge.json_repair as jr

BS = "\\"  # a single backslash, to keep the test inputs readable


class TestFixEscapes(unittest.TestCase):
    def fix_and_load(self, text):
        out = jr.fix_escapes(text)
        return json.loads(out)

    # --- valid input is never changed -------------------------------------

    def test_valid_json_is_unchanged(self):
        samples = [
            '{}',
            '[]',
            '{"a": 1, "b": [true, false, null], "c": {"d": "e"}}',
            '{"t": "' + BS + 'n' + BS + 't' + BS + 'r' + BS + 'b' + BS + 'f' + BS + '/' + BS + BS + BS + '""}',
            '{"u": "' + BS + 'u00e9' + BS + 'u0041' + BS + 'uABCD"}',
            '{"pt": "ação, coração, é"}',
            '  {\n  "spaced" : "value"\n}\n',
        ]
        for s in samples:
            with self.subTest(s=s):
                json.loads(s)  # sanity: sample is valid
                self.assertEqual(jr.fix_escapes(s), s)

    # --- invalid escapes ---------------------------------------------------

    def test_invalid_escape_keeps_backslash_literally(self):
        s = '{"k": "Foo' + BS + 'Bar' + BS + 'Baz"}'
        self.assertEqual(self.fix_and_load(s), {"k": "Foo" + BS + "Bar" + BS + "Baz"})

    def test_leading_invalid_escape(self):
        s = '{"k": "' + BS + 'Type|null"}'
        self.assertEqual(self.fix_and_load(s), {"k": BS + "Type|null"})

    def test_all_uppercase_letters_and_digits_are_treated_as_invalid(self):
        for ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 .-_":
            with self.subTest(ch=ch):
                s = '{"k": "a' + BS + ch + 'b"}'
                self.assertEqual(self.fix_and_load(s), {"k": "a" + BS + ch + "b"})

    def test_dollar_and_single_quote_lose_the_backslash(self):
        s = '{"k": "f(' + BS + '$a, ' + BS + "'x" + BS + "')" + '"}'
        self.assertEqual(self.fix_and_load(s), {"k": "f($a, 'x')"})

    def test_u_without_four_hex_digits_is_literal(self):
        for tail in ["Users", "12G4", "abc", ""]:
            with self.subTest(tail=tail):
                s = '{"k": "x' + BS + 'u' + tail + '"}'
                self.assertEqual(self.fix_and_load(s), {"k": "x" + BS + "u" + tail})

    def test_u_with_hex_is_kept_as_escape(self):
        s = '{"k": "' + BS + 'u00e9 ' + BS + 'Z"}'
        self.assertEqual(self.fix_and_load(s), {"k": "é " + BS + "Z"})

    def test_escaped_quote_does_not_end_the_string(self):
        s = '{"k": "say ' + BS + '"hi' + BS + '" ' + BS + 'X"}'
        self.assertEqual(self.fix_and_load(s), {"k": 'say "hi" ' + BS + "X"})

    def test_escaped_backslash_before_letter_is_valid(self):
        # "\\A" is already valid (literal backslash + A) and must not be touched
        s = '{"k": "' + BS + BS + 'A"}'
        self.assertEqual(jr.fix_escapes(s), s)

    def test_keys_are_repaired_too(self):
        s = '{"Name' + BS + 'Space": 1}'
        self.assertEqual(self.fix_and_load(s), {"Name" + BS + "Space": 1})

    def test_mixed_valid_and_invalid_escapes(self):
        s = '{"k": "a' + BS + 'nb' + BS + 'Qc' + BS + '"d' + BS + '$e"}'
        self.assertEqual(self.fix_and_load(s), {"k": 'a\nb' + BS + 'Qc"d$e'})

    def test_backslash_outside_strings_is_untouched(self):
        s = '{"a": 1} ' + BS + 'X'
        self.assertEqual(jr.fix_escapes(s), s)

    def test_trailing_backslash_at_end_of_input_does_not_crash(self):
        s = '{"k": "abc' + BS
        out = jr.fix_escapes(s)
        self.assertTrue(out.startswith('{"k": "abc'))

    def test_other_errors_are_preserved(self):
        # escapes fixer must not try to fix unrelated problems
        s = '{"a": "x' + BS + 'Y" "b": 2}'
        out = jr.fix_escapes(s)
        self.assertEqual(out, '{"a": "x' + BS + BS + 'Y" "b": 2}')
        self.assertIsNotNone(jr.parse_error(out))

    def test_is_idempotent(self):
        samples = [
            '{"k": "A' + BS + 'B ' + BS + '$c ' + BS + 'u12 ' + BS + 'n"}',
            '["' + BS + 'X", "' + BS + BS + 'Y", "' + BS + "'" + '"]',
        ]
        for s in samples:
            with self.subTest(s=s):
                once = jr.fix_escapes(s)
                self.assertEqual(jr.fix_escapes(once), once)

    def test_multiline_document(self):
        s = '{\n  "a": [\n    "X' + BS + 'Y",\n    "Z"\n  ],\n  "b": "' + BS + 'Q"\n}\n'
        self.assertEqual(self.fix_and_load(s), {"a": ["X" + BS + "Y", "Z"], "b": BS + "Q"})


# ==========================================================================
# FIXER: brackets
# ==========================================================================


class TestFixBrackets(unittest.TestCase):
    def fix_and_load(self, text):
        return json.loads(jr.fix_brackets(text))

    def test_valid_json_is_unchanged(self):
        samples = [
            '{}', '[]', '[[[]]]', '{"a": {"b": {"c": []}}}',
            '[{"a": [1, {"b": 2}]}, [], {}]',
            '{"s": "}]{[ inside string"}',
            '{\n  "a": [\n    1\n  ]\n}\n',
        ]
        for s in samples:
            with self.subTest(s=s):
                self.assertEqual(jr.fix_brackets(s), s)

    def test_extra_closing_brace_inside_array(self):
        s = '{"a": [{"x": 1}\n}\n], "b": 2}'
        self.assertEqual(self.fix_and_load(s), {"a": [{"x": 1}], "b": 2})

    def test_extra_closing_bracket(self):
        s = '{"a": [{"x": 1}\n]\n], "b": 2}'
        self.assertEqual(self.fix_and_load(s), {"a": [{"x": 1}], "b": 2})

    def test_extra_closers_at_root(self):
        for s in ['{"a": 1}}', '{"a": 1}]', '[1]]', '[1]}}]']:
            with self.subTest(s=s):
                self.assertIsNone(jr.parse_error(jr.fix_brackets(s)))

    def test_leading_closer_is_dropped(self):
        self.assertEqual(self.fix_and_load('}{"a": 1}'), {"a": 1})

    def test_missing_closing_brace_before_outer_closer(self):
        s = '{"a": [{"x": 1}, {"y": 2\n], "b": 3}'
        self.assertEqual(self.fix_and_load(s), {"a": [{"x": 1}, {"y": 2}], "b": 3})

    def test_missing_closing_bracket_before_outer_closer(self):
        s = '{"a": {"list": [1, 2\n}, "b": 3}'
        self.assertEqual(self.fix_and_load(s), {"a": {"list": [1, 2]}, "b": 3})

    def test_missing_several_closers(self):
        s = '{"a": [{"b": {"x": 1\n], "c": 3}'
        self.assertEqual(self.fix_and_load(s), {"a": [{"b": {"x": 1}}], "c": 3})

    def test_ambiguous_closer_that_matches_the_top_is_kept(self):
        # "]" matches the innermost "[", so it is accepted as is; the missing
        # closers are only added at the end. Valid, even if not what was meant.
        s = '{"a": [{"b": [1, 2\n], "c": 3}'
        self.assertEqual(self.fix_and_load(s), {"a": [{"b": [1, 2], "c": 3}]})

    def test_wrong_closer_brace_used_for_bracket(self):
        s = '{"g": {"e": [{"a": 1}\n}\n}, "m": {}}'
        self.assertEqual(self.fix_and_load(s), {"g": {"e": [{"a": 1}]}, "m": {}})

    def test_wrong_closer_bracket_used_for_brace(self):
        s = '{"g": {"n": [{"a": 1}]\n], "m": {}}'
        self.assertEqual(self.fix_and_load(s), {"g": {"n": [{"a": 1}]}, "m": {}})

    def test_wrong_closer_without_matching_opener_is_replaced(self):
        # "]" with no "[" open at all, but the object needs closing
        s = '{"a": {"b": 1]}'
        self.assertEqual(self.fix_and_load(s), {"a": {"b": 1}})

    def test_root_closed_too_early_is_continued(self):
        s = '{"a": [1]\n},\n"b": 2\n}'
        self.assertEqual(self.fix_and_load(s), {"a": [1], "b": 2})

    def test_root_array_closed_too_early_is_continued(self):
        s = '[1, 2], 3]'
        self.assertEqual(self.fix_and_load(s), [1, 2, 3])

    def test_root_followed_by_other_content_is_kept(self):
        # Only a "," after the root means the root went on
        for s in ['{"a": 1}\n{"b": 2}', '{"a": 1}  ', '{"a": 1}\n']:
            with self.subTest(s=s):
                self.assertEqual(jr.fix_brackets(s), s)

    def test_array_in_object_closed_too_early_is_continued(self):
        s = '{"a": [{"x": 1}\n],\n{"y": 2}\n], "b": 3}'
        self.assertEqual(self.fix_and_load(s), {"a": [{"x": 1}, {"y": 2}], "b": 3})

    def test_array_closed_too_early_followed_by_array(self):
        s = '{"a": [[1]\n], [2]\n]}'
        self.assertEqual(self.fix_and_load(s), {"a": [[1], [2]]})

    def test_array_followed_by_key_is_kept(self):
        s = '{"a": [1], "b": {"c": 2}}'
        self.assertEqual(jr.fix_brackets(s), s)

    def test_array_inside_array_followed_by_object_is_kept(self):
        # Inside an array, "], {" is fine: the parent array takes values
        s = '[[1], {"a": 2}]'
        self.assertEqual(jr.fix_brackets(s), s)

    def test_truncated_text_gets_blocks_closed(self):
        s = '{"a": [1, {"b": [2'
        self.assertEqual(self.fix_and_load(s), {"a": [1, {"b": [2]}]})

    def test_truncated_text_with_trailing_whitespace(self):
        out = jr.fix_brackets('{"a": [1\n\n  ')
        self.assertEqual(json.loads(out), {"a": [1]})

    def test_brackets_inside_strings_are_ignored(self):
        s = '{"re": "[^}]+{", "x": [1]]}'
        self.assertEqual(self.fix_and_load(s), {"re": "[^}]+{", "x": [1]})

    def test_escaped_quote_inside_string(self):
        s = '{"s": "a \\" ] }", "x": [1]]}'
        self.assertEqual(self.fix_and_load(s), {"s": 'a " ] }', "x": [1]})

    def test_unterminated_string_is_left_untouched(self):
        s = '{"a": [1], "b": "never closed ]'
        self.assertEqual(jr.fix_brackets(s), s)

    def test_whitespace_and_content_are_preserved(self):
        s = '{\n  "a": [\n    1\n  ]\n  ]\n}\n'
        self.assertEqual(jr.fix_brackets(s), '{\n  "a": [\n    1\n  ]\n  \n}\n')

    def test_other_errors_are_preserved(self):
        s = '{"a": 1 "b": [2]]}'
        out = jr.fix_brackets(s)
        self.assertEqual(out, '{"a": 1 "b": [2]}')
        self.assertIn("Expecting ',' delimiter", jr.parse_error(out))

    def test_is_idempotent(self):
        samples = ['{"a": [{"x": 1}\n}\n]}', '{"a": [{"y": 2\n]}', '[[1', '{"a": 1}}]']
        for s in samples:
            with self.subTest(s=s):
                once = jr.fix_brackets(s)
                self.assertEqual(jr.fix_brackets(once), once)

    def test_scan_cost(self):
        self.assertEqual(jr._scan_cost("]}", 0, ["{", "["]), 0)
        self.assertEqual(jr._scan_cost("}]", 0, ["{", "["]), 2)  # 1 mismatch + "{" left open
        self.assertEqual(jr._scan_cost('"]}"', 0, []), 0)        # inside a string
        self.assertEqual(jr._scan_cost("", 0, ["{"]), 1)


# ==========================================================================
# FIXER: comments
# ==========================================================================


class TestFixComments(unittest.TestCase):
    def fix_and_load(self, text):
        return json.loads(jr.fix_comments(text))

    def test_valid_json_is_unchanged(self):
        samples = [
            '{}', '{"a": [1, 2], "b": {"c": null}}',
            '{"url": "http://x.com//a//b"}',
            '{"c": "/* not */ // not"}',
            '{"q": "' + BS + '"//' + BS + '""}',
            '{\n  "a": 1\n}\n',
        ]
        for s in samples:
            with self.subTest(s=s):
                self.assertEqual(jr.fix_comments(s), s)

    def test_comment_on_own_line_removes_the_whole_line(self):
        s = '{\n  "a": 1\n  // note\n}\n'
        self.assertEqual(jr.fix_comments(s), '{\n  "a": 1\n}\n')

    def test_trailing_comment_keeps_the_value_and_newline(self):
        s = '{\n  "a": 1, // first\n  "b": 2\n}'
        self.assertEqual(jr.fix_comments(s), '{\n  "a": 1,\n  "b": 2\n}')

    def test_comment_at_end_of_text_without_newline(self):
        self.assertEqual(jr.fix_comments('{"a": 1} // end'), '{"a": 1}')

    def test_comment_on_first_line(self):
        self.assertEqual(jr.fix_comments('// header\n{"a": 1}'), '{"a": 1}')

    def test_consecutive_comment_lines(self):
        s = '[\n  1\n  // one\n  // two\n]'
        self.assertEqual(jr.fix_comments(s), '[\n  1\n]')

    def test_block_comment_inline(self):
        self.assertEqual(self.fix_and_load('{"a": /* x */ 1}'), {"a": 1})

    def test_block_comment_multiline_on_own_lines(self):
        s = '{\n  /* a\n     b */\n  "a": 1\n}'
        self.assertEqual(jr.fix_comments(s), '{\n  "a": 1\n}')

    def test_unterminated_block_comment_is_left_untouched(self):
        s = '{"a": 1 /* never closed'
        self.assertEqual(jr.fix_comments(s), s)

    def test_comment_with_quotes_and_backslashes(self):
        s = '{\n  "a": [1]\n  // Foo' + BS + "Bar 'x' and a \"quote\n}"
        self.assertEqual(self.fix_and_load(s), {"a": [1]})

    def test_single_slash_is_not_a_comment(self):
        s = '{"a": 1 / 2}'
        self.assertEqual(jr.fix_comments(s), s)

    def test_crlf_line_endings(self):
        s = '{\r\n  "a": 1\r\n  // note\r\n}'
        self.assertEqual(self.fix_and_load(s), {"a": 1})

    def test_other_errors_are_preserved(self):
        out = jr.fix_comments('{"a": 1 // c\n "b": 2}')
        self.assertIn("Expecting ',' delimiter", jr.parse_error(out))

    def test_is_idempotent(self):
        for s in ['{\n "a": 1 // x\n}', '/* a */ [1, /* b */ 2] // c']:
            with self.subTest(s=s):
                once = jr.fix_comments(s)
                self.assertEqual(jr.fix_comments(once), once)


# ==========================================================================
# FIXER: commas
# ==========================================================================


class TestFixCommas(unittest.TestCase):
    def fix_and_load(self, text):
        return json.loads(jr.fix_commas(text))

    def test_valid_json_is_unchanged(self):
        samples = [
            '{}', '[]', '[1]', '"x"', '42', 'true',
            '{"a": 1, "b": [1, 2, {"c": "d"}], "e": {"f": null}}',
            '[\n  {"a": 1},\n  {"b": 2}\n]\n',
            '{"s": "a } { [ ] , : b"}',
            '{"q": "x' + BS + '"y"}',
        ]
        for s in samples:
            with self.subTest(s=s):
                self.assertEqual(jr.fix_commas(s), s)

    def test_between_objects_in_array_keeps_layout(self):
        s = '[\n  {"a": 1}\n  {"b": 2}\n]'
        self.assertEqual(jr.fix_commas(s), '[\n  {"a": 1},\n  {"b": 2}\n]')

    def test_between_properties(self):
        s = '{\n  "a": "x"\n  "b": "y"\n}'
        self.assertEqual(jr.fix_commas(s), '{\n  "a": "x",\n  "b": "y"\n}')

    def test_after_every_value_type_in_object(self):
        for v in ['"s"', '1', '-2.5e3', 'true', 'false', 'null', '[1]', '{"k": 1}']:
            with self.subTest(v=v):
                s = '{"a": ' + v + ' "b": 0}'
                self.assertEqual(self.fix_and_load(s), {"a": json.loads(v), "b": 0})

    def test_between_every_value_type_in_array(self):
        s = '["a" 1 -2 3.5 true false null [] {} [1 2]]'
        self.assertEqual(self.fix_and_load(s),
                         ["a", 1, -2, 3.5, True, False, None, [], {}, [1, 2]])

    def test_nested_containers(self):
        s = '{"a": [{"x": 1} {"y": 2}] "b": {"c": [1 2] "d": 3}}'
        self.assertEqual(self.fix_and_load(s),
                         {"a": [{"x": 1}, {"y": 2}], "b": {"c": [1, 2], "d": 3}})

    def test_several_missing_in_a_row(self):
        self.assertEqual(self.fix_and_load('[1\n2\n3\n4]'), [1, 2, 3, 4])

    def test_existing_commas_are_not_duplicated(self):
        s = '[{"a": 1}, {"b": 2}\n{"c": 3}]'
        self.assertEqual(jr.fix_commas(s), '[{"a": 1}, {"b": 2},\n{"c": 3}]')

    def test_glued_strings_are_not_touched(self):
        # An unescaped quote ("f($a = "")") looks like two glued strings
        for s in ['{"sig": "f($a = "")", "n": 1}', '["a""b"]']:
            with self.subTest(s=s):
                self.assertEqual(jr.fix_commas(s), s)

    def test_value_without_key_in_object_is_not_touched(self):
        # Only a string can start the next property; anything else is left
        s = '{"a": 1 2}'
        self.assertEqual(jr.fix_commas(s), s)

    def test_key_followed_by_string_is_not_touched(self):
        # "a" "b" where a colon is missing is not a comma problem
        s = '{"a" "b"}'
        self.assertEqual(jr.fix_commas(s), s)

    def test_unterminated_string_is_left_untouched(self):
        s = '[{"a": 1} {"b": "never'
        self.assertEqual(jr.fix_commas(s), '[{"a": 1}, {"b": "never')

    def test_other_errors_are_preserved(self):
        out = jr.fix_commas('{"a": 1,}')
        self.assertEqual(out, '{"a": 1,}')
        self.assertIsNotNone(jr.parse_error(out))

    def test_is_idempotent(self):
        for s in ['[1 2 {"a": 1} {"b": 2}]', '{"a": 1\n"b": [1 2]\n"c": 3}']:
            with self.subTest(s=s):
                once = jr.fix_commas(s)
                self.assertEqual(jr.fix_commas(once), once)


# ==========================================================================
# FIXER: flatten
# ==========================================================================


class TestFixFlatten(unittest.TestCase):
    def fix_and_load(self, text):
        return json.loads(jr.fix_flatten(text))

    def test_valid_json_is_unchanged(self):
        samples = [
            '{}', '[]', '{"a": {"b": 1}}', '{"a": "x", "b": {"c": 2}}',
            '[{"id": "x", "o": {}}]',
            '{"t": "a' + BS + '": {", "u": "k: v: {"}',
            '{\n  "a": {\n    "b": [1, {"c": 3}]\n  }\n}\n',
        ]
        for s in samples:
            with self.subTest(s=s):
                self.assertEqual(jr.fix_flatten(s), s)

    def test_basic(self):
        s = '{"id": "x": {"a": 1, "b": 2}}'
        self.assertEqual(self.fix_and_load(s), {"id": "x", "a": 1, "b": 2})

    def test_layout_has_no_leftover_empty_lines(self):
        s = '{\n  "id": "x": {\n    "a": 1\n  }\n}'
        self.assertEqual(jr.fix_flatten(s), '{\n  "id": "x",\n    "a": 1\n}')

    def test_followed_by_more_properties(self):
        s = '{"id": "x": {"a": 1}, "b": 2}'
        self.assertEqual(self.fix_and_load(s), {"id": "x", "a": 1, "b": 2})

    def test_preceded_by_other_properties(self):
        s = '{"z": 0, "id": "x": {"a": 1}}'
        self.assertEqual(self.fix_and_load(s), {"z": 0, "id": "x", "a": 1})

    def test_empty_object(self):
        for s in ['{"id": "x": {}}', '{"id": "x": {}, "b": 2}', '{"id": "x": { }}']:
            with self.subTest(s=s):
                self.assertIsNone(jr.parse_error(jr.fix_flatten(s)))

    def test_inner_trailing_comma(self):
        self.assertEqual(self.fix_and_load('{"id": "x": {"a": 1,}}'), {"id": "x", "a": 1})

    def test_nested_values_inside_are_kept(self):
        s = '{"id": "x": {"m": {"k": [1, {"d": 2}]}, "n": [3]}}'
        self.assertEqual(self.fix_and_load(s),
                         {"id": "x", "m": {"k": [1, {"d": 2}]}, "n": [3]})

    def test_several_in_an_array(self):
        s = '[{"id": "a": {"l": 1}}, {"id": "b": {"l": 2}}]'
        self.assertEqual(self.fix_and_load(s), [{"id": "a", "l": 1}, {"id": "b", "l": 2}])

    def test_inside_flattened_object_again(self):
        s = '{"id": "x": {"sub": "y": {"a": 1}}}'
        self.assertEqual(self.fix_and_load(s), {"id": "x", "sub": "y", "a": 1})

    def test_not_applied_inside_arrays(self):
        s = '["x": {"a": 1}]'
        self.assertEqual(jr.fix_flatten(s), s)

    def test_other_shapes_are_left_alone(self):
        for s in ['{"k": "v": "w"}', '{"k": "v": [1]}', '{"k": 1: {"a": 1}}']:
            with self.subTest(s=s):
                self.assertEqual(jr.fix_flatten(s), s)

    def test_unterminated_string_is_left_untouched(self):
        s = '{"id": "x": {"a": "never'
        self.assertEqual(jr.fix_flatten(s), '{"id": "x","a": "never')

    def test_is_idempotent(self):
        for s in ['{"id": "x": {"a": 1}}', '[{"id": "a": {}}, {"id": "b": {"c": {"d": 1}}}]']:
            with self.subTest(s=s):
                once = jr.fix_flatten(s)
                self.assertEqual(jr.fix_flatten(once), once)


class TestTokens(unittest.TestCase):
    def test_kinds(self):
        toks = list(jr._tokens('{"a": [1, true]}  '))
        self.assertEqual(toks, [
            ("open", "{"), ("str", '"a"'), (":", ":"), ("ws", " "), ("open", "["),
            ("lit", "1"), (",", ","), ("ws", " "), ("lit", "true"), ("close", "]"),
            ("close", "}"), ("ws", "  "),
        ])

    def test_escaped_quote_and_unterminated(self):
        self.assertEqual(list(jr._tokens('"a' + BS + '"b" "c')),
                         [("str", '"a' + BS + '"b"'), ("ws", " "), ("rest", '"c')])

    def test_tokens_rebuild_the_text(self):
        for s in ['{"a": 1}', ' [1 ,2]\n', '"x', 'garbage{]:']:
            with self.subTest(s=s):
                self.assertEqual("".join(t for _, t in jr._tokens(s)), s)


# ==========================================================================
# FIXER: endquote
# ==========================================================================


class TestFixEndquote(unittest.TestCase):
    def fix_and_load(self, text):
        return json.loads(jr.fix_endquote(text))

    def test_valid_json_is_unchanged(self):
        samples = [
            '{}', '{\n  "a": "x",\n  "b": "it\'s"\n}',
            '{\n  "a": "\'quoted\'"\n}',
            '[\n  "it\'s",\n  "x"\n]',
            '{"a": "x\'", "b": 1}',
        ]
        for s in samples:
            with self.subTest(s=s):
                self.assertEqual(jr.fix_endquote(s), s)

    def test_property_with_comma(self):
        s = '{\n  "l": "Function\',\n  "n": 1\n}'
        self.assertEqual(jr.fix_endquote(s), '{\n  "l": "Function",\n  "n": 1\n}')

    def test_last_property(self):
        self.assertEqual(self.fix_and_load('{\n  "l": "Object\'\n}'), {"l": "Object"})

    def test_array_item(self):
        self.assertEqual(self.fix_and_load('[\n  "a\',\n  "b"\n]'), ["a", "b"])

    def test_apostrophes_inside_are_kept(self):
        s = '{\n  "t": "it\'s John\'s\'\n}'
        self.assertEqual(self.fix_and_load(s), {"t": "it's John's"})

    def test_empty_value(self):
        self.assertEqual(self.fix_and_load('{\n  "t": "\'\n}'), {"t": ""})

    def test_crlf(self):
        out = jr.fix_endquote('{\r\n  "l": "F\',\r\n  "n": 1\r\n}')
        self.assertEqual(json.loads(out), {"l": "F", "n": 1})
        self.assertIn("\r\n", out)

    def test_value_with_double_quote_is_not_touched(self):
        s = '{\n  "t": "say "hi\',\n}'
        self.assertEqual(jr.fix_endquote(s), s)

    def test_escaped_single_quote_at_end_is_not_touched(self):
        s = '{\n  "t": "abc' + BS + '\'\n}'
        self.assertEqual(jr.fix_endquote(s), s)

    def test_key_line_is_never_treated_as_item(self):
        s = '{\n  "a": 1 "b\'\n}'
        self.assertEqual(jr.fix_endquote(s), s)

    def test_is_idempotent(self):
        s = '{\n  "l": "F\',\n  "t": ["x\'"]\n}'
        once = jr.fix_endquote(s)
        self.assertEqual(jr.fix_endquote(once), once)


# ==========================================================================
# FIXER: quotes
# ==========================================================================

Q = '"'


class TestFixQuotes(unittest.TestCase):
    def fix_and_load(self, text):
        return json.loads(jr.fix_quotes(text))

    def test_valid_json_is_unchanged(self):
        samples = [
            '{}', '{"a": 1}', '{\n  "a": "x",\n  "b": "y"\n}\n',
            '{\n  "a": "x", "b": "y"\n}',
            '{\n  "c": "has ' + BS + Q + 'q' + BS + Q + '"\n}',
            '[\n  "p",\n  "q"\n]',
            '{"one": "line", "with": ["many", "values"]}',
        ]
        for s in samples:
            with self.subTest(s=s):
                self.assertEqual(jr.fix_quotes(s), s)

    def test_empty_string_inside_value(self):
        s = '{\n  "s": "f($a = "")",\n  "n": 1\n}'
        self.assertEqual(self.fix_and_load(s), {"s": 'f($a = "")', "n": 1})

    def test_quoted_word_inside_value(self):
        s = '{\n  "s": "do( "x" );"\n}'
        self.assertEqual(self.fix_and_load(s), {"s": 'do( "x" );'})

    def test_only_bare_quotes_are_escaped(self):
        s = '{\n  "s": "a ' + BS + Q + 'b' + BS + Q + ' "c" ' + BS + 'n"\n}'
        self.assertEqual(self.fix_and_load(s), {"s": 'a "b" "c" \n'})

    def test_layout_is_kept(self):
        s = '{\n    "s": "x "y" z",\n    "n": 1\n}\n'
        self.assertEqual(jr.fix_quotes(s),
                         '{\n    "s": "x ' + BS + '"y' + BS + '" z",\n    "n": 1\n}\n')

    def test_last_property_without_comma(self):
        s = '{\n  "n": 1,\n  "s": "x "y""\n}'
        self.assertEqual(self.fix_and_load(s), {"n": 1, "s": 'x "y"'})

    def test_array_item_lines(self):
        s = '[\n  "a "b" c",\n  "d"\n]'
        self.assertEqual(self.fix_and_load(s), ['a "b" c', "d"])

    def test_crlf_line_endings(self):
        s = '{\r\n  "s": "x "y" z"\r\n}\r\n'
        out = jr.fix_quotes(s)
        self.assertTrue(out.endswith("}\r\n"))
        self.assertEqual(json.loads(out), {"s": 'x "y" z'})

    def test_several_properties_on_one_line_are_not_merged(self):
        s = '{\n  "a": "x", "b": "y"\n}'
        self.assertEqual(jr.fix_quotes(s), s)

    def test_line_broken_only_by_bad_escapes_is_not_touched(self):
        s = '{\n  "a": "x", "b": "Foo' + BS + 'Bar"\n}'
        self.assertEqual(jr.fix_quotes(s), s)

    def test_bad_escapes_are_left_for_the_escapes_fixer(self):
        s = '{\n  "s": "Foo' + BS + 'Bar "x""\n}'
        out = jr.fix_quotes(s)
        self.assertIn("Foo" + BS + "Bar", out)
        self.assertEqual(json.loads(jr.fix_escapes(out)), {"s": "Foo" + BS + 'Bar "x"'})

    def test_lines_with_other_shapes_are_not_touched(self):
        for s in [
            '{\n  "a": {\n  "b": 1\n}',         # opens a block
            '{\n  "label": "Function\',\n}',     # closed with a single quote
            '{\n  "a": 1 "b"\n}',                # not a string value
        ]:
            with self.subTest(s=s):
                self.assertEqual(jr.fix_quotes(s), s)

    def test_is_idempotent(self):
        for s in ['{\n  "s": "f($a = "")"\n}', '[\n  "a "b" c"\n]']:
            with self.subTest(s=s):
                once = jr.fix_quotes(s)
                self.assertEqual(jr.fix_quotes(once), once)

    def test_escape_bare_quotes_helper(self):
        self.assertEqual(jr._escape_bare_quotes('a"b'), 'a' + BS + '"b')
        self.assertEqual(jr._escape_bare_quotes('a' + BS + '"b'), 'a' + BS + '"b')
        self.assertEqual(jr._escape_bare_quotes(BS + BS + '"'), BS + BS + BS + '"')
        self.assertEqual(jr._escape_bare_quotes('x' + BS), 'x' + BS)


class TestFixersCombined(unittest.TestCase):
    def test_quotes_before_structural_fixers(self):
        s = '[\n  {\n    "s": "f($a = "")"\n  }\n  {\n    "id": "x": {\n      "t": "do( "y" )"\n    }\n  }\n]'
        text, err = jr.repair_text(s, list(jr.FIXERS))
        self.assertIsNone(err)
        self.assertEqual(json.loads(text), [{"s": 'f($a = "")'}, {"id": "x", "t": 'do( "y" )'}])

    def test_flatten_then_commas(self):
        s = '[{"id": "a": {"l": 1}}\n{"id": "b": {"l": 2}}]'
        text, err = jr.repair_text(s, list(jr.FIXERS))
        self.assertIsNone(err)
        self.assertEqual(json.loads(text), [{"id": "a", "l": 1}, {"id": "b", "l": 2}])

    def test_brackets_then_commas(self):
        s = '{"a": [{"x": 1}\n}\n{"y": 2}]}'
        text, err = jr.repair_text(s, ["brackets", "commas"])
        self.assertIsNone(err)
        self.assertEqual(json.loads(text), {"a": [{"x": 1}, {"y": 2}]})

    def test_comments_before_escapes_and_brackets(self):
        # The quote and backslash inside the comment must not affect the others
        s = '{\n  "a": ["X' + BS + 'Y"]\n  // it' + BS + 's a "note\n  ]\n}'
        text, err = jr.repair_text(s, list(jr.FIXERS))
        self.assertIsNone(err)
        self.assertEqual(json.loads(text), {"a": ["X" + BS + "Y"]})

    def test_escapes_then_brackets(self):
        s = '{"a": ["X' + BS + 'Y"]\n]\n}'
        text, err = jr.repair_text(s, ["escapes", "brackets"])
        self.assertIsNone(err)
        self.assertEqual(json.loads(text), {"a": ["X" + BS + "Y"]})

    def test_default_order(self):
        self.assertEqual(list(jr.FIXERS),
                         ["comments", "endquote", "quotes", "escapes", "brackets", "flatten", "commas"])


class TestFixerRegistry(unittest.TestCase):
    def test_escapes_is_registered(self):
        self.assertIs(jr.FIXERS["escapes"], jr.fix_escapes)

    def test_comments_is_registered(self):
        self.assertIs(jr.FIXERS["comments"], jr.fix_comments)

    def test_endquote_is_registered(self):
        self.assertIs(jr.FIXERS["endquote"], jr.fix_endquote)

    def test_quotes_is_registered(self):
        self.assertIs(jr.FIXERS["quotes"], jr.fix_quotes)

    def test_flatten_is_registered(self):
        self.assertIs(jr.FIXERS["flatten"], jr.fix_flatten)

    def test_commas_is_registered(self):
        self.assertIs(jr.FIXERS["commas"], jr.fix_commas)

    def test_brackets_is_registered(self):
        self.assertIs(jr.FIXERS["brackets"], jr.fix_brackets)

    def test_every_fixer_is_callable_str_to_str(self):
        for name, fn in jr.FIXERS.items():
            with self.subTest(fixer=name):
                self.assertIsInstance(fn('{"a": 1}'), str)

    def test_every_fixer_keeps_valid_json_semantics(self):
        doc = '{"a": "x' + BS + 'ny", "b": [1, 2.5, -3e2, true, null], "c": {"d": ""}}'
        for name, fn in jr.FIXERS.items():
            with self.subTest(fixer=name):
                self.assertEqual(json.loads(fn(doc)), json.loads(doc))


# ==========================================================================
# HELPERS
# ==========================================================================


class TestHelpers(unittest.TestCase):
    def test_parse_error_valid(self):
        self.assertIsNone(jr.parse_error('{"a": 1}'))

    def test_parse_error_message_has_location(self):
        err = jr.parse_error('{\n  "a": 1\n  "b": 2\n}')
        self.assertEqual(err, "Expecting ',' delimiter at line 3, column 3")

    def test_repair_text_applies_fixers(self):
        text, err = jr.repair_text('{"k": "A' + BS + 'B"}', ["escapes"])
        self.assertIsNone(err)
        self.assertEqual(json.loads(text), {"k": "A" + BS + "B"})

    def test_repair_text_without_fixers(self):
        broken = '{"k": "A' + BS + 'B"}'
        text, err = jr.repair_text(broken, [])
        self.assertEqual(text, broken)
        self.assertIsNotNone(err)

    def test_repair_text_reports_remaining_error(self):
        text, err = jr.repair_text('{"k": "A' + BS + 'B" "x": 1}', ["escapes"])
        self.assertIn("Expecting ',' delimiter", err)


class TestRepair(unittest.TestCase):
    def test_repair_returns_text_only_when_valid(self):
        assert json.loads(jr.repair('{"a": [1, 2}\n')) == {"a": [1, 2]}
        assert jr.repair('{"a": "unterminated') is None
