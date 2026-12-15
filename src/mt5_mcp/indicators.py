"""Pure calculations on ascending OHLCV bars."""

import math
import statistics as st
from collections.abc import Sequence

from .domain import Row


def smooth(x: list[float], n: int, wilder: bool = False) -> list[float]:
    if len(x) < n:
        raise ValueError("warmup")
    k = 1 / n if wilder else 2 / (n + 1)
    y = [st.fmean(x[:n])]
    for v in x[n:]:
        y.append(y[-1] + k * (v - y[-1]))
    return y


def returns(bars: Sequence[Row]) -> list[float]:
    return [math.log(b["close"] / a["close"]) for a, b in zip(bars, bars[1:], strict=False)]


def calculate(rows: list[Row], n: int) -> Row:
    if len(rows) < max(34, 2 * n, n + 2):
        raise ValueError("warmup")
    if any(b["time"] <= a["time"] for a, b in zip(rows, rows[1:], strict=False)):
        raise ValueError("unsorted")
    h, lows, c = ([float(r[k]) for r in rows] for k in ("high", "low", "close"))
    if not all(math.isfinite(x) and x > 0 for x in h + lows + c) or any(
        not a <= b <= d for a, b, d in zip(lows, c, h, strict=True)
    ):
        raise ValueError("invalid_bar")
    tr, plus, minus, gain, loss = [], [], [], [], []
    for i in range(1, len(c)):
        up, down = h[i] - h[i - 1], lows[i - 1] - lows[i]
        tr.append(max(h[i], c[i - 1]) - min(lows[i], c[i - 1]))
        plus.append(up if up > max(0, down) else 0.0)
        minus.append(down if down > max(0, up) else 0.0)
        gain.append(max(0.0, c[i] - c[i - 1]))
        loss.append(max(0.0, c[i - 1] - c[i]))
    g, d = (smooth(v, n, True)[-1] for v in (gain, loss))
    dx = [
        100 * abs(p - m) / (p + m) if p + m else 0.0
        for p, m in zip(smooth(plus, n, True), smooth(minus, n, True), strict=True)
    ]
    macd = [a - b for a, b in zip(smooth(c, 12)[14:], smooth(c, 26), strict=True)]
    signal = smooth(macd, 9)[-1]
    mean = st.fmean(c[-n:])
    width = 2 * st.pstdev(c[-n:])
    volume = "real_volume" if all(r.get("real_volume", 0) > 0 for r in rows[-n:]) else "tick_volume"
    vs = [float(r[volume]) for r in rows[-n:]]
    if any(v < 0 or not math.isfinite(v) for v in vs):
        raise ValueError("invalid_volume")
    weighted = sum((h[i] + lows[i] + c[i]) * vs[i] / 3 for i in range(-n, 0))
    k = []
    for end in range(len(c) - 2, len(c) + 1):
        lo, hi = min(lows[end - n : end]), max(h[end - n : end])
        k.append(100 * (c[end - 1] - lo) / (hi - lo) if hi > lo else 50.0)
    day = rows[-1]["time"] // 86400
    session = [r for r in rows if r["time"] // 86400 == day]
    return dict(
        sma=mean,
        ema=smooth(c, n)[-1],
        rsi=100 * g / (g + d) if g + d else 50.0,
        atr=smooth(tr, n, True)[-1],
        adx=smooth(dx, n, True)[-1],
        macd={"line": macd[-1], "signal": signal, "histogram": macd[-1] - signal},
        bollinger=[mean - width, mean, mean + width],
        vwap=weighted / sum(vs) if sum(vs) else None,
        volume=volume,
        stochastic={"k": k[-1], "d": st.fmean(k)},
        donchian=[min(lows[-n:]), max(h[-n:])],
        historical_volatility=st.stdev(returns(rows[-n - 1 :])),
        session_utc={
            "high": max(r["high"] for r in session),
            "low": min(r["low"] for r in session),
            "bars": len(session),
        },
        bars=len(rows),
        period=n,
    )
