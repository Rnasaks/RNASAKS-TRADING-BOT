"""Simple historical research simulation; never submits exchange orders."""
from __future__ import annotations

import pandas as pd


def run_ema_backtest(frame: pd.DataFrame, fast: int = 20, slow: int = 50,
                     fee_rate: float = 0.001, slippage_rate: float = 0.0005) -> dict:
    if fast < 2 or slow <= fast or slow > 200:
        raise ValueError("Require 2 <= fast EMA < slow EMA <= 200")
    if not 0 <= fee_rate < 0.02 or not 0 <= slippage_rate < 0.02:
        raise ValueError("Fee and slippage rates must be between 0 and 2%")
    data = frame.copy()
    data["fast"] = data["close"].ewm(span=fast, adjust=False).mean()
    data["slow"] = data["close"].ewm(span=slow, adjust=False).mean()
    data["position"] = (data["fast"] > data["slow"]).astype(int).shift(1).fillna(0)
    market_returns = data["close"].pct_change().fillna(0)
    turnover = data["position"].diff().abs().fillna(data["position"])
    costs = turnover * (fee_rate + slippage_rate)
    data["strategy_return"] = data["position"] * market_returns - costs
    equity = (1 + data["strategy_return"]).cumprod()
    peak = equity.cummax()
    drawdown = equity / peak - 1
    trades = int(turnover.sum())
    positive = int((data.loc[turnover > 0, "strategy_return"] > 0).sum())
    total_return = float(equity.iloc[-1] - 1) if len(equity) else 0.0
    return {
        "bars": int(len(data)), "trade_events": trades,
        "positive_entry_bars": positive,
        "total_return_pct": total_return * 100,
        "max_drawdown_pct": float(drawdown.min()) * 100 if len(drawdown) else 0.0,
        "fee_rate_pct_per_side": fee_rate * 100,
        "slippage_rate_pct_per_side": slippage_rate * 100,
        "fast_ema": fast, "slow_ema": slow,
        "method": "Long-only EMA regime, next-bar execution assumption; costs applied on position changes",
    }
