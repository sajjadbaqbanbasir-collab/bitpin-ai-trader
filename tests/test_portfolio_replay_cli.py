import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from bitpin.market_journal import JsonlMarketJournal


class PortfolioReplayCliTests(unittest.TestCase):
    def test_journal_to_json_report_cli_is_offline_and_quote_scoped(self):
        root = Path(__file__).resolve().parents[1]
        script = root / "scripts" / "run_portfolio_replay.py"
        with tempfile.TemporaryDirectory() as directory:
            journal_path = Path(directory) / "market.jsonl"
            decisions_path = Path(directory) / "decisions.json"
            output_path = Path(directory) / "report.json"
            journal = JsonlMarketJournal(
                str(journal_path), clock=lambda: 101.0)
            journal.append({
                "kind": "rest_initial_order_book",
                "payload": {
                    "symbol": "BTC_USDT", "timestamp": 100.9,
                    "bids": [["9.9", "10"]], "asks": [["10.1", "10"]],
                },
            })
            decisions_path.write_text(json.dumps([{
                "decision_received_at": 100,
                "symbol": "BTC_USDT",
                "side": "buy",
                "quantity": 1,
                "decision_id": "paper-1",
            }]), encoding="utf-8")

            result = subprocess.run(
                [sys.executable, str(script), str(journal_path),
                 str(decisions_path), "--quote", "USDT",
                 "--initial-cash", "100"],
                cwd=str(root), capture_output=True, text=True, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report["status"], "completed")
            self.assertEqual(report["execution_mode"], "paper_only")
            self.assertIs(report["order_authorized"], False)
            self.assertEqual(report["quote_asset"], "USDT")
            self.assertEqual(report["journal_records_read"], 1)
            self.assertEqual(report["fill_rows"][0]["symbol"], "BTC_USDT")
            self.assertAlmostEqual(report["fill_rows"][0]["filled_base"], 1)

            saved = subprocess.run(
                [sys.executable, str(script), str(journal_path),
                 str(decisions_path), "--quote", "USDT",
                 "--initial-cash", "100", "--output", str(output_path)],
                cwd=str(root), capture_output=True, text=True, check=False,
            )
            self.assertEqual(saved.returncode, 0, saved.stderr)
            self.assertEqual(json.loads(output_path.read_text(encoding="utf-8")),
                             report)

            panel_path = Path(directory) / "paper-portfolio-replay-report.json"
            panel_export = subprocess.run(
                [sys.executable, str(script), str(journal_path),
                 str(decisions_path), "--quote", "USDT",
                 "--initial-cash", "100", "--panel-report", str(panel_path)],
                cwd=str(root), capture_output=True, text=True, check=False,
            )
            self.assertEqual(panel_export.returncode, 0, panel_export.stderr)
            panel_report = json.loads(panel_path.read_text(encoding="utf-8"))
            self.assertEqual(panel_report["schema_version"], 1)
            self.assertEqual(panel_report["status"], "completed")
            self.assertEqual(panel_report["execution_mode"], "paper_only")
            self.assertIs(panel_report["order_authorized"], False)
            self.assertEqual(panel_report["quote_asset"], "USDT")

            duplicate_output = subprocess.run(
                [sys.executable, str(script), str(journal_path),
                 str(decisions_path), "--quote", "USDT",
                 "--initial-cash", "100", "--output", str(panel_path),
                 "--panel-report", str(panel_path)],
                cwd=str(root), capture_output=True, text=True, check=False,
            )
            self.assertEqual(duplicate_output.returncode, 2)
            self.assertIn("paths must be different", duplicate_output.stderr)

            wrong_quote = subprocess.run(
                [sys.executable, str(script), str(journal_path),
                 str(decisions_path), "--quote", "IRT",
                 "--initial-cash", "100"],
                cwd=str(root), capture_output=True, text=True, check=False,
            )
            self.assertEqual(wrong_quote.returncode, 2)
            self.assertIn("quote asset IRT", wrong_quote.stderr)


    def test_research_report_stress_cli_runs_identical_shortlist_across_scenarios(self):
        root = Path(__file__).resolve().parents[1]
        script = root / "scripts" / "run_research_portfolio_stress.py"
        with tempfile.TemporaryDirectory() as directory:
            journal_path = Path(directory) / "market.jsonl"
            report_path = Path(directory) / "research.json"
            scenarios_path = Path(directory) / "scenarios.json"
            output_path = Path(directory) / "stress.json"
            JsonlMarketJournal(str(journal_path), clock=lambda: 101.0).append({
                "kind": "rest_initial_order_book",
                "payload": {
                    "symbol": "AAA_USDT", "timestamp": 100.9,
                    "bids": [["9.9", "10"]], "asks": [["10.1", "10"]],
                },
            })
            report_path.write_text(json.dumps({
                "generated_at": 100,
                "paper_candidate_shortlist": [{
                    "symbol": "AAA_USDT", "paper_eligible": True,
                    "order_authorized": False,
                }],
                "candidates": [{
                    "symbol": "AAA_USDT",
                    "screening": {
                        "eligible_for_paper": True, "order_authorized": False,
                    },
                    "snapshot": {
                        "execution_mode": "paper_only",
                        "order_authorized": False, "best_ask": 10.1,
                    },
                }],
            }), encoding="utf-8")
            scenarios_path.write_text(json.dumps([
                {"name": "base", "fee": 0},
                {"name": "higher_fee", "fee": 0.01},
            ]), encoding="utf-8")
            command = [
                sys.executable, str(script), str(journal_path),
                str(report_path), str(scenarios_path),
                "--quote", "USDT", "--initial-cash", "100", "--fee", "0",
            ]
            result = subprocess.run(
                command, cwd=str(root), capture_output=True, text=True, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json.loads(result.stdout)
            self.assertEqual(payload["status"], "completed_paper_replay_stress_suite")
            self.assertEqual(payload["journal_records_read"], 1)
            self.assertEqual(len(payload["paper_decisions"]), 1)
            self.assertEqual(payload["scenario_count"], 2)
            self.assertEqual(
                [row["name"] for row in payload["scenarios"]],
                ["base", "higher_fee"],
            )
            self.assertGreater(
                payload["scenarios"][0]["final_equity"],
                payload["scenarios"][1]["final_equity"],
            )
            self.assertFalse(payload["order_authorized"])
            self.assertEqual(payload["execution_mode"], "paper_only")

            saved = subprocess.run(
                command + ["--output", str(output_path)],
                cwd=str(root), capture_output=True, text=True, check=False,
            )
            self.assertEqual(saved.returncode, 0, saved.stderr)
            self.assertEqual(json.loads(output_path.read_text(encoding="utf-8")), payload)

    def test_research_report_stress_cli_rejects_malformed_scenario_file(self):
        root = Path(__file__).resolve().parents[1]
        script = root / "scripts" / "run_research_portfolio_stress.py"
        with tempfile.TemporaryDirectory() as directory:
            journal_path = Path(directory) / "market.jsonl"
            report_path = Path(directory) / "research.json"
            scenarios_path = Path(directory) / "scenarios.json"
            JsonlMarketJournal(str(journal_path), clock=lambda: 101.0).append({
                "kind": "rest_initial_order_book",
                "payload": {
                    "symbol": "AAA_USDT", "timestamp": 100.9,
                    "bids": [["9.9", "10"]], "asks": [["10.1", "10"]],
                },
            })
            report_path.write_text("{}", encoding="utf-8")
            scenarios_path.write_text("{}", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(script), str(journal_path), str(report_path),
                 str(scenarios_path), "--quote", "USDT", "--initial-cash", "100"],
                cwd=str(root), capture_output=True, text=True, check=False,
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn("non-empty JSON array", result.stderr)


if __name__ == "__main__":
    unittest.main()
