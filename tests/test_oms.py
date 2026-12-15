from concurrent.futures import ThreadPoolExecutor

import pytest
from conftest import NOW

from mt5_mcp.oms import Engine
from mt5_mcp.store import Store


@pytest.fixture
def engine(tmp_path, sim, cfg):
    db = Store(tmp_path / "events")
    yield Engine(sim, cfg, db, lambda: NOW)
    db.close()


@pytest.mark.parametrize(
    "ret,expected",
    [
        (10009, "FILLED"),
        (10008, "ACCEPTED"),
        (10010, "PARTIALLY_FILLED"),
        (10018, "FAILED"),
        (None, "UNKNOWN"),
        (10012, "UNKNOWN"),
    ],
)
def test_execute(engine, sim, prop, ret, expected):
    sim.retcode = ret
    row = engine.prepare(prop, "id")
    assert engine.prepare(prop, "id") == row
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(engine.execute, [row["id"]] * 4))
    assert {r["state"] for r in results} == {expected}
    assert len(sim.sent) == 1
    assert engine.store.kill.exists() == (expected == "UNKNOWN")


def test_fail(engine, prop, sim):
    row = engine.prepare(prop, "id")
    with pytest.raises(ValueError, match="reserved"):
        engine.prepare(prop, "other")
    with pytest.raises(ValueError, match="idempotency_conflict"):
        engine.prepare(prop.model_copy(update={"volume": 0.5}), "id")
    sim.a["trade_mode"] = 2
    with pytest.raises(PermissionError):
        engine.execute(row["id"])
    assert not sim.sent and engine.store.kill.exists()


def test_audit(engine, prop):
    engine.prepare(prop, "id")
    engine.store.db.execute("DELETE FROM events WHERE seq=2")
    with pytest.raises(PermissionError):
        engine.store.verify()
