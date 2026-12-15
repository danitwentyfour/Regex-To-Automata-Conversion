"""
test_converter.py — Verification Suite for RE -> FA Engine, Simulator & Visualizer
=================================================================================
Verifies Thompson ε-NFA, Subset DFA, Minimized DFA, and Dead-State DFA against
Python's `re.fullmatch` over exhaustive bounded strings, plus state counts,
syntax error handling, and manual construction step outputs.
"""

from __future__ import annotations

import itertools
import re
import unittest

from automata_engine import RegexSyntaxError, convert_regex, with_dead_state
from simulator import generate_sample_tests, simulate_automaton


def _all_strings(alphabet: list[str], max_len: int = 5) -> list[str]:
    strings = [""]
    for length in range(1, max_len + 1):
        for tup in itertools.product(alphabet, repeat=length):
            strings.append("".join(tup))
    return strings


class TestREToFAConverter(unittest.TestCase):
    def test_language_equivalence_against_python_re(self) -> None:
        cases = [
            ("(a|b)*abb", r"(a|b)*abb", ["a", "b"], False, 5),
            ("0*1(0|1)*", r"0*1(0|1)*", ["0", "1"], False, 5),
            ("(ab|ba)*", r"(ab|ba)*", ["a", "b"], False, 6),
            ("a(b|c)*d", r"a(b|c)*d", ["a", "b", "c", "d"], False, 4),
            ("(0|1)*01", r"(0|1)*01", ["0", "1"], False, 5),
            ("ab?c+", r"ab?c+", ["a", "b", "c"], False, 4),
            ("(aa|bb)*", r"(aa|bb)*", ["a", "b"], False, 6),
            ("a*b*c*", r"a*b*c*", ["a", "b", "c"], False, 4),
            ("ε", r"", ["a", "b"], False, 3),
            ("a", r"a", ["a", "b"], False, 3),
            ("(a|ε)b*", r"(a|)b*", ["a", "b"], False, 5),
            ("(a+b)*abb", r"(a|b)*abb", ["a", "b"], True, 5),
        ]

        for regex, py_regex, alpha, plus_union, max_len in cases:
            with self.subTest(regex=regex, plus_as_union=plus_union):
                res = convert_regex(regex, plus_as_union=plus_union)
                dfa_dead = with_dead_state(res.dfa)
                min_dead = with_dead_state(res.min_dfa)
                compiled = re.compile(py_regex)

                for s in _all_strings(alpha, max_len=max_len):
                    expected = compiled.fullmatch(s) is not None
                    self.assertEqual(simulate_automaton(res.nfa, s).accepted, expected, f"NFA failed on {s!r}")
                    self.assertEqual(simulate_automaton(res.dfa, s).accepted, expected, f"DFA failed on {s!r}")
                    self.assertEqual(simulate_automaton(res.min_dfa, s).accepted, expected, f"Min-DFA failed on {s!r}")
                    self.assertEqual(simulate_automaton(dfa_dead, s).accepted, expected, f"Dead-DFA failed on {s!r}")
                    self.assertEqual(simulate_automaton(min_dead, s).accepted, expected, f"Dead-Min-DFA failed on {s!r}")

    def test_classic_state_counts_for_abb(self) -> None:
        res = convert_regex("(a|b)*abb")
        self.assertEqual(len(res.nfa.states), 11)
        self.assertEqual(len(res.dfa.states), 5)
        self.assertEqual(len(res.min_dfa.states), 4)

    def test_invalid_regex_raises(self) -> None:
        invalid = ["", "   ", "()", "*a", "(a|b", "a|b)", "a||b", "a*+", "abc\\"]
        for bad in invalid:
            with self.subTest(bad=bad):
                with self.assertRaises(RegexSyntaxError):
                    convert_regex(bad)

    def test_manual_steps_and_samples(self) -> None:
        res = convert_regex("(a|b)*abb")
        for key in ("postfix", "nfa", "dfa", "min_dfa", "all"):
            self.assertTrue(res.manual_steps[key].strip(), f"Empty manual step section: {key}")

        for st in res.nfa.states:
            self.assertIn(st, res.manual_steps["nfa"])
        for st in res.dfa.states:
            self.assertIn(st, res.manual_steps["dfa"])
        for st in res.min_dfa.states:
            self.assertIn(st, res.manual_steps["min_dfa"])

        samples = generate_sample_tests(res.min_dfa, max_samples=8)
        self.assertEqual(len(samples), 8)
        self.assertTrue(any(acc for _, acc in samples))
        self.assertTrue(any(not acc for _, acc in samples))


if __name__ == "__main__":
    unittest.main()
