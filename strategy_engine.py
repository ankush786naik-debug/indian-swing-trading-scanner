"""Deterministic setup scoring for NSE swing research; no order execution."""
from __future__ import annotations


def score_setups(*, price, ema20, ema50, ema200, weekly_trend, rsi,
                 macd, macd_signal, volume_ratio, support, resistance, atr):
    """Return reversal/breakout scores and a preferred setup with modelled levels."""
    vals = (price, ema20, ema50, ema200, rsi, volume_ratio, support, resistance, atr)
    if any(v is None for v in vals) or price <= 0 or atr <= 0:
        return {"setup_type": "NONE", "technical_score": 0, "reversal_score": 0,
                "breakout_score": 0, "entry_low": None, "entry_high": None,
                "stop_loss": None, "target_1": None, "target_2": None}
    bullish_macd = macd is not None and macd_signal is not None and macd > macd_signal
    near_support = support > 0 and 0 <= (price - support) / price <= 0.045
    near_ema20 = abs(price - ema20) / price <= 0.03
    not_extended = (price - ema20) / price <= 0.08
    breakout = price > resistance > 0
    reversal_score = 0
    reversal_score += 15 if price > ema200 else 0
    reversal_score += 10 if ema20 > ema50 else 0
    reversal_score += 10 if weekly_trend == "BULLISH" else 0
    reversal_score += 15 if 38 <= rsi <= 58 else 0
    reversal_score += 15 if bullish_macd else 0
    reversal_score += 15 if near_support else 0
    reversal_score += 10 if volume_ratio >= 1.2 else 0
    reversal_score += 10 if near_ema20 else 0

    breakout_score = 0
    breakout_score += 20 if breakout else 0
    breakout_score += 15 if weekly_trend == "BULLISH" else 0
    breakout_score += 20 if price > ema20 > ema50 > ema200 else 0
    breakout_score += 10 if 55 <= rsi <= 72 else 0
    breakout_score += 15 if volume_ratio >= 1.5 else 0
    breakout_score += 10 if bullish_macd else 0
    breakout_score += 5 if not_extended else 0
    breakout_score += 5 if atr / price <= 0.05 else 0

    if breakout_score > reversal_score and breakout_score >= 55:
        setup_type = "BREAKOUT"
        entry_low = resistance
        entry_high = resistance + 0.35 * atr
        stop = min(resistance - 1.0 * atr, price - 1.4 * atr)
    elif reversal_score >= 55:
        setup_type = "SUPPORT_REVERSAL"
        entry_low = max(support, price - 0.5 * atr)
        entry_high = price
        stop = min(support - 0.25 * atr, price - 1.4 * atr)
    else:
        setup_type = "NONE"
        entry_low = entry_high = stop = None

    if stop is not None and (stop <= 0 or stop >= entry_low):
        stop = price - 1.5 * atr
    if stop is not None and stop > 0:
        risk = price - stop
        target_1, target_2 = price + 2 * risk, price + 3 * risk
    else:
        target_1 = target_2 = None
    return {
        "setup_type": setup_type,
        "technical_score": max(reversal_score, breakout_score),
        "reversal_score": reversal_score,
        "breakout_score": breakout_score,
        "entry_low": round(entry_low, 2) if entry_low is not None else None,
        "entry_high": round(entry_high, 2) if entry_high is not None else None,
        "stop_loss": round(stop, 2) if stop is not None else None,
        "target_1": round(target_1, 2) if target_1 is not None else None,
        "target_2": round(target_2, 2) if target_2 is not None else None,
    }
