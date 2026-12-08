# NSE High-Conviction Swing BUY NOW Scanner

Read-only Indian NSE equity research bot. Telegram alerts only; it never places orders and does not guarantee returns.

## Strategy
- Swing holding horizon: approximately 2–15 trading sessions.
- Scans NSE cash equities using Upstox quotes, daily history and intraday 5-minute candles.
- A correction alone is never a buy trigger. BUY NOW requires a completed 5-minute candle breakout above the prior 20-bar high with volume confirmation.
- Daily/weekly trend context, liquidity, risk limits and fundamental coverage are required.
- Sends up to 10 qualified candidates; fewer or zero are valid outcomes.
- T1/T2/T3 are calculated per stock from risk multiples and nearby daily resistance, not fixed percentage targets.
- Never places orders.

## GitHub Actions secrets
- UPSTOX_ANALYTICS_TOKEN (preferred read-only Analytics token; or UPSTOX_ACCESS_TOKEN if supported)
- TELEGRAM_BOT_TOKEN
- TELEGRAM_CHAT_ID

Never commit tokens. .env.example is a template only.

## Schedule and limitations
GitHub Actions schedules one post-close scan at 3:35 PM IST, Monday–Friday (10:05 UTC). This timing gives the final 5-minute candle time to close and prepares setups for the next trading session. Scheduled workflows are best-effort and can be delayed or skipped; this is not a guaranteed real-time feed. The scanner permits runs during the NSE session and shortly after close (up to 4:00 PM IST) to tolerate Actions scheduling delays. The Upstox account must permit quotes, historical daily candles, intraday candles and fundamentals.

The scanner uses completed 5-minute candles for breakout confirmation and completed daily candles for trend/ATR context; today's daily candle is deliberately excluded to avoid partial-candle distortions. A no-signal result is valid and no picks are forced. Verify live price, spread, liquidity and market status before acting. Alerts are research signals, not investment advice or execution instructions.

## Outputs
- Telegram message with current quote, stop and T1/T2/T3
- data/strong_buy_now.csv
- data/scan_diagnostics.json
- Fundamentals cached by ISIN for seven days in the Actions cache

## Validation
Run Actions → NSE BUY NOW Swing Scanner → Run workflow. The first live run must validate API access and response schemas. Review diagnostics and alert output before relying on it. Stops and targets are estimates; gaps and slippage can exceed modelled risk.
