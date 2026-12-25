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

            wrong_quote = subprocess.run(
                [sys.executable, str(script), str(journal_path),
                 str(decisions_path), "--quote", "IRT",
                 "--initial-cash", "100"],
                cwd=str(root), capture_output=True, text=True, check=False,
            )
            self.assertEqual(wrong_quote.returncode, 2)
            self.assertIn("quote asset IRT", wrong_quote.stderr)


if __name__ == "__main__":
    unittest.main()
