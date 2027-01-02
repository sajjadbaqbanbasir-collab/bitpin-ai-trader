import json
import os
import subprocess
import sys
import tempfile
import unittest

from bitpin.paper_fill_simulation import INTENT_FIELDS, gate_intent
from bitpin.research_paper_intents import (
    ResearchPaperIntentError, build_research_paper_intents,
)


def research_report():
    candidate = {
        "symbol": "AAA_USDT",
        "screening": {"eligible_for_paper": True, "order_authorized": False},
        "snapshot": {
            "execution_mode": "paper_only", "order_authorized": False,
            "best_ask": "10",
        },
    }
    return {
        "generated_at": 1700000000.25,
        "execution_mode": "paper_only",
        "order_authorized": False,
        "candidates": [candidate],
        "paper_candidate_shortlist": [{
            "symbol": "AAA_USDT", "paper_eligible": True,
            "order_authorized": False,
        }],
    }


class ResearchPaperIntentTests(unittest.TestCase):
    def test_projection_matches_exact_gate_schema_and_passes_gate(self):
        intents = build_research_paper_intents(research_report(), "USDT", "1000")
        self.assertEqual(len(intents), 1)
        intent = intents[0]
        self.assertEqual(set(intent), INTENT_FIELDS)
        self.assertEqual(intent["symbol"], "AAA_USDT")
        self.assertEqual(intent["decision_at"], 1700000000.25)
        self.assertEqual(intent["notional_quote"], "100.0")
        self.assertEqual(intent["execution_mode"], "paper_only")
        self.assertIs(intent["order_authorized"], False)
        _, parsed = gate_intent(intent)
        self.assertIsNotNone(parsed)

    def test_ineligible_candidate_is_not_projected(self):
        report = research_report()
        report["candidates"][0]["screening"]["eligible_for_paper"] = False
        self.assertEqual(build_research_paper_intents(report, "USDT", "1000"), ())

    def test_missing_timestamp_and_invalid_budget_refuse(self):
        report = research_report()
        del report["generated_at"]
        with self.assertRaises(ResearchPaperIntentError):
            build_research_paper_intents(report, "USDT", "1000")
        report = research_report()
        for cash in ("0", "-1", "NaN", "Infinity", True):
            with self.subTest(cash=cash):
                with self.assertRaises(ResearchPaperIntentError):
                    build_research_paper_intents(report, "USDT", cash)

    def test_live_or_ambiguous_report_refuses(self):
        report = research_report()
        report["execution_mode"] = "live"
        with self.assertRaises(ResearchPaperIntentError):
            build_research_paper_intents(report, "USDT", "1000")
        report = research_report()
        report["order_authorized"] = True
        with self.assertRaises(ResearchPaperIntentError):
            build_research_paper_intents(report, "USDT", "1000")

    def test_cli_writes_new_jsonl_without_overwriting(self):
        with tempfile.TemporaryDirectory() as directory:
            report_path = os.path.join(directory, "report.json")
            output_path = os.path.join(directory, "intents.jsonl")
            with open(report_path, "w", encoding="utf-8") as handle:
                json.dump(research_report(), handle)
            command = [
                sys.executable, "scripts/research_report_to_paper_intents.py",
                report_path, "--quote-asset", "USDT", "--quote-cash", "1000",
                "--output", output_path,
            ]
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            with open(output_path, "r", encoding="utf-8") as handle:
                intent = json.loads(handle.readline())
            self.assertEqual(set(intent), INTENT_FIELDS)
            second = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(second.returncode, 2)
            with open(output_path, "r", encoding="utf-8") as handle:
                self.assertEqual(len(handle.readlines()), 1)

    def test_emitted_intent_passes_paper_fill_cli(self):
        with tempfile.TemporaryDirectory() as directory:
            report_path = os.path.join(directory, "report.json")
            intents_path = os.path.join(directory, "intents.jsonl")
            snapshots_path = os.path.join(directory, "snapshots.jsonl")
            with open(report_path, "w", encoding="utf-8") as handle:
                json.dump(research_report(), handle)
            command = [
                sys.executable, "scripts/research_report_to_paper_intents.py",
                report_path, "--quote-asset", "USDT", "--quote-cash", "1000",
                "--output", intents_path,
            ]
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            snapshot = {
                "symbol": "AAA_USDT", "observed_at": 1700000001.0,
                "bid_levels": [["9.9", "100"]], "ask_levels": [["10.1", "100"]],
            }
            with open(snapshots_path, "w", encoding="utf-8") as handle:
                handle.write(json.dumps(snapshot) + "\n")
            result = subprocess.run([
                sys.executable, "scripts/paper_fill_sim.py",
                "--snapshots", snapshots_path, "--intents", intents_path,
                "--latency-seconds", "0", "--queue-ahead-ratio", "0",
                "--max-snapshot-age-seconds", "120",
            ], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            payload = json.loads(result.stdout)
            self.assertEqual(payload["execution_mode"], "paper_only")
            self.assertIs(payload["order_authorized"], False)
            self.assertEqual(payload["summary"]["accepted_intents"], 1)


if __name__ == "__main__":
    unittest.main()
