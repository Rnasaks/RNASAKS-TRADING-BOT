"""Technical indicators for education and descriptive market context, not trade signals."""
from __future__ import annotations

import pandas as pd


def candles_to_frame(rows: list[list]) -> pd.DataFrame:
    columns = ["open_time", "open", "high", "low", "close", "volume",
               "close_time", "quote_volume", "trades", "taker_buy_base",
               "taker_buy_quote", "ignore"]
    frame = pd.DataFrame(rows, columns=columns)
    for name in ("open", "high", "low", "close", "volume"):
        frame[name] = pd.to_numeric(frame[name], errors="coerce")
    frame["open_time"] = pd.to_numeric(frame["open_time"], errors="coerce")
    frame["close_time"] = pd.to_numeric(frame["close_time"], errors="coerce")
    return frame.dropna(subset=["open", "high", "low", "close", "volume"]).reset_index(drop=True)


def add_indicators(frame: pd.DataFrame) -> pd.DataFrame:
    data = frame.copy()
    close = data["close"]
    data["ema20"] = close.ewm(span=20, adjust=False).mean()
    data["ema50"] = close.ewm(span=50, adjust=False).mean()
    data["ema200"] = close.ewm(span=200, adjust=False).mean()
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1/14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1/14, adjust=False).mean()
    rs = gain / loss.where(loss != 0)
    rsi = 100 - (100 / (1 + rs))
    rsi = rsi.mask((loss == 0) & (gain > 0), 100.0)
    rsi = rsi.mask((loss == 0) & (gain == 0), 50.0)
    data["rsi14"] = rsi
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    data["macd"] = ema12 - ema26
    data["macd_signal"] = data["macd"].ewm(span=9, adjust=False).mean()
    prev_close = close.shift(1)
    tr = pd.concat([
        data["high"] - data["low"],
        (data["high"] - prev_close).abs(),
        (data["low"] - prev_close).abs(),
    ], axis=1).max(axis=1)
    data["atr14"] = tr.ewm(alpha=1/14, adjust=False).mean()
    data["volume_sma20"] = data["volume"].rolling(20).mean()
    return data


def summarize(frame: pd.DataFrame) -> dict:
    data = add_indicators(frame)
    row = data.iloc[-1]
    price = float(row["close"])
    ema20, ema50, ema200 = (float(row[k]) for k in ("ema20", "ema50", "ema200"))
    if price > ema20 > ema50 > ema200:
        trend = "Bullish alignment"
    elif price < ema20 < ema50 < ema200:
        trend = "Bearish alignment"
    else:
        trend = "Mixed / non-aligned"
    rsi = float(row["rsi14"]) if pd.notna(row["rsi14"]) else None
    macd = float(row["macd"]) if pd.notna(row["macd"]) else None
    macd_signal = float(row["macd_signal"]) if pd.notna(row["macd_signal"]) else None
    atr = float(row["atr14"]) if pd.notna(row["atr14"]) else None
    vol_avg = float(row["volume_sma20"]) if pd.notna(row["volume_sma20"]) else None
    now_ms = int(pd.Timestamp.utcnow().timestamp() * 1000)
    candle_complete = int(row["close_time"]) < now_ms
    return {
        "close": price, "trend": trend, "ema20": ema20, "ema50": ema50,
        "ema200": ema200, "rsi14": rsi, "macd": macd,
        "macd_signal": macd_signal, "atr14": atr,
        "volume": float(row["volume"]), "volume_sma20": vol_avg,
        "candle_complete": candle_complete,
    }
