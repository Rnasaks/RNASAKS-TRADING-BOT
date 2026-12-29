"""Read-only Binance Spot market data. No signed/private/order endpoints exist here."""
from __future__ import annotations

import asyncio
import time
from typing import Any

import httpx

VALID_INTERVALS = {"5m", "15m", "1h", "4h", "1d"}


class MarketDataError(RuntimeError):
    pass


class BinancePublicClient:
    def __init__(self, base_url: str, timeout: float = 12.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        url = f"{self.base_url}{path}"
        last_error: Exception | None = None
        for attempt in range(3):
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    response = await client.get(url, params=params or {})
                    if response.status_code in (418, 429):
                        raise MarketDataError(f"Binance rate limit response: HTTP {response.status_code}")
                    response.raise_for_status()
                    return response.json()
            except MarketDataError:
                raise
            except (httpx.HTTPError, ValueError) as exc:
                last_error = exc
                if attempt < 2:
                    await asyncio.sleep(0.5 * (2 ** attempt))
        raise MarketDataError(f"Public market-data request failed: {last_error}") from last_error

    async def ticker(self, symbol: str = "BTCUSDT") -> dict[str, Any]:
        symbol = _validate_symbol(symbol)
        data = await self._get("/api/v3/ticker/24hr", {"symbol": symbol})
        return {
            "symbol": data["symbol"],
            "last_price": float(data["lastPrice"]),
            "price_change_percent": float(data["priceChangePercent"]),
            "high_24h": float(data["highPrice"]),
            "low_24h": float(data["lowPrice"]),
            "volume_24h": float(data["volume"]),
            "quote_volume_24h": float(data["quoteVolume"]),
            "retrieved_at": int(time.time()),
        }

    async def top_usdt_symbols(self, limit: int = 50) -> list[str]:
        """Return the highest quote-volume actively trading Spot USDT pairs."""
        if not 1 <= limit <= 100:
            raise ValueError("Scanner limit must be between 1 and 100")
        exchange_info, tickers = await asyncio.gather(
            self._get("/api/v3/exchangeInfo"),
            self._get("/api/v3/ticker/24hr"),
        )
        eligible = {
            item["symbol"]
            for item in exchange_info.get("symbols", [])
            if item.get("status") == "TRADING"
            and item.get("quoteAsset") == "USDT"
            and item.get("isSpotTradingAllowed", False)
            and item.get("symbol", "").isalnum()
        }
        ranked = [
            (item["symbol"], float(item.get("quoteVolume", 0)))
            for item in tickers
            if item.get("symbol") in eligible
        ]
        ranked.sort(key=lambda item: item[1], reverse=True)
        symbols = [symbol for symbol, quote_volume in ranked if quote_volume > 0][:limit]
        if not symbols:
            raise MarketDataError("Binance returned no eligible USDT Spot pairs")
        return symbols

    async def klines(self, symbol: str = "BTCUSDT", interval: str = "1h", limit: int = 250) -> list[list[Any]]:
        symbol = _validate_symbol(symbol)
        if interval not in VALID_INTERVALS:
            raise ValueError(f"Unsupported timeframe. Use one of: {', '.join(sorted(VALID_INTERVALS))}")
        if not 50 <= limit <= 1000:
            raise ValueError("Kline limit must be between 50 and 1000")
        rows = await self._get("/api/v3/klines", {"symbol": symbol, "interval": interval, "limit": limit})
        if not isinstance(rows, list) or not rows:
            raise MarketDataError("Binance returned no candle data")
        return rows


def _validate_symbol(symbol: str) -> str:
    cleaned = symbol.strip().upper()
    if not cleaned.isalnum() or not 5 <= len(cleaned) <= 20:
        raise ValueError("Invalid trading symbol")
    return cleaned
