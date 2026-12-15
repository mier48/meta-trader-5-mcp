import asyncio

import pytest
from conftest import NOW

from mt5_mcp.domain import Profile, Proposal, Settings
from mt5_mcp.oms import Engine
from mt5_mcp.paper import Paper
from mt5_mcp.server import build
from mt5_mcp.store import Store


def test_read_contract(tmp_path, cfg, sim, prop):
    s = Store(tmp_path / "local")
    c = cfg.model_copy(
        update={
            "mode": "READ_ONLY",
            "broker": "ftmo",
            "profile": Profile(product="challenge_2", kind="standard", version="2026-12-15"),
        }
    )
    original = sim.call
    sim.call = lambda method, **p: (
        [{"time": int(NOW.timestamp()), "time_msc": int(NOW.timestamp()) * 1000}]
        if method == "ticks"
        else {"ok": True}
        if method == "health"
        else original(method, **p)
    )
    r = build(Engine(sim, c, s, lambda: NOW))

    async def run():
        async def call(name, **p):
            res = await r.server.call_tool(name, p)
            assert res.structured_content and res.structured_content["ok"], (name, res)
            return res.structured_content["data"]

        for name in (
            "get_connection_status",
            "get_capabilities",
            "get_bridge_status",
            "get_trading_permissions",
            "run_diagnostics",
            "get_account_risk_status",
            "get_audit_report",
        ):
            assert await call(name)
        assert (await call("get_ftmo_status"))["remaining_daily_loss"] == 500
        assert (await call("search_symbols", query="x"))["items"] == ["X"]
        assert (await call("get_market_snapshot", symbol="X"))["points"] == pytest.approx(1)
        assert (await call("get_server_time", symbol="X"))["server_clock"]["ready"]
        assert len((await call("get_ticks", symbol="X", start=NOW.isoformat()))["items"]) == 1
        assert (await call("get_rates", symbol="X", end=NOW.isoformat(), limit=10))["items"]
        for name in (
            "get_history_deals",
            "get_history_orders",
            "get_closed_trades",
            "get_orders",
            "get_positions",
        ):
            assert not (await call(name))["items"]
        assert (await call("get_trading_statistics"))["closed"] == 0
        args = dict(symbol="X", price=100, side="buy")
        assert (await call("calculate_position_size", **args, sl=98, budget=22))["volume"] == 1
        assert (await call("calculate_loss", **args, volume=1, exit_price=98))["loss"] == 20
        proposal = prop.model_dump(mode="json")
        assert (await call("simulate_order", proposal=proposal))["risk"]["gross_rr"] == 2
        assert (await call("check_order", proposal=proposal))["accepted_for_check"]
        assert (await call("validate_trade", proposal=proposal))["risk"]["loss"] > 0
        sim.pos.append(dict(ticket=11, symbol="X", volume=1, type=0))
        sim.orders.append(dict(ticket=12, symbol="X", volume_current=0.5, type=3))
        assert (await call("get_position", ticket=11))["volume"] == 1
        assert (await call("get_order", ticket=12))["volume_current"] == 0.5
        assert (await call("get_exposure"))["symbols"]["X"]["gross_lots"] == 1.5

    asyncio.run(run())
    assert not sim.sent
    s.close()


def test_paper_crud(tmp_path, cfg, sim, prop):
    s = Store(tmp_path / "local")
    c = cfg.model_copy(update={"mode": "PAPER_TRADING", "demo_enabled": False})
    p = Paper(sim, c, s, lambda: NOW)
    e = Engine(p, c, s, lambda: NOW)
    r = build(e)

    async def run():
        async def call(name, **kw):
            res = await r.server.call_tool(name, kw)
            assert res.structured_content and res.structured_content["ok"], res
            return res.structured_content["data"]

        async def commit(order):
            row = await call(
                order.action if order.ticket else "prepare_order",
                proposal=order.model_dump(mode="json"),
                idempotency_key="test-key-" + order.action,
            )
            return await call("place_order", intent_id=row["id"])

        pending = prop.model_copy(update=dict(price=99.0, kind="limit"))
        result = await commit(pending)
        ticket = result["result"]["order"]
        assert result["state"] == "ACCEPTED"
        target = dict(symbol="X", ticket=ticket)
        await commit(Proposal(**target, action="modify_pending_order", price=99.5))
        assert p.state()["orders"][0]["price_open"] == 99.5
        rows = await call("cancel_pending_orders", symbol="X", idempotency_key="batch-01")
        result = await call("place_order", intent_id=rows["intents"][0])
        assert result["state"] == "CANCELLED" and not p.state()["orders"]
        assert (await call("reconcile_orders"))["changes"][0]["state"] == "CANCELLED"

    asyncio.run(run())
    assert not sim.sent
    s.close()


def test_groups(tmp_path, sim):
    s = Store(tmp_path / "local")
    r = build(Engine(sim, Settings(groups=["market"], symbols={"X": "CFD"}), s))
    assert "get_positions" not in r.names
    with pytest.raises(PermissionError):
        r.symbol("OTHER")
    s.close()
