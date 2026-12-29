import pytest

from risk import position_size
from indicators import candles_to_frame, summarize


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
    rows = []
    for i in range(250):
        close = 100 + i * 0.1
        rows.append([i * 60_000, close - 0.05, close + 0.2, close - 0.2,
                     close, 1000 + i, (i + 1) * 60_000 - 1,
                     0, 10, 0, 0, 0])
    frame = candles_to_frame(rows)
    result = summarize(frame)
    assert result["close"] > 100
    assert result["ema20"] > result["ema50"]
    assert result["rsi14"] is not None
    assert result["atr14"] is not None
