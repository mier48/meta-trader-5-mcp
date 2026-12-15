from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from conftest import NOW

from mt5_mcp.domain import Proposal
from mt5_mcp.oms import Engine
from mt5_mcp.orders import plan
from mt5_mcp.store import Store


def test_database_lease_across_instances(tmp_path, sim, cfg, prop):
    stores = [Store(tmp_path / "local") for _ in range(2)]
    engines = [Engine(sim, cfg, s, lambda: NOW) for s in stores]
    with ThreadPoolExecutor(max_workers=2) as pool:
        rows = list(pool.map(lambda e: e.prepare(prop, "one-key"), engines))
        assert rows[0] == rows[1]
        submitted = list(pool.map(lambda e: e.execute(rows[0]["id"]), engines))
        assert submitted[0] == submitted[1] and len(sim.sent) == 1
    with pytest.raises(ValueError, match="duplicate_proposal"):
        engines[1].prepare(prop, "new-key")
    for s in stores:
        s.close()


def test_pending_margin_and_volume(sim, cfg, snap, prop):
    sim.orders.append(
        dict(ticket=2, type=2, symbol="X", volume_current=0.5, price_open=99.0, sl=98.0)
    )
    sim.info["volume_limit"] = 1
    with pytest.raises(ValueError, match="directional_volume"):
        plan(sim, cfg, snap, prop)
    sim.info["volume_limit"] = 2
    sim.a["margin_free"] = 160
    with pytest.raises(ValueError, match="margin"):
        plan(sim, cfg, snap, prop)


@pytest.mark.parametrize(
    "kind,price,stoplimit", [("limit", 101, None), ("stop", 99, None), ("stop_limit", 99, 100)]
)
def test_sell_pending(sim, cfg, snap, kind, price, stoplimit):
    p = Proposal(
        symbol="X",
        side="sell",
        volume=1,
        kind=kind,
        price=price,
        stoplimit=stoplimit,
        sl=102,
        tp=94,
        expiration=NOW + timedelta(days=1),
    )
    req = plan(sim, cfg, snap, p)["request"]
    assert req["type"] in {3, 5, 7} and req["type_time"] == 2
    with pytest.raises(ValueError, match="expiration"):
        plan(sim, cfg, snap, p.model_copy(update={"expiration": NOW}))


def test_manual_change_after_approval(tmp_path, cfg, sim, prop):
    s = Store(tmp_path / "data")
    e = Engine(sim, cfg, s, lambda: NOW)
    row = e.prepare(prop, "id")
    sim.pos.append(dict(ticket=3, type=0, symbol="X", volume=0.01, price_current=100.0, sl=98))
    with pytest.raises(ValueError, match="intent_changed"):
        e.execute(row["id"])
    assert not sim.sent
    s.close()


def test_broker_check_rejects(tmp_path, cfg, sim, prop):
    s = Store(tmp_path / "data")
    e = Engine(sim, cfg, s, lambda: NOW)
    sim.check = 10018
    with pytest.raises(ValueError, match="broker_check"):
        e.prepare(prop, "closed")
    assert not sim.sent
    assert [ev["retcode"] for ev in s.verify() if ev["kind"] == "check"] == [10018]
    s.close()
