"""Multi-timeframe market scanner. Descriptive context only; never emits trade signals."""
from __future__ import annotations

import asyncio
import time
from typing import Any

from indicators import candles_to_frame, summarize
from market_data import MarketDataError

SCAN_TIMEFRAMES = ("15m", "1h", "4h")
MAX_CONCURRENT_KLINES = 18
KLINE_LIMIT = 250


def _score_snapshot(snapshot: dict[str, Any]) -> int:
    score = 0
    trend = snapshot.get("trend")
    if trend == "Bullish alignment":
        score += 2
    elif trend == "Bearish alignment":
        score -= 2

    macd, signal = snapshot.get("macd"), snapshot.get("macd_signal")
    if macd is not None and signal is not None:
        score += 1 if macd > signal else -1 if macd < signal else 0

    rsi = snapshot.get("rsi14")
    if rsi is not None:
        score += 1 if rsi >= 55 else -1 if rsi <= 45 else 0
    return score


def _label(score: int) -> str:
    if score >= 5:
        return "BULLISH CONTEXT"
    if score <= -5:
        return "BEARISH CONTEXT"
    return "MIXED / NEUTRAL"


async def _scan_symbol(client: Any, symbol: str, semaphore: asyncio.Semaphore) -> dict[str, Any]:
    timeframe_results: dict[str, dict[str, Any]] = {}

    async def scan_timeframe(interval: str) -> tuple[str, dict[str, Any]]:
        async with semaphore:
            rows = await client.klines(symbol, interval, KLINE_LIMIT)
        frame = candles_to_frame(rows)
        now_ms = int(time.time() * 1000)
        # Exclude the currently-forming candle so indicators use closed bars only.
        frame = frame[frame["close_time"] < now_ms].reset_index(drop=True)
        if len(frame) < 205:
            raise MarketDataError(f"Insufficient closed candles for {interval}")
        snapshot = summarize(frame)
        avg_volume = snapshot.get("volume_sma20")
        volume_ratio = (
            float(snapshot["volume"]) / float(avg_volume)
            if avg_volume is not None and float(avg_volume) > 0 else None
        )
        result = {
            "close": float(snapshot["close"]),
            "trend": snapshot["trend"],
            "rsi": snapshot["rsi14"],
            "macd_above_signal": (
                snapshot["macd"] > snapshot["macd_signal"]
                if snapshot["macd"] is not None and snapshot["macd_signal"] is not None else None
            ),
            "volume_ratio": volume_ratio,
            "score": _score_snapshot(snapshot),
            "closed_candles": len(frame),
        }
        return interval, result

    results = await asyncio.gather(
        *(scan_timeframe(interval) for interval in SCAN_TIMEFRAMES),
        return_exceptions=True,
    )
    errors = []
    for interval, result in zip(SCAN_TIMEFRAMES, results):
        if isinstance(result, Exception):
            errors.append(f"{interval}: {result}")
        else:
            timeframe, snapshot = result
            timeframe_results[timeframe] = snapshot

    if not timeframe_results:
        raise MarketDataError("; ".join(errors) or "No timeframe data available")

    score = sum(item["score"] for item in timeframe_results.values())
    return {
        "symbol": symbol,
        "score": score,
        "context": _label(score),
        "timeframes": timeframe_results,
        "partial": bool(errors),
        "errors": errors,
    }


async def run_market_scan(client: Any, limit: int = 50) -> dict[str, Any]:
    """Scan top USDT Spot pairs across 15m, 1h and 4h using closed candles."""
    symbols = await client.top_usdt_symbols(limit)
    semaphore = asyncio.Semaphore(MAX_CONCURRENT_KLINES)
    results = await asyncio.gather(
        *(_scan_symbol(client, symbol, semaphore) for symbol in symbols),
        return_exceptions=True,
    )

    scanned = []
    failures = []
    for symbol, result in zip(symbols, results):
        if isinstance(result, Exception):
            failures.append({"symbol": symbol, "error": str(result)})
        else:
            scanned.append(result)

    scanned.sort(key=lambda item: (abs(item["score"]), item["score"]), reverse=True)
    return {
        "requested": len(symbols),
        "scanned": len(scanned),
        "failed": len(failures),
        "results": scanned,
        "failures": failures,
        "timeframes": SCAN_TIMEFRAMES,
    }
