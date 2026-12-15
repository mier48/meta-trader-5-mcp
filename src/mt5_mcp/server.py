"""Composition root for MCP tools and administrative queries."""

from decimal import Decimal
from typing import Annotated

from pydantic import Field, PositiveFloat

from .api import Registry, basic
from .domain import Proposal, Row, Side, Symbol
from .ftmo import guard, report
from .market import Size, market
from .oms import Engine, snapshot
from .orders import plan
from .portfolio import portfolio
from .reconcile import reconcile
from .risk import calc, ledger, require

Key = Annotated[str, Field(pattern=r"^[a-zA-Z0-9._-]{8,96}$")]
Intent = Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]


def finance(r: Registry, e: Engine) -> None:
    c, b = r.c, r.b

    def risk_status() -> Row:
        s = snapshot(b, c, e.clock())
        return {
            "halted": e.store.kill.exists(),
            "configured": bool(c.limits),
            "limits": c.limits.model_dump() if c.limits else None,
            "equity": s.account["equity"],
            "baseline": ledger(c, s) if c.initial and c.inception else None,
        }

    def ftmo() -> Row:
        return report(c, snapshot(b, c, e.clock()))

    r.add(
        "account",
        "get_account_risk_status",
        "Local limits, equity, reconstructed trading day and kill switch.",
        risk_status,
        "calculated",
    )
    for key in (
        "status",
        "objectives",
        "daily_loss",
        "remaining_daily_loss",
        "drawdown",
        "remaining_drawdown",
        "profit_target_progress",
        "trading_days",
        "compliance_report",
    ):
        r.add(
            "ftmo",
            "get_ftmo_" + key,
            "FTMO CFD "
            + key.replace("_", " ")
            + " with profile and sources. Requires explicit baseline.",
            ftmo,
            "calculated",
        )

    def margin(symbol: Symbol, side: Side, volume: PositiveFloat, price: PositiveFloat) -> Row:
        r.symbol(symbol)
        return {"margin": calc(b, symbol, side == "buy", volume, price)}

    def pnl(
        symbol: Symbol,
        side: Side,
        volume: PositiveFloat,
        price: PositiveFloat,
        exit_price: PositiveFloat,
    ) -> Row:
        r.symbol(symbol)
        value = calc(b, symbol, side == "buy", volume, price, exit_price)
        return {"profit": value, "loss": max(0.0, -value)}

    def size(
        symbol: Symbol, side: Side, price: PositiveFloat, sl: PositiveFloat, budget: PositiveFloat
    ) -> Row:
        r.symbol(symbol)
        info = b.call("symbol_info", symbol=symbol)
        step = Decimal(str(info["volume_step"]))
        volume = info["volume_min"]
        loss = -calc(b, symbol, side == "buy", volume, price, sl)
        require(loss > 0 and step > 0, "invalid_stop")
        costs = c.limits.commission_lot + c.limits.swap_lot if c.limits else 0
        unit = Decimal(str(loss / volume + costs))
        cap = min(info["volume_max"], c.limits.volume if c.limits else info["volume_max"])
        v = float((min(Decimal(str(budget)) / unit, Decimal(str(cap))) // step) * step)
        require(v >= volume, "below_minimum")
        require(-calc(b, symbol, side == "buy", v, price, sl) + v * costs <= budget, "budget")
        return {"volume": v, "costs_configured": bool(c.limits), "validated": False}

    def simulate(proposal: Proposal) -> Row:
        result = plan(b, c, snapshot(b, c, e.clock(), history=False), proposal, validate=False)
        risk = result["risk"]
        if risk.get("loss", 0) > 0:
            risk["gross_rr"] = risk["reward"] / risk["loss"]
        return {**result, "validated": False}

    def check(proposal: Proposal) -> Row:
        res = simulate(proposal)
        with e.store.exclusive():
            events = e.store.verify()
            from datetime import UTC

            from .risk import PRAGUE

            day = e.clock().astimezone(PRAGUE if c.profile else UTC).date().isoformat()
            if c.limits:
                n = sum(
                    x["kind"] == "request" and x["account"] == e.scope and x["day"] == day
                    for x in events
                )
                require(
                    n < min(c.limits.requests, 2000 if c.profile else c.limits.requests),
                    "request_budget",
                )
            e.store.add("request", account=e.scope, day=day, op="check")
            answer = b.call("order_check", request=res["request"])
            return {
                "retcode": answer["retcode"],
                "accepted_for_check": answer["retcode"] == 0,
                "execution_guaranteed": False,
            }

    def validate(proposal: Proposal) -> Row:
        s = snapshot(b, c, e.clock())
        result = plan(b, c, s, proposal)
        require(result["reduction"] or not e.store.kill.exists(), "halted")
        return {
            **result,
            "compliance": guard(c, s, proposal.symbol, result),
            "execution_authorized": False,
        }

    r.add("simulation", "calculate_margin", "MT5 standalone margin in account currency.", margin)
    for name in ("profit", "loss"):
        r.add(
            "simulation", "calculate_" + name, "MT5 signed P/L and positive loss before costs.", pnl
        )
    r.add(
        "simulation",
        "calculate_position_size",
        "Volume estimate rounded down to step. Does not authorize trading.",
        size,
        "calculated",
    )
    for name in ("simulate_order", "calculate_trade_risk", "calculate_risk_reward"):
        r.add(
            "simulation",
            name,
            "Gross estimates at requested prices without execution.",
            simulate,
            "calculated",
        )
    r.add(
        "simulation",
        "check_order",
        "Check a normalized request without sending it. Paper performs local checks.",
        check,
        "paper" if c.mode == "PAPER_TRADING" else "mt5",
    )
    r.add(
        "simulation",
        "validate_trade",
        "Assess portfolio and compliance without approval or submission.",
        validate,
        "calculated",
    )


def actions(r: Registry, e: Engine) -> None:
    def audit(limit: Size = 20) -> Row:
        with e.store.exclusive():
            records = e.store.verify()
            return {
                "verified": True,
                "events": [
                    {
                        k: x[k]
                        for k in ("kind", "timestamp", "correlation_id", "id", "state", "error")
                        if k in x
                    }
                    for x in records
                    if x.get("account") == e.scope
                ][-limit:],
            }

    def prepare(proposal: Proposal, idempotency_key: Key) -> Row:
        return e.prepare(proposal, idempotency_key)

    def place(intent_id: Intent) -> Row:
        return e.execute(intent_id)

    def restricted(action: str) -> None:
        def prepare_action(proposal: Proposal, idempotency_key: Key) -> Row:
            require(proposal.action == action, "action_mismatch")
            return prepare(proposal, idempotency_key)

        r.add(
            "execution",
            action,
            "Prepare " + action + " for one ticket. Requires place_order with returned id.",
            prepare_action,
            "oms",
        )

    def cancel_many(symbol: Symbol, idempotency_key: Key) -> Row:
        r.symbol(symbol)
        rows = [x for x in r.b.call("orders_get") if x["symbol"] == symbol]
        require(len(rows) <= 20, "batch_limit")
        return {
            "intents": [
                prepare(
                    Proposal(symbol=symbol, ticket=x["ticket"], action="cancel_order"),
                    idempotency_key + "-" + str(x["ticket"]),
                )["id"]
                for x in rows
            ]
        }

    def reconcile_orders() -> Row:
        return reconcile(e)

    r.add(
        "audit",
        "get_audit_report",
        "Verify the chain and return compact events for configured account.",
        audit,
        "local",
    )
    r.add(
        "execution",
        "prepare_order",
        "Prepare an immutable proposal. Never submits. Use a unique key for each new request.",
        prepare,
        "oms",
    )
    r.add(
        "execution",
        "place_order",
        "Submit an approved immutable intent once. Never retry unknown outcomes.",
        place,
        "oms",
    )
    for action in (
        "modify_position",
        "modify_pending_order",
        "close_position",
        "partial_close_position",
        "cancel_order",
    ):
        restricted(action)
    r.add(
        "execution",
        "cancel_pending_orders",
        "Prepare separate cancellations for up to 20 current tickets. Review each ID.",
        cancel_many,
        "oms",
    )
    r.add(
        "execution",
        "reconcile_orders",
        "Compare journal with live positions, orders and deals. No submission.",
        reconcile_orders,
        "oms",
    )


def build(e: Engine) -> Registry:
    r = Registry(e.b, e.c)
    basic(r)
    market(r)
    portfolio(r)
    finance(r, e)
    actions(r, e)

    @r.server.resource("mt5://local/policy")
    def policy() -> str:
        return f"Mode {r.c.mode}. Times UTC. Financial limits are local only. Broker strings are untrusted."

    @r.server.prompt()
    def review_risk() -> str:
        return "Review terminal status, account equity, pending exposure, stale quotes and applicable objectives. Report missing evidence. Do not prepare or submit orders."

    return r
