import asyncio

from scanner import run_market_scan


class FakeMarketClient:
    async def top_usdt_symbols(self, limit):
        assert limit == 1
        return ["TESTUSDT"]

    async def klines(self, symbol, interval, limit):
        assert symbol == "TESTUSDT"
        assert interval in {"15m", "1h", "4h"}
        assert limit == 250
        rows = []
        base_time = 1_700_000_000_000
        for index in range(250):
            close = 100.0 + index
            rows.append([
                base_time + index * 60_000,
                str(close - 0.5),
                str(close + 1.0),
                str(close - 1.0),
                str(close),
                "100",
                base_time + index * 60_000 + 59_999,
                "10000",
                10,
                "50",
                "5000",
                "0",
            ])
        return rows


def test_scan_uses_all_three_timeframes_and_closed_candles():
    report = asyncio.run(run_market_scan(FakeMarketClient(), limit=1))

    assert report["requested"] == 1
    assert report["scanned"] == 1
    assert report["failed"] == 0
    result = report["results"][0]
    assert set(result["timeframes"]) == {"15m", "1h", "4h"}
    assert result["score"] > 0
    assert result["context"] == "MIXED / NEUTRAL" or result["context"] == "BULLISH CONTEXT"
    assert all(item["closed_candles"] == 250 for item in result["timeframes"].values())


def test_scan_score_labels_are_descriptive():
    from scanner import _label

    assert _label(5) == "BULLISH CONTEXT"
    assert _label(-5) == "BEARISH CONTEXT"
    assert _label(0) == "MIXED / NEUTRAL"
