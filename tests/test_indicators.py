import pytest

from mt5_mcp.indicators import calculate
from mt5_mcp.market import quality


def test_series():
    rows = [
        dict(time=i * 60, high=i + 2, low=i, close=i + 1, tick_volume=1, real_volume=0)
        for i in range(1, 51)
    ]
    x = calculate(rows, 14)
    assert x["sma"] == x["vwap"] == 44.5 and x["ema"] == pytest.approx(44.5)
    assert x["rsi"] == x["adx"] == 100 and x["atr"] == 2
    assert x["macd"]["line"] == pytest.approx(7)
    assert x["volume"] == "tick_volume"
    assert quality(rows[:2] + rows[3:], "M1")["gaps"] == 1
    with pytest.raises(ValueError):
        calculate(rows[:10], 14)
    with pytest.raises(ValueError):
        calculate(rows[::-1], 14)
    for row in rows:
        row.update(close=1, high=1, low=1, real_volume=1)
    x = calculate(rows, 14)
    assert x["rsi"] == 50 and x["historical_volatility"] == 0 and x["volume"] == "real_volume"
