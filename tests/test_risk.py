import pytest

from mt5_mcp.domain import Proposal
from mt5_mcp.orders import plan


def test_valid(sim, cfg, snap, prop):
    p = plan(sim, cfg, snap, prop)
    assert p["risk"]["loss"] == pytest.approx(22.2) and p["request"]["type_filling"] == 0
    assert "price" not in p["request"]


@pytest.mark.parametrize(
    "where,key,val,code",
    [
        ("tick", "time", 1, "stale_quote"),
        ("tick", "ask", 101, "spread"),
        ("info", "trade_mode", 0, "market_unavailable"),
        ("a", "margin_free", 100, "margin"),
        ("a", "balance", 9999, "history_mismatch"),
        ("a", "equity", 9800, "daily_loss"),
        ("info", "volume_step", 0.3, "volume_grid"),
        ("info", "filling_mode", 0, "unsupported_filling"),
    ],
)
def test_reject(sim, cfg, snap, prop, where, key, val, code):
    getattr(sim, where)[key] = val
    with pytest.raises(ValueError, match=code):
        plan(sim, cfg, snap, prop)


@pytest.mark.parametrize(
    "kind,price,stop", [("limit", 99, None), ("stop", 101, None), ("stop_limit", 101, 100)]
)
def test_pending(sim, cfg, snap, prop, kind, price, stop):
    p = prop.model_copy(update=dict(kind=kind, price=price, stoplimit=stop, tp=110.0))
    assert plan(sim, cfg, snap, p)["request"]["type_filling"] == 2


def test_reduce(sim, cfg, snap):
    sim.pos.append(dict(symbol="X", ticket=1, type=0, volume=1.0, price_open=100.0, sl=98, tp=104))
    p = Proposal(action="partial_close_position", symbol="X", ticket=1, volume=0.5)
    assert plan(sim, cfg, snap, p)["request"]["type"] == 1
    with pytest.raises(ValueError):
        plan(sim, cfg, snap, p.model_copy(update={"volume": 1.1}))
    m = Proposal(action="modify_position", symbol="X", ticket=1, sl=80)
    with pytest.raises(ValueError):
        plan(sim, cfg, snap, m)
