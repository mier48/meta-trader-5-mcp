"""Require positive matching evidence. An absent ticket is never proof of rejection."""

from typing import TYPE_CHECKING

from .domain import Row
from .oms import snapshot
from .store import UNCERTAIN, latest

if TYPE_CHECKING:
    from .oms import Engine


def evidence(row: Row, orders: list[Row], past: list[Row], deals: list[Row]) -> tuple[str, Row]:
    req = row["request"]
    state = row["state"]

    def match(x: Row) -> bool:
        return bool(
            x.get("magic") == req["magic"]
            and x.get("comment") == req["comment"]
            and x["symbol"] == req["symbol"]
        )

    if req["action"] not in (1, 5):
        return state, {}
    fills = [x for x in deals if match(x) and x["type"] == req["type"] % 2]
    working = [x for x in orders if match(x)]
    archived = [x for x in past if match(x)]
    ids = {x["order"] for x in fills} | {x["ticket"] for x in working + archived}
    if len(ids) != 1:
        return state, {}
    volume = sum(x["volume"] for x in fills)
    trace = {"order": next(iter(ids)), "deals": [x["ticket"] for x in fills], "volume": volume}
    if abs(volume - req["volume"]) < 1e-9:
        return "FILLED", trace
    if 0 < volume < req["volume"]:
        return "PARTIALLY_FILLED", trace
    if volume == 0:
        if working:
            return "ACCEPTED", trace
        if any(x["state"] in (2, 6) for x in archived):
            return "CANCELLED", trace
    return state, {}


def reconcile(engine: "Engine") -> Row:
    store = engine.store
    c = engine.c
    with store.exclusive():
        events = store.verify()
        current = [e for e in latest(events).values() if e["account"] == engine.scope]
        snap = snapshot(engine.b, c, engine.clock())
        if not c.inception:
            raise ValueError("baseline_required")
        past = engine.b.call(
            "history_orders_get", start=int(c.inception.timestamp()), end=int(snap.now.timestamp())
        )
        known = {e["request"]["magic"] for e in current if "request" in e}
        external = [
            x["ticket"] for x in snap.positions + snap.orders if x.get("magic") not in known
        ]
        changes = []
        for row in current:
            if row["state"] not in UNCERTAIN:
                continue
            state, trace = evidence(row, snap.orders, past, snap.deals)
            if row["state"] == "SUBMITTED" and state == "SUBMITTED":
                state = "UNKNOWN"
                store.halt()
            if state != row["state"]:
                from .oms import TRANSITIONS

                if state in TRANSITIONS[row["state"]]:
                    engine.change(row, state, evidence=trace)
                    changes.append({"id": row["id"], "state": state})
        return store.add(
            "reconciliation",
            account=engine.scope,
            changes=changes,
            unmatched_tickets=external,
            equity=snap.account["equity"],
            balance=snap.account["balance"],
        )
