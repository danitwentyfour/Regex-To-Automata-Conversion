"""
test_converter.py — Verification Suite for RE -> ε-NFA Engine, Simulator & Web API
===================================================================================
Verifies Thompson's ε-NFA conversion and string simulation against Python's
`re.fullmatch` over exhaustive bounded strings, plus HTTP routes and JSON API
endpoints served by `app.py`.
"""

from __future__ import annotations

import itertools
import json
import re
import threading
import unittest
import urllib.error
import urllib.request

from app import create_server
from automata_engine import RegexSyntaxError, convert_regex
from simulator import generate_sample_tests, simulate_automaton


def _all_strings(alphabet: list[str], max_len: int = 5) -> list[str]:
    strings = [""]
    for length in range(1, max_len + 1):
        for tup in itertools.product(alphabet, repeat=length):
            strings.append("".join(tup))
    return strings


class TestREToNFAConverter(unittest.TestCase):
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
                compiled = re.compile(py_regex)

                for s in _all_strings(alpha, max_len=max_len):
                    expected = compiled.fullmatch(s) is not None
                    self.assertEqual(
                        simulate_automaton(res.nfa, s).accepted,
                        expected,
                        f"ε-NFA failed on {s!r}",
                    )

    def test_classic_thompson_state_count_for_abb(self) -> None:
        res = convert_regex("(a|b)*abb")
        self.assertEqual(len(res.nfa.states), 11)

    def test_invalid_regex_raises(self) -> None:
        invalid = ["", "   ", "()", "*a", "(a|b", "a|b)", "a||b", "a*+", "abc\\"]
        for bad in invalid:
            with self.subTest(bad=bad):
                with self.assertRaises(RegexSyntaxError):
                    convert_regex(bad)

    def test_manual_steps_and_samples(self) -> None:
        res = convert_regex("(a|b)*abb")
        self.assertEqual(set(res.manual_steps.keys()), {"postfix", "nfa", "all"})
        for key in ("postfix", "nfa", "all"):
            self.assertTrue(res.manual_steps[key].strip(), f"Empty manual step section: {key}")

        for st in res.nfa.states:
            self.assertIn(st, res.manual_steps["nfa"])
            self.assertIn(f"ε-closure({st})", res.manual_steps["nfa"])

        samples = generate_sample_tests(res.nfa, max_samples=8)
        self.assertEqual(len(samples), 8)
        self.assertTrue(any(acc for _, acc in samples))
        self.assertTrue(any(not acc for _, acc in samples))


class TestWebAppAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = create_server("127.0.0.1", 0)
        cls.port = cls.server.server_address[1]
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def _get(self, path: str) -> tuple[int, str]:
        req = urllib.request.Request(f"{self.base_url}{path}", method="GET")
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, resp.read().decode("utf-8")
        except urllib.error.HTTPError as err:
            try:
                return err.code, err.read().decode("utf-8")
            finally:
                err.close()

    def _post(self, path: str, payload: dict) -> tuple[int, dict]:
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}{path}",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            try:
                return err.code, json.loads(err.read().decode("utf-8"))
            finally:
                err.close()

    def test_static_pages_and_traversal_guard(self) -> None:
        status, html = self._get("/")
        self.assertEqual(status, 200)
        self.assertIn("RE → NFA Converter", html)

        for asset in ("/static/styles.css", "/static/app.js"):
            code, body = self._get(asset)
            self.assertEqual(code, 200)
            self.assertTrue(len(body) > 100)

        code, _ = self._get("/static/../../app.py")
        self.assertEqual(code, 404)

    def test_convert_endpoint(self) -> None:
        status, data = self._post("/api/convert", {"regex": "(a|b)*abb", "plus_as_union": False})
        self.assertEqual(status, 200)
        self.assertEqual(len(data["nfa"]["states"]), 11)
        self.assertEqual(set(data["manual_steps"].keys()), {"postfix", "nfa", "all"})
        self.assertIn("nfa_start", data["ast"])

        err_status, err_data = self._post("/api/convert", {"regex": "*a"})
        self.assertEqual(err_status, 400)
        self.assertIn("error", err_data)

    def test_simulate_and_samples_endpoints(self) -> None:
        st1, sim_ok = self._post(
            "/api/simulate", {"regex": "(a|b)*abb", "test_string": "aabb"}
        )
        self.assertEqual(st1, 200)
        self.assertTrue(sim_ok["accepted"])
        self.assertEqual(len(sim_ok["frames"]), 5)

        st2, sim_no = self._post(
            "/api/simulate", {"regex": "(a|b)*abb", "test_string": "aba"}
        )
        self.assertEqual(st2, 200)
        self.assertFalse(sim_no["accepted"])

        st3, samp = self._post("/api/samples", {"regex": "(a|b)*abb"})
        self.assertEqual(st3, 200)
        self.assertEqual(len(samp["samples"]), 8)
        self.assertTrue(any(item["accepted"] for item in samp["samples"]))
        self.assertTrue(any(not item["accepted"] for item in samp["samples"]))


if __name__ == "__main__":
    unittest.main()
