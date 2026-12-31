"""Offline CLI tests for the market regime out-of-sample evaluation."""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scripts.market_regime_eval import (  # noqa: E402
    EXIT_INVALID_INPUT, EXIT_OK, main,
)

WINDOW = 20
HORIZON = 5


def _candles(entries, window=WINDOW, horizon=HORIZON, step=0.005, base=100.0):
    closes, price = [], base
    for trend, lead in entries:
        for _ in range(horizon):
            price *= 1.0 + lead
            closes.append(price)
        for _ in range(window - 2 * horizon):
            price *= (1.0 + step) if trend == "up" else (1.0 - step)
            closes.append(price)
        for _ in range(horizon):
            closes.append(price)
    return [{"ts": 1700000000.0 + index * 300.0, "close": value}
            for index, value in enumerate(closes)]


def _alternating(repeats=4, lead=0.0):
    return _candles([("up", lead), ("down", 0.0)] * repeats)


class _Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = self.tmp.name

    def _write(self, name, text):
        path = os.path.join(self.dir, name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return path

    def _write_jsonl(self, name, records):
        return self._write(name, "".join(json.dumps(r) + "\n" for r in records))

    def _run(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(argv)
        return code, out.getvalue(), err.getvalue()


class ReportTests(_Base):
    def test_recorded_candles_produce_a_research_only_report(self):
        path = self._write_jsonl("candles.jsonl", _alternating())
        code, stdout, _ = self._run(["--candles", path])
        self.assertEqual(code, EXIT_OK)
        payload = json.loads(stdout)
        self.assertTrue(payload["research_only"])
        self.assertFalse(payload["order_authorized"])
        self.assertFalse(payload["promotion_authorized"])
        self.assertEqual(payload["status"], "evaluated")
        self.assertEqual(payload["inputs"]["candles_loaded"], 160)
        self.assertEqual(payload["inputs"]["max_candles"], 20000)
        self.assertEqual(payload["coverage"]["windows_evaluated"], 7)
        self.assertEqual(payload["coverage"]["windows_dropped_incomplete_horizon"], 1)

    def test_text_format_renders_the_decision_and_the_non_claim(self):
        path = self._write_jsonl("candles.jsonl", _alternating())
        code, stdout, _ = self._run(["--candles", path, "--format", "text"])
        self.assertEqual(code, EXIT_OK)
        self.assertIn("Wiring decision:", stdout)
        self.assertIn("orders authorized: False", stdout)
        self.assertIn("not a profit estimate", stdout)
        self.assertIn("n/a", stdout)

    def test_threshold_option_changes_the_decision(self):
        path = self._write_jsonl("candles.jsonl", _alternating(lead=0.002))
        code, stdout, _ = self._run(["--candles", path, "--min-samples", "3"])
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(json.loads(stdout)["wiring_decision"],
                         "observed_discrimination_requires_owner_review")
        code, stdout, _ = self._run(["--candles", path, "--min-samples", "3",
                                     "--discrimination-threshold-pct", "100"])
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(json.loads(stdout)["wiring_decision"],
                         "no_observed_discrimination")


class InputTests(_Base):
    def test_missing_file_exits_two_with_a_safe_payload(self):
        code, stdout, _ = self._run(["--candles", os.path.join(self.dir, "absent.jsonl")])
        self.assertEqual(code, EXIT_INVALID_INPUT)
        payload = json.loads(stdout)
        self.assertEqual(payload["status"], "invalid_input")
        self.assertTrue(payload["research_only"])
        self.assertFalse(payload["order_authorized"])
        self.assertFalse(payload["promotion_authorized"])
        self.assertNotIn("Traceback", stdout)

    def test_malformed_json_line_exits_two(self):
        path = self._write("candles.jsonl", '{"ts": 1.0, "close": 100.0}\nnot json\n')
        code, stdout, _ = self._run(["--candles", path])
        self.assertEqual(code, EXIT_INVALID_INPUT)
        self.assertIn("line 2", json.loads(stdout)["error"])

    def test_non_object_line_exits_two(self):
        path = self._write("candles.jsonl", "[1, 2, 3]\n")
        code, stdout, _ = self._run(["--candles", path])
        self.assertEqual(code, EXIT_INVALID_INPUT)
        self.assertIn("JSON object", json.loads(stdout)["error"])

    def test_empty_file_exits_two(self):
        path = self._write("candles.jsonl", "\n\n")
        code, stdout, _ = self._run(["--candles", path])
        self.assertEqual(code, EXIT_INVALID_INPUT)
        self.assertIn("no records", json.loads(stdout)["error"])

    def test_max_candles_bound_is_enforced(self):
        path = self._write_jsonl("candles.jsonl", _alternating())
        code, stdout, _ = self._run(["--candles", path, "--max-candles", "10"])
        self.assertEqual(code, EXIT_INVALID_INPUT)
        self.assertIn("max-candles", json.loads(stdout)["error"])

    def test_insufficient_candles_exits_two(self):
        path = self._write_jsonl("candles.jsonl", _alternating()[:10])
        code, stdout, _ = self._run(["--candles", path])
        self.assertEqual(code, EXIT_INVALID_INPUT)
        self.assertIn("insufficient candles", json.loads(stdout)["error"])

    def test_invalid_window_exits_two(self):
        path = self._write_jsonl("candles.jsonl", _alternating())
        code, stdout, _ = self._run(["--candles", path, "--window", "2"])
        self.assertEqual(code, EXIT_INVALID_INPUT)
        self.assertIn("window", json.loads(stdout)["error"])

    def test_blank_lines_are_ignored(self):
        text = "".join(json.dumps(r) + "\n\n" for r in _alternating())
        path = self._write("candles.jsonl", text)
        code, stdout, _ = self._run(["--candles", path])
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(json.loads(stdout)["inputs"]["candles_loaded"], 160)


if __name__ == "__main__":
    unittest.main()
