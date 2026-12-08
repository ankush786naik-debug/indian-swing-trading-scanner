import unittest

from scanner import fundamentals_score, daily_context, frame


class ScannerTests(unittest.TestCase):
    def test_fundamentals_score_and_coverage(self):
        sample = {
            "ratios": {"roce": 22, "roe": 18, "pe_ratio": 18, "sector_pe": 24},
            "income": {"revenue_growth": 15, "net_profit_growth": 20},
            "cash_flow": {"operating_cash_flow": 120},
            "balance": {"total_assets": 1000, "total_liabilities": 400},
        }
        result = fundamentals_score(sample)
        self.assertIsNotNone(result["fundamental_score"])
        self.assertGreater(result["fundamental_coverage"], 0.5)
        self.assertAlmostEqual(result["Liabilities_to_assets"], 0.4)

    def test_daily_context_needs_sufficient_history(self):
        self.assertIsNone(daily_context(frame([])))

    def test_frame_normalizes_candle_rows(self):
        rows = [{
            "date": "2026-11-30T09:15:00+05:30",
            "open": 100, "high": 103, "low": 99, "close": 102, "volume": 10000
        }]
        result = frame(rows)
        self.assertEqual(len(result), 1)
        self.assertAlmostEqual(float(result.iloc[0]["close"]), 102.0)


if __name__ == "__main__":
    unittest.main()
