import unittest

from scanner import fundamentals_score, daily_context, frame, intraday_signal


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

    def test_support_reversal_signal_uses_five_bar_breakout(self):
        from datetime import datetime, timedelta
        from zoneinfo import ZoneInfo
        now = datetime.now(ZoneInfo("Asia/Kolkata")).replace(second=0, microsecond=0) - timedelta(hours=4)
        rows = []
        for i in range(30):
            rows.append({"date": (now + timedelta(minutes=5*i)).isoformat(), "open":100, "high":100.5, "low":99.5, "close":100, "volume":1000})
        rows[-1].update({"open":100, "high":102.5, "low":99.8, "close":102, "volume":1800})
        ctx = {"support_20d":100, "atr":1.5, "resistance_20d":104, "daily_trend":"BEARISH", "weekly_trend":"BEARISH", "rsi_daily":42, "correction_pct":-15}
        signal = intraday_signal(rows, ctx, 102)
        self.assertIsNotNone(signal)
        self.assertIn("SUPPORT REVERSAL", signal["signal_type"])
        self.assertGreater(signal["target_1"], signal["entry_price"])
        self.assertLess(signal["stop_loss"], signal["entry_price"])


    def test_historical_and_live_candles_merge_without_duplicates(self):
        from datetime import datetime, timedelta
        from zoneinfo import ZoneInfo
        base = datetime.now(ZoneInfo("Asia/Kolkata")) - timedelta(days=2)
        historical = [{"date": (base + timedelta(minutes=5*i)).isoformat(),
                       "open":100, "high":101, "low":99, "close":100, "volume":1000}
                      for i in range(35)]
        live = [historical[-1], {"date": (base + timedelta(minutes=5*35)).isoformat(),
                                 "open":100, "high":101, "low":99, "close":100, "volume":1200}]
        merged = frame(historical + live)
        self.assertEqual(len(merged), 36)
        self.assertTrue(merged["date"].is_monotonic_increasing)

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
