import asyncio
from datetime import timedelta

import pytest
from conftest import NOW

from mt5_mcp.domain import Proposal, Session
from mt5_mcp.oms import Engine
from mt5_mcp.orders import plan
from mt5_mcp.paper import Paper
from mt5_mcp.server import build
from mt5_mcp.store import Store


def test_explicit_closed_session(cfg, snap, prop, sim):
    session = Session(start=NOW - timedelta(days=1), end=NOW)
    c = cfg.model_copy(update={"sessions": {"X": [session]}})
    with pytest.raises(ValueError, match="outside_session"):
        plan(sim, c, snap, prop)
    assert c.scheduled("X", session.start)
    with pytest.raises(ValueError):
        Session(start=NOW, end=NOW)


def test_change_preserves_original_risk(cfg, sim, snap):
    sim.pos.append(
        dict(symbol="X", ticket=30, volume=1.0, type=0, sl=99.0, tp=104.0, price_open=110.0)
    )
    edit = Proposal(symbol="X", ticket=30, action="modify_position", sl=98.0)
    with pytest.raises(ValueError, match="trade_risk"):
        plan(sim, cfg, snap, edit)


def test_paper_observations(tmp_path, cfg, sim, prop):
    s = Store(tmp_path / "data")
    c = cfg.model_copy(update={"mode": "PAPER_TRADING", "demo_enabled": False})
    p = Paper(sim, c, s, lambda: NOW)
    e = Engine(p, c, s, lambda: NOW)
    row = e.execute(e.prepare(prop, "id")["id"])
    assert row["observation"]["verified"]
    action = Proposal(action="modify_position", symbol="X", ticket=row["result"]["order"], sl=99.0)
    update = e.execute(e.prepare(action, "id2")["id"])
    assert update["observation"]["verified"]
    assert not sim.sent
    s.close()


def test_mcp_expiry(tmp_path, cfg, sim, prop):
    s = Store(tmp_path / "data")
    e = Engine(sim, cfg, s, lambda: NOW)
    server = build(e).server
    pending = prop.model_copy(
        update={"kind": "limit", "price": 99.0, "expiration": NOW + timedelta(days=1)}
    )
    args = {"proposal": pending.model_dump(mode="json"), "idempotency_key": "expiry-1"}
    result = asyncio.run(server.call_tool("prepare_order", args))
    assert not result.is_error and result.structured_content["data"]["request"]["type_time"] == 2
    assert not sim.sent
    s.close()


def test_trial_first_week(cfg, snap):
    from mt5_mcp.domain import Profile
    from mt5_mcp.ftmo import guard

    profile = Profile(
        product="trial_2", version="2026-12-15", kind="standard", expires=NOW + timedelta(days=6)
    )
    c = cfg.model_copy(update={"broker": "ftmo", "profile": profile})
    proposal = dict(request={"action": 1}, risk=dict(projected=9900), reduction=False)
    with pytest.raises(ValueError, match="trial_inactivity"):
        guard(c, snap, "X", proposal)
    snap.deals.append(
        dict(ticket=1, time=int((NOW - timedelta(days=2)).timestamp()), type=0, entry=0, profit=0.0)
    )
    assert not guard(c, snap, "X", proposal)["trial_inactive_estimate"]
