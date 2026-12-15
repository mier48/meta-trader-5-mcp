import time
from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field

from .api import Registry
from .domain import Row, Symbol
from .indicators import calculate

Frame = Literal[
    "M1",
    "M2",
    "M3",
    "M4",
    "M5",
    "M6",
    "M10",
    "M12",
    "M15",
    "M20",
    "M30",
    "H1",
    "H2",
    "H3",
    "H4",
    "H6",
    "H8",
    "H12",
    "D1",
    "W1",
    "MN1",
]
Size = Annotated[int, Field(ge=1, le=500)]
Offset = Annotated[int, Field(ge=0, le=100000)]


def stamp(row: Row) -> Row:
    return {
        **row,
        **{
            k + "_utc": datetime.fromtimestamp(v, UTC).isoformat()
            for k, v in row.items()
            if k in {"time", "time_done", "time_setup", "time_expiration", "time_update"} and v
        },
    }


def quality(rows: list[Row], frame: str) -> Row:
    unit = {"M": 60, "H": 3600, "D": 86400, "W": 604800}
    step = unit[frame[0]] * int(frame[1:]) if frame != "MN1" else 31 * 86400
    diffs = [b["time"] - a["time"] for a, b in zip(rows, rows[1:], strict=False)]
    age = time.time() - rows[-1]["time"] if rows else None
    return {
        "gaps": sum(v > step for v in diffs),
        "out_of_order": any(v <= 0 for v in diffs),
        "age_seconds": age,
        "stale_or_closed": age is None or age > 2 * step,
        "clock_skew": age is not None and age < 0,
    }


def market(r: Registry) -> None:
    b = r.b

    def search(
        query: Annotated[str, Field(max_length=48)] = "", offset: Offset = 0, limit: Size = 100
    ) -> Row:
        syms = [
            s
            for s in b.call("symbols_get")
            if query.casefold() in s.casefold() and (not r.c.symbols or s in r.c.symbols)
        ]
        return {"items": syms[offset : offset + limit], "total": len(syms)}

    def info(symbol: Symbol) -> Row:
        r.symbol(symbol)
        return stamp(b.call("symbol_info", symbol=symbol))

    def tick(symbol: Symbol) -> Row:
        r.symbol(symbol)
        q = stamp(b.call("symbol_info_tick", symbol=symbol))
        age = time.time() - q["time"]
        return {
            "tick": q,
            "time_basis": "utc",
            "age_seconds": age,
            "clock_skew": age < 0,
            "stale": age > (r.c.limits.age_seconds if r.c.limits else 60),
        }

    def snapshot(symbol: Symbol) -> Row:
        q = tick(symbol)
        i = info(symbol)
        spread = q["tick"]["ask"] - q["tick"]["bid"]
        current = (
            not (q["stale"] or q["clock_skew"])
            and i["trade_mode"] != 0
            and spread >= 0
            and q["tick"]["bid"] > 0
        )
        schedule = r.c.scheduled(symbol, datetime.now(UTC))
        return {
            **q,
            "spread": spread,
            "points": spread / i["point"],
            "trade_mode": i["trade_mode"],
            "market_open_inferred": False
            if schedule is False or i["trade_mode"] == 0
            else True
            if current
            else None,
            "sessions": [v.model_dump(mode="json") for v in r.c.sessions[symbol]]
            if schedule is not None
            else None,
            "reason": "configured_intervals_and_tick"
            if schedule is not None
            else "no_session_table_in_python_api",
        }

    def rates(
        symbol: Symbol,
        frame: Frame = "M5",
        limit: Size = 100,
        offset: Offset = 1,
        start: AwareDatetime | None = None,
        end: AwareDatetime | None = None,
    ) -> Row:
        r.symbol(symbol)
        if start and end and start > end:
            raise ValueError("range")
        if end:
            rows = b.call(
                "rates", symbol=symbol, frame=frame, count=limit, end=int(end.timestamp())
            )
        else:
            rows = b.call("rates", symbol=symbol, frame=frame, count=limit, offset=offset)
        items = [stamp(x) for x in rows if not start or x["time"] >= start.timestamp()]
        return {
            "items": items,
            "time_basis": "utc",
            "quality": quality(items, frame),
            "previous_end": items[0]["time"] - 1 if items else None,
        }

    def ticks(
        symbol: Symbol,
        start: AwareDatetime,
        end: AwareDatetime | None = None,
        limit: Size = 100,
        offset: Annotated[int, Field(ge=0, le=5000)] = 0,
    ) -> Row:
        r.symbol(symbol)
        if end and start > end:
            raise ValueError("range")
        data = b.call("ticks", symbol=symbol, start=int(start.timestamp()), count=offset + limit)
        return {
            "items": [
                stamp(x)
                for x in data[offset:]
                if start.timestamp() <= x["time_msc"] / 1000
                and (not end or x["time_msc"] <= end.timestamp() * 1000)
            ],
            "next_offset": offset + limit if len(data) == offset + limit else None,
            "time_basis": "utc",
        }

    def indicators(
        symbol: Symbol,
        frame: Frame = "M5",
        period: Annotated[int, Field(ge=2, le=100)] = 14,
        bars: Annotated[int, Field(ge=34, le=2000)] = 250,
    ) -> Row:
        r.symbol(symbol)
        rows = b.call("rates", symbol=symbol, frame=frame, count=bars, offset=1)
        return {**calculate(rows, period), "quality": quality(rows, frame)}

    for key in ["list_symbols", "search_symbols"]:
        r.add("market", key, "Filter visible symbol names, case-insensitive, paged.", search)
    for key in ["symbol_info", "contract_specifications"]:
        r.add("market", "get_" + key, "Contract details, limits and flags.", info)
    for key in ["get_spread", "get_market_snapshot", "get_trading_sessions", "is_market_open"]:
        r.add(
            "market",
            key,
            "Quote and inferred availability. Exact sessions unavailable in MT5 Python.",
            snapshot,
            "inferred",
        )
    r.add("market", "get_tick", "Latest MT5 quote with age.", tick, "mt5+calculated")
    r.add(
        "market",
        "get_rates",
        "Ascending bars. Default excludes current bar. end selects backward pages.",
        rates,
        "mt5+calculated",
    )
    r.add("market", "get_ticks", "Forward UTC tick page. Reuse start with next_offset.", ticks)
    r.add(
        "analytics",
        "get_indicators",
        "Closed-bar SMA EMA RSI MACD ATR Bollinger ADX VWAP Stochastic Donchian volatility and UTC session range.",
        indicators,
        "calculated",
    )
