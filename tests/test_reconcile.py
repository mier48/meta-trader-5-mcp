from conftest import NOW

from mt5_mcp.oms import Engine
from mt5_mcp.reconcile import reconcile
from mt5_mcp.store import Store


def test_crash_recovery(tmp_path, cfg, prop, sim):
    store = Store(tmp_path / "data")
    e = Engine(sim, cfg, store, lambda: NOW)
    sim.retcode = None
    row = e.execute(e.prepare(prop, "open")["id"])
    store.close()
    store = Store(tmp_path / "data")
    e = Engine(sim, cfg, store, lambda: NOW)
    assert e.execute(row["id"])["state"] == "UNKNOWN" and len(sim.sent) == 1
    assert not reconcile(e)["changes"]
    req = row["request"]
    sim.deals.append(
        dict(
            comment=req["comment"],
            magic=req["magic"],
            symbol="X",
            ticket=55,
            type=0,
            volume=1.0,
            order=101,
        )
    )
    assert reconcile(e)["changes"] == [dict(id=row["id"], state="FILLED")]
    store.switch(False)
    store.close()
