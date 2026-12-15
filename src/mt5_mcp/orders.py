"""Normalize MqlTradeRequest fields from a typed intent and a fresh snapshot."""

from .domain import Broker, Proposal, Row, Settings
from .risk import Snapshot, assess, calc, finite, grid, require


def filling(info: Row, p: Proposal, pending: bool) -> int:
    if pending:
        require(p.filling in ("return", "auto"), "pending_return")
        return 2
    mode = info["trade_exemode"]
    options = {
        k: v
        for k, v in (("fok", 0), ("ioc", 1))
        if mode in (0, 1) or info["filling_mode"] & (1 << v)
    }
    if mode != 2:
        options["return"] = 2
    require(options and (p.filling == "auto" or p.filling in options), "unsupported_filling")
    return options[p.filling] if p.filling != "auto" else next(iter(options.values()))


def quote(b: Broker, c: Settings, s: Snapshot, symbol: str) -> tuple[Row, Row]:
    info = b.call("symbol_info", symbol=symbol)
    tick = b.call("symbol_info_tick", symbol=symbol)
    age = s.now.timestamp() - tick["time"]
    require(-1 <= age <= (c.limits.age_seconds if c.limits else 60), "stale_quote")
    require(
        finite(tick["ask"]) >= finite(tick["bid"]) > 0
        and finite(info["point"]) > 0
        and info["trade_mode"] != 0,
        "market_unavailable",
    )
    return info, tick


def plan(b: Broker, c: Settings, s: Snapshot, p: Proposal, *, validate: bool = True) -> Row:
    symbol = p.symbol
    require(not c.symbols or symbol in c.symbols, "symbol_denied")
    pending_edit = p.action in ("modify_pending_order", "cancel_order")
    book = s.orders if pending_edit else s.positions
    target = next((x for x in book if x["ticket"] == p.ticket and x["symbol"] == symbol), {})
    if p.ticket:
        require(target, "ticket_missing")
    if p.action == "cancel_order":
        return {
            "request": {"action": 8, "order": p.ticket, "symbol": symbol},
            "reduction": True,
            "risk": {},
        }
    close = p.action in ("close_position", "partial_close_position")
    edit = p.action.startswith("modify")
    info, tick = quote(b, c, s, symbol)
    limits = c.limits
    if not close:
        require(c.scheduled(symbol, s.now) is not False, "outside_session")
    if limits:
        require(p.deviation <= limits.deviation, "deviation")
        if not close:
            require(
                tick["ask"] - tick["bid"] <= limits.spread_points * info["point"] + 1e-12, "spread"
            )
    typ = (
        int(target["type"])
        if target
        else 2 * ["market", "limit", "stop", "stop_limit"].index(p.kind) + int(p.side == "sell")
    )
    require(0 <= typ <= 7 and (not target or pending_edit == (typ >= 2)), "unsupported_type")
    if close:
        typ = 1 - typ
    pending = typ >= 2
    buy = typ % 2 == 0
    direction = 1 if buy else -1
    price = tick["ask"] if buy else tick["bid"]
    other = tick["bid"] if buy else tick["ask"]
    v = float(p.volume or target.get("volume_current") or target["volume"])
    require(
        info["volume_min"] <= v <= info["volume_max"] and grid(v, info["volume_step"]),
        "volume_grid",
    )
    if close:
        require(
            v <= target["volume"]
            and (
                not p.volume
                or v < target["volume"]
                and target["volume"] - v + 1e-10 >= info["volume_min"]
            ),
            "close_volume",
        )
    elif not edit:
        require(info["trade_mode"] in (4, 1 if buy else 2), "direction_disabled")
        require(info["order_mode"] & (1 << (typ // 2)), "order_type_denied")
        if info.get("volume_limit", 0) > 0:
            allocated = sum(
                item["volume_current"] if "volume_current" in item else item["volume"]
                for item in s.positions + s.orders
                if item["symbol"] == symbol and item["type"] % 2 == typ % 2
            )
            require(allocated + v <= info["volume_limit"], "directional_volume")
        if s.account["margin_mode"] != 2:
            require(
                not any(x["symbol"] == symbol for x in s.positions + s.orders), "netting_conflict"
            )
    req: Row = dict(symbol=symbol)
    entry = p.price or (target["price_open"] if pending else price)
    stoplimit = p.stoplimit or target.get("price_stoplimit", 0.0)
    dist = max(info["trade_stops_level"], info["trade_freeze_level"] if edit else 0) * info["point"]
    if pending:
        sign = -1 if typ in (2, 3) else 1
        require(
            (entry - price) * direction * sign > 0 and abs(entry - price) >= dist, "pending_price"
        )
        expires = (
            int(p.expiration.timestamp()) if p.expiration else target.get("time_expiration", 0)
        )
        time_type = 2 if p.expiration else target.get("type_time", 0)
        if time_type in (2, 3):
            require(expires > s.now.timestamp(), "expiration")
        require(
            info["expiration_mode"] & (1 << time_type)
            and (not expires or expires > s.now.timestamp()),
            "expiration",
        )
        req.update(type_time=time_type, expiration=expires, price=entry)
        if typ >= 6:
            require(stoplimit > 0 and (entry - stoplimit) * direction >= 0, "stoplimit")
            req["stoplimit"] = stoplimit
            entry = stoplimit
        else:
            require(not stoplimit, "unexpected_stoplimit")
    if edit:
        req.update(action=7 if pending else 6)
        req["order" if pending else "position"] = p.ticket
    else:
        req.update(
            action=5 if pending else 1,
            volume=v,
            type=typ,
            type_filling=filling(info, p, pending),
            deviation=p.deviation,
        )
        if not pending and info["trade_exemode"] != 2:
            req["price"] = price
        if close:
            req["position"] = p.ticket
    risk: Row = {}
    if not close:
        sl = p.sl or target.get("sl", 0.0)
        tp = p.tp or target.get("tp", 0.0)
        ref = entry if pending else other
        require(
            sl
            and tp
            and (ref - sl) * direction > 0
            and (tp - ref) * direction > 0
            and min(abs(ref - sl), abs(tp - ref)) >= dist,
            "stops",
        )
        require(info["order_mode"] & 16 and info["order_mode"] & 32, "protection_disabled")
        req.update(sl=sl, tp=tp)
        for k in ("sl", "tp", "price", "stoplimit"):
            if k in req:
                require(grid(req[k], info["trade_tick_size"]), "price_grid")
        margin = 0.0 if p.action == "modify_position" else calc(b, symbol, buy, v, entry)
        if validate:
            risk = assess(b, c, s, p, entry, buy, v, sl, tp, margin, info)
        else:
            risk = dict(
                margin=margin,
                loss=-calc(b, symbol, buy, v, entry, sl),
                reward=calc(b, symbol, buy, v, entry, tp),
            )
    return dict(
        request=req,
        reduction=close,
        risk=risk,
        buy=buy,
        quote=price,
        tolerance=p.deviation * info["point"],
        spread=limits.spread_points * info["point"]
        if limits and not close
        else tick["ask"] - tick["bid"] + 1e-10,
    )
