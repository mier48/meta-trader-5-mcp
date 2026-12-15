"""Deterministic policy. All exposure limits are monetary loss to stop in deposit currency."""

import math
import statistics
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from .domain import Broker, Limits, Proposal, Row, Settings, net
from .indicators import returns

PRAGUE = ZoneInfo("Europe/Prague")


def require(condition: object, code: str) -> None:
    if not condition:
        raise ValueError(code)


def finite(x: object) -> float:
    require(type(x) in (float, int) and math.isfinite(float(str(x))), "non_finite")
    return float(str(x))


def grid(value: float, step: float) -> bool:
    return step > 0 and Decimal(str(value)) % Decimal(str(step)) == 0


@dataclass
class Snapshot:
    now: datetime
    account: Row
    positions: list[Row]
    orders: list[Row]
    deals: list[Row]
    requests: int = 0
    reserved: float = 0.0


def ledger(c: Settings, s: Snapshot) -> Row:
    require(c.inception and c.inception <= s.now and c.initial, "baseline_required")
    assert c.initial and c.inception
    tz = PRAGUE if c.profile else UTC
    today = s.now.astimezone(tz).date().isoformat()
    daily: dict[str, float] = {}
    balance = peak = eod = midnight = c.initial
    trades = streak = 0
    last_loss: float | None = None
    days = set()
    previous = ""
    for d in sorted(s.deals, key=lambda x: (x.get("time_msc", x["time"] * 1000), x["ticket"])):
        require(c.inception.timestamp() <= d["time"] <= s.now.timestamp() + 1, "history_clock")
        day = datetime.fromtimestamp(d["time"], tz).date().isoformat()
        require(d["type"] in (0, 1, 7, 8, 9, 10), "unclassified_cash_flow")
        if previous and previous != day:
            eod = max(eod, balance)
        previous = day
        pnl = finite(net(d))
        balance += pnl
        peak = max(peak, balance)
        daily[day] = daily.get(day, 0.0) + pnl
        if day < today:
            midnight = balance
        if d["type"] in (0, 1):
            if d["entry"] in (0, 2):
                days.add(day)
                trades += int(day == today)
            if d["entry"] in (1, 2, 3):
                if pnl < 0:
                    last_loss = d["time"]
                    if day == today:
                        streak += 1
                elif day == today:
                    streak = 0
    if previous < today:
        eod = max(eod, balance)
    require(abs(balance - finite(s.account["balance"])) < 0.005, "history_mismatch")
    return dict(
        today=today,
        midnight=midnight,
        peak=peak,
        eod=eod,
        days=len(days),
        daily=daily,
        streak=streak,
        last_loss=last_loss,
        trades=trades,
    )


def calc(
    b: Broker, symbol: str, buy: bool, volume: float, price: float, exit_price: float | None = None
) -> float:
    kw = dict(symbol=symbol, side=int(not buy), volume=float(volume), price=float(price))
    if exit_price is None:
        return finite(b.call("order_calc_margin", **kw))
    return finite(b.call("order_calc_profit", **kw, exit=float(exit_price)))


def cost(limits: Limits, volume: float) -> float:
    return (limits.commission_lot + limits.swap_lot) * volume


def exposure_risk(b: Broker, c: Settings, s: Snapshot, p: Proposal, limits: Limits) -> Row:
    risks: dict[str, float] = {}
    for x in s.positions + s.orders:
        pending = "volume_current" in x
        if p.ticket == x["ticket"] and pending == (p.action == "modify_pending_order"):
            continue
        symbol = x["symbol"]
        require(symbol in c.symbols and x["sl"] > 0, "unbounded_portfolio")
        v = x["volume_current"] if pending else x["volume"]
        entry = x["price_open"] if pending else x["price_current"]
        if pending and x.get("price_stoplimit"):
            entry = x["price_stoplimit"]
        require(0 <= x["type"] <= 7 and finite(v) > 0, "unbounded_portfolio")
        if not pending:
            tick = b.call("symbol_info_tick", symbol=symbol)
            require(-1 <= s.now.timestamp() - tick["time"] <= limits.age_seconds, "stale_exposure")
            require(finite(tick["ask"]) >= finite(tick["bid"]) > 0, "invalid_quote")
            mark = tick["bid"] if x["type"] == 0 else tick["ask"]
            entry = max(entry, mark) if x["type"] == 0 else min(entry, mark)
        stop = calc(b, symbol, x["type"] % 2 == 0, v, entry, x["sl"])
        require(stop < 0, "stop_invalid")
        risks[symbol] = risks.get(symbol, 0) + abs(stop) + cost(limits, v)
    return risks


def correlated(b: Broker, risks: Row, symbol: str, threshold: float) -> float:
    if not risks:
        return 0.0

    def series(name: str) -> dict[int, float]:
        bars = b.call("rates", symbol=name, frame="H1", count=121, offset=1)
        return dict(zip([x["time"] for x in bars[1:]], returns(bars), strict=True))

    base = series(symbol)
    total = 0.0
    for name, value in risks.items():
        other = base if name == symbol else series(name)
        times = sorted(base.keys() & other.keys())
        if len(times) < 30:
            total += value
        else:
            try:
                rho = statistics.correlation([base[t] for t in times], [other[t] for t in times])
            except statistics.StatisticsError:
                rho = 1.0
            if abs(rho) >= threshold:
                total += value
    return total


def assess(
    b: Broker,
    c: Settings,
    s: Snapshot,
    p: Proposal,
    entry: float,
    buy: bool,
    v: float,
    sl: float,
    tp: float,
    margin: float,
    info: Row,
) -> Row:
    limits = c.limits
    if not limits or not c.initial:
        raise ValueError("limits_required")
    d = ledger(c, s)
    a = s.account
    require(s.now.hour in limits.hours_utc, "hours")
    require(d["trades"] + len(s.orders) + int(p.action == "open") <= limits.trades, "trade_limit")
    require(d["streak"] < limits.loss_streak, "loss_streak")
    require(
        d["last_loss"] is None or s.now.timestamp() - d["last_loss"] >= limits.cooldown_seconds,
        "cooldown",
    )
    require(
        len(s.orders) + len(s.positions) + int(p.action == "open") <= limits.positions,
        "position_limit",
    )
    require(v <= limits.volume and finite(a["leverage"]) <= limits.leverage, "volume_or_leverage")
    pending_margin = 0.0
    for order in s.orders:
        if p.action == "modify_pending_order" and order["ticket"] == p.ticket:
            continue
        hold = calc(
            b,
            order["symbol"],
            order["type"] % 2 == 0,
            order["volume_current"],
            order.get("price_stoplimit") or order["price_open"],
        )
        require(hold >= 0, "margin")
        pending_margin += hold
    require(
        margin >= 0 and finite(a["margin_free"]) - margin - pending_margin >= limits.free_margin,
        "margin",
    )
    require(sl > 0 and tp > 0, "protection_required")
    worst = entry + (1 if buy else -1) * limits.deviation * info["point"]
    loss = -calc(b, p.symbol, buy, v, worst, sl)
    reward = calc(b, p.symbol, buy, v, worst, tp)
    require(loss > 0 and reward > 0, "invalid_levels")
    risk = loss + cost(limits, v)
    if p.action == "modify_position":
        original = next(x for x in s.positions if x["ticket"] == p.ticket)
        from_open = -calc(b, p.symbol, buy, v, original["price_open"], sl) + cost(limits, v)
        require(from_open <= limits.trade, "trade_risk")
    rr = (reward - cost(limits, v)) / risk
    require(rr >= limits.min_rr, "reward_ratio")
    require(risk <= limits.trade, "trade_risk")
    existing = exposure_risk(b, c, s, p, limits)
    total = risk + sum(existing.values()) + s.reserved
    require(total <= limits.gross, "gross")
    require(risk + existing.get(p.symbol, 0) <= limits.per_symbol, "per_symbol")
    require(
        risk
        + sum(value for name, value in existing.items() if c.symbols[name] == c.symbols[p.symbol])
        <= limits.per_class,
        "per_class",
    )
    require(
        risk + correlated(b, existing, p.symbol, limits.correlation) <= limits.correlated_risk,
        "correlation",
    )
    daily_floor = d["midnight"] - limits.daily
    floor = (d["peak"] if limits.trailing else c.initial) - limits.drawdown
    projected = finite(a["equity"]) - total
    require(projected > daily_floor, "daily_loss")
    require(projected > floor, "drawdown")
    return dict(
        loss=risk,
        costs=cost(limits, v),
        reward_ratio=rr,
        margin=margin,
        pending_margin=pending_margin,
        portfolio_loss=total,
        projected=projected,
        daily_floor=daily_floor,
        floor=floor,
    )
