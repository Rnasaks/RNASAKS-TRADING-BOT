import pytest

from risk import position_size
from indicators import candles_to_frame, summarize
from paper import open_trade, close_trade, list_trades
from backtest import run_ema_backtest


def sample_frame(n=250):
    rows = []
    for i in range(n):
        close = 100 + i * 0.1
        rows.append([i * 60_000, close - 0.05, close + 0.2, close - 0.2,
                     close, 1000 + i, (i + 1) * 60_000 - 1,
                     0, 10, 0, 0, 0])
    return candles_to_frame(rows)


def test_position_size_calculation():
    result = position_size(10_000, 0.5, 100, 95, 1.0)
    assert result["risk_amount"] == 50
    assert result["units"] == 10
    assert result["notional"] == 1000


def test_risk_ceiling_is_enforced():
    with pytest.raises(ValueError):
        position_size(10_000, 1.5, 100, 95, 1.0)


def test_entry_and_stop_must_differ():
    with pytest.raises(ValueError):
        position_size(10_000, 0.5, 100, 100, 1.0)


def test_candle_frame_and_summary():
    result = summarize(sample_frame())
    assert result["close"] > 100
    assert result["ema20"] > result["ema50"]
    assert result["rsi14"] is not None
    assert result["atr14"] is not None


def test_paper_trade_is_simulated_and_costed(tmp_path):
    db = str(tmp_path / "paper.sqlite3")
    trade_id = open_trade(db, "BTCUSDT", "LONG", 100, 95, 1, 10_000, 1.0)
    result = close_trade(db, trade_id, 110)
    assert result["gross_pnl"] == 10
    assert result["fees"] > 0
    assert result["net_pnl"] < result["gross_pnl"]
    assert list_trades(db)[0]["status"] == "CLOSED"


def test_paper_trade_risk_limit_rejects(tmp_path):
    with pytest.raises(ValueError):
        open_trade(str(tmp_path / "paper.sqlite3"), "BTCUSDT", "LONG",
                   100, 90, 2, 10_000, 1.0)


def test_paper_trade_rejects_wrong_stop_side(tmp_path):
    with pytest.raises(ValueError):
        open_trade(str(tmp_path / "paper.sqlite3"), "BTCUSDT", "LONG",
                   100, 105, 0.1, 10_000, 1.0)


def test_backtest_returns_drawdown_and_cost_assumptions():
    result = run_ema_backtest(sample_frame(), 10, 30)
    assert result["bars"] == 250
    assert "max_drawdown_pct" in result
    assert result["fee_rate_pct_per_side"] > 0
