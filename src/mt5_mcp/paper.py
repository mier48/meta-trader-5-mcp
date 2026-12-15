"""Persistent paper ledger. The input adapter is used exclusively for read-only prices and estimates."""

from collections.abc import Callable
from datetime import datetime
from typing import Any

from .domain import Broker, Row, Settings, account
from .risk import calc, cost, require
from .store import Store, digest


class Paper:
    def __init__(self, source: Broker, c: Settings, store: Store, clock: Callable[[], datetime]):
        require(c.mode == "PAPER_TRADING", "paper_only")
        self.source, self.c, self.store, self.clock = source, c, store, clock
        self.scope = digest([c.login, c.server, "paper"])

    def state(self) -> Row:
        with self.store.lock:
            for e in reversed(self.store.verify()):
                if e["kind"] == "paper" and e["account"] == self.scope:
                    state: Row = e["ledger"]
                    return state
        return dict(balance=self.c.initial, positions=[], orders=[], deals=[], history=[])

    def call(self, method: str, **p: Any) -> Any:
        if method not in {
            "account_info",
            "positions_get",
            "orders_get",
            "history_orders_get",
            "history_deals_get",
            "order_check",
        }:
            return self.source.call(method, **p)
        if method == "order_check":
            return {"retcode": 0, "source": "paper_local_only"}
        data = self.state()
        if method.startswith("history"):
            return [
                x
                for x in data["deals" if "deals" in method else "history"]
                if p["start"] <= x["time"] <= p["end"]
            ]
        if method == "orders_get":
            return data["orders"]
        margin = pnl = 0.0
        for x in data["positions"]:
            symbol = x["symbol"]
            tick = self.source.call("symbol_info_tick", symbol=symbol)
            buy = x["type"] == 0
            x["price_current"] = tick["bid" if buy else "ask"]
            x["profit"] = calc(
                self.source, symbol, buy, x["volume"], x["price_open"], x["price_current"]
            )
            pnl += x["profit"]
            margin += calc(self.source, symbol, buy, x["volume"], x["price_open"])
        if method == "positions_get":
            return data["positions"]
        equity = data["balance"] + pnl
        return {
            **account(self.source, self.c),
            "paper": True,
            "margin_mode": 2,
            "balance": data["balance"],
            "profit": pnl,
            "equity": equity,
            "margin": margin,
            "margin_free": equity - margin,
            "margin_level": equity * 100 / margin if margin else 0.0,
        }

    def submit(self, **params: Any) -> Row:
        data = self.state()
        req = params["request"]
        action = req["action"]
        ticket = int(params["id"][:13], 16)
        now = int(self.clock().timestamp())
        common = {k: req[k] for k in ("symbol", "magic", "comment")}
        if action in (6, 7, 8):
            book = data["positions" if action == 6 else "orders"]
            x = next(x for x in book if x["ticket"] == req.get("order", req.get("position")))
            if action == 8:
                book.remove(x)
                data["history"].append(dict(x, state=2, time=now))
            else:
                x.update(sl=req["sl"], tp=req["tp"])
                if action == 7:
                    x.update(
                        price_open=req["price"],
                        price_stoplimit=req.get("stoplimit", 0),
                        time_expiration=req["expiration"],
                        type_time=req["type_time"],
                    )
        elif action == 5:
            data["orders"].append(
                dict(
                    **common,
                    ticket=ticket,
                    time_setup=now,
                    type=req["type"],
                    volume_current=req["volume"],
                    price_open=req["price"],
                    price_stoplimit=req.get("stoplimit", 0),
                    sl=req["sl"],
                    tp=req["tp"],
                    type_time=req["type_time"],
                    time_expiration=req["expiration"],
                )
            )
        else:
            require(action == 1, "paper_action")
            price = params["quote"]
            v = req["volume"]
            close = "position" in req
            pnl = 0.0
            if close:
                x = next(x for x in data["positions"] if x["ticket"] == req["position"])
                pnl = calc(self.source, x["symbol"], x["type"] == 0, v, x["price_open"], price)
                x["volume"] = round(x["volume"] - v, 8)
                if x["volume"] == 0:
                    data["positions"].remove(x)
            else:
                data["positions"].append(
                    dict(
                        **common,
                        ticket=ticket,
                        identifier=ticket,
                        type=req["type"],
                        volume=v,
                        price_open=price,
                        sl=req["sl"],
                        tp=req["tp"],
                        time=now,
                    )
                )
            assert self.c.limits
            fee = 0.0 if close else cost(self.c.limits, v)
            data["balance"] += pnl - fee
            data["deals"].append(
                dict(
                    **common,
                    ticket=ticket,
                    order=ticket,
                    position_id=req.get("position", ticket),
                    type=req["type"],
                    price=price,
                    time=now,
                    entry=int(close),
                    profit=pnl,
                    commission=-fee,
                    volume=v,
                )
            )
            data["history"].append(
                dict(**common, ticket=ticket, time=now, state=4, volume_initial=v)
            )
        self.store.add("paper", account=self.scope, id=params["id"], ledger=data)
        return dict(retcode=10008 if action == 5 else 10009, order=ticket, source="paper")
