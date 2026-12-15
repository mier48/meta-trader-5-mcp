from collections import defaultdict
from datetime import UTC, datetime, timedelta

from pydantic import AwareDatetime, PositiveInt

from .api import Registry
from .domain import Row, Symbol, account
from .market import Offset, Size, stamp


def net(x: Row) -> float:
    return sum(float(x.get(k, 0)) for k in ("profit", "swap", "commission", "fee"))


def closed(deals: list[Row], opened: set[int]) -> list[Row]:
    groups: dict[int, list[Row]] = defaultdict(list)
    for d in deals:
        if d["type"] in (0, 1) and d["position_id"] not in opened:
            groups[d["position_id"]].append(d)
    return [
        {
            "position_id": key,
            "net": sum(map(net, rows)),
            "symbol": rows[0]["symbol"],
            "time": max(r["time"] for r in rows),
            "deals": len(rows),
        }
        for key, rows in groups.items()
        if {0, 1} <= {r["entry"] for r in rows}
        or (0 in [r["entry"] for r in rows] and rows[-1]["entry"] == 3)
    ]


def stats(trades: list[Row]) -> Row:
    wins = sum(t["net"] > 0 for t in trades)
    losses = sum(t["net"] < 0 for t in trades)
    return {
        "closed": len(trades),
        "wins": wins,
        "losses": losses,
        "net": sum(t["net"] for t in trades),
        "win_rate": wins / len(trades) if trades else None,
    }


def exposure(pos: list[Row], orders: list[Row]) -> Row:
    totals: dict[str, Row] = {}
    for x in pos + orders:
        v = float(x["volume_current"] if "volume_current" in x else x["volume"])
        s = totals.setdefault(x["symbol"], dict(gross_lots=0.0, signed_lots=0.0, pending_lots=0.0))
        s["gross_lots"] += v
        s["signed_lots"] += v * (-1 if x["type"] % 2 else 1)
        if "volume_current" in x:
            s["pending_lots"] += v
    return {"symbols": totals, "positions": len(pos), "pending": len(orders)}


def portfolio(r: Registry) -> None:
    b = r.b

    def book(which: str, symbol: str | None) -> list[Row]:
        if symbol:
            r.symbol(symbol)
        account(b, r.c)
        return [x for x in b.call(which + "_get") if not symbol or x["symbol"] == symbol]

    def positions(symbol: Symbol | None = None, offset: Offset = 0, limit: Size = 100) -> Row:
        return {"items": list(map(stamp, book("positions", symbol)[offset : offset + limit]))}

    def orders(symbol: Symbol | None = None, offset: Offset = 0, limit: Size = 100) -> Row:
        return {"items": list(map(stamp, book("orders", symbol)[offset : offset + limit]))}

    def single(which: str, ticket: int) -> Row:
        for x in book(which, None):
            if x["ticket"] == ticket:
                return stamp(x)
        raise ValueError("ticket_missing")

    def position(ticket: PositiveInt) -> Row:
        return single("positions", ticket)

    def order(ticket: PositiveInt) -> Row:
        return single("orders", ticket)

    def summary() -> Row:
        return exposure(book("positions", None), book("orders", None))

    def history(which: str, start: datetime | None, end: datetime | None) -> list[Row]:
        account(b, r.c)
        end = end or datetime.now(UTC)
        start = start or end - timedelta(days=30)
        if end < start or end - start > timedelta(days=366):
            raise ValueError("history_range")
        rows: list[Row] = b.call(
            "history_" + which + "_get", start=int(start.timestamp()), end=int(end.timestamp())
        )
        return rows

    def deals(
        start: AwareDatetime | None = None,
        end: AwareDatetime | None = None,
        offset: Offset = 0,
        limit: Size = 100,
    ) -> Row:
        return {"items": list(map(stamp, history("deals", start, end)[offset : offset + limit]))}

    def past(
        start: AwareDatetime | None = None,
        end: AwareDatetime | None = None,
        offset: Offset = 0,
        limit: Size = 100,
    ) -> Row:
        return {"items": list(map(stamp, history("orders", start, end)[offset : offset + limit]))}

    def trades(
        start: AwareDatetime | None = None,
        end: AwareDatetime | None = None,
        offset: Offset = 0,
        limit: Size = 100,
    ) -> Row:
        items = closed(
            history("deals", start, end), {p["identifier"] for p in book("positions", None)}
        )
        return {
            "items": list(map(stamp, items[offset : offset + limit])),
            "statistics": stats(items),
        }

    def statistics(start: AwareDatetime | None = None, end: AwareDatetime | None = None) -> Row:
        data: Row = trades(start, end)["statistics"]
        return data

    r.add("portfolio", "get_positions", "List open positions by symbol.", positions)
    r.add("portfolio", "get_position", "Look up open position by ticket.", position)
    r.add("portfolio", "get_orders", "List working orders.", orders)
    r.add("portfolio", "get_order", "Look up working order by ticket.", order)
    r.add("portfolio", "get_history_orders", "Order history in UTC, default last 30 days.", past)
    r.add("portfolio", "get_history_deals", "Deal history in UTC, default last 30 days.", deals)
    r.add(
        "portfolio",
        "get_closed_trades",
        "Fully closed positions with observed opening and exit.",
        trades,
        "calculated",
    )
    for group in ("account", "trading"):
        r.add(
            "account" if group == "account" else "portfolio",
            "get_" + group + "_statistics",
            "Statistics of completed positions within window.",
            statistics,
            "calculated",
        )
    for name in ("exposure", "portfolio_summary"):
        r.add(
            "portfolio",
            "get_" + name,
            "Gross and signed lots by symbol, including pending orders.",
            summary,
            "calculated",
        )
