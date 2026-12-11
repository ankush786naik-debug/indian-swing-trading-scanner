# NSE High-Conviction Swing BUY NOW Scanner

Read-only Indian NSE equity research bot. Telegram alerts only; it never places orders and does not guarantee returns.

## Strategy
- Swing holding horizon: approximately 2–15 trading sessions.
- Universe is restricted to current Nifty 500 constituents from the official Nifty Indices CSV, with Nifty 50 and Nifty Bank constituent files cross-checked and membership tags retained. The Nifty 500 is the large-cap superset used for the requested Nifty 50 + Nifty 500 + Bank Nifty + Sensex large-cap coverage; duplicates are naturally removed by symbol. No full-market NSE EQ scan and no share-price band.
- Liquidity ranking is applied only after index-membership filtering; detailed analysis is capped at the top 350 by traded value.
- Does not filter by whether the price is up or down; seeks quality/liquid stocks falling into or below support.
- BUY NOW setups: SUPPORT REVERSAL (bullish turn near 20-day support) and SUPPORT RECLAIM (price regains support after an undercut).
- Trigger: completed bullish 5-minute candle closes above the previous 5 completed candle highs with at least 1.3x recent average volume.
- Daily/weekly trend contributes to scoring but a bearish trend does not automatically block a confirmed support reversal.
- Minimum 60 completed daily candles, 30 intraday candles received, fundamental coverage 30%+, fundamental score 50+, estimated risk no more than 5%, combined score 60+.
- Sends up to 10 qualified candidates; fewer or zero are valid outcomes.
- T1/T2/T3 are calculated from risk multiples and nearby daily resistance.
- Never places orders.

## GitHub Actions secrets
- UPSTOX_ANALYTICS_TOKEN (preferred read-only Analytics token; or UPSTOX_ACCESS_TOKEN if supported)
- TELEGRAM_BOT_TOKEN
- TELEGRAM_CHAT_ID

Never commit tokens. .env.example is a template only.

## Schedule and limitations
GitHub Actions schedules one post-close scan at 3:35 PM IST, Monday–Friday (10:05 UTC). Detailed candle and fundamental analysis is capped at the 350 highest-turnover eligible Nifty 500 constituents to keep API usage and runtime practical. This timing gives the final 5-minute candle time to close and prepares setups for the next trading session. Scheduled workflows are best-effort and can be delayed or skipped; this is not a guaranteed real-time feed. The scanner permits runs during the NSE session and shortly after close (up to 4:00 PM IST) to tolerate Actions scheduling delays. The Upstox account must permit quotes, historical daily candles, intraday candles and fundamentals.

The scanner uses completed 5-minute candles for breakout confirmation and completed daily candles for trend/ATR context; today's daily candle is deliberately excluded to avoid partial-candle distortions. A no-signal result is valid and no picks are forced. Liquidity threshold is ₹3 crore daily turnover; the scan does not filter on daily price direction. Verify live price, spread, liquidity and market status before acting. Alerts are research signals, not investment advice or execution instructions.

## Outputs
- Telegram message with current quote, stop and T1/T2/T3
- data/strong_buy_now.csv
- data/scan_diagnostics.json
- Fundamentals cached by ISIN for seven days in the Actions cache

## Validation
Run Actions → NSE BUY NOW Swing Scanner → Run workflow. The first live run must validate API access and response schemas. Review diagnostics and alert output before relying on it. Stops and targets are estimates; gaps and slippage can exceed modelled risk.
