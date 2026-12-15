import pytest
from conftest import NOW
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from mt5_mcp.domain import Proposal
from mt5_mcp.oms import Engine, signed
from mt5_mcp.paper import Paper
from mt5_mcp.store import Store


def test_paper(tmp_path, sim, cfg, prop):
    s = Store(tmp_path / "data")
    c = cfg.model_copy(update={"mode": "PAPER_TRADING", "demo_enabled": False})
    p = Paper(sim, c, s, lambda: NOW)
    e = Engine(p, c, s, lambda: NOW)
    row = e.execute(e.prepare(prop, "open")["id"])
    assert row["state"] == "FILLED"
    ticket = row["result"]["order"]
    s.switch(True)
    with pytest.raises(ValueError, match="halted"):
        e.prepare(prop, "blocked")
    close = Proposal(symbol="X", action="close_position", ticket=ticket)
    assert e.execute(e.prepare(close, "close")["id"])["state"] == "FILLED"
    assert not sim.sent and not p.call("positions_get") and len(p.state()["deals"]) == 2
    s.close()


def test_confirmation(tmp_path, sim, cfg, prop):
    k = Ed25519PrivateKey.generate()
    c = cfg.model_copy(
        update={
            "mode": "CONFIRMATION_REQUIRED",
            "public_key": k.public_key().public_bytes_raw().hex(),
        }
    )
    s = Store(tmp_path / "data")
    e = Engine(sim, c, s, lambda: NOW)
    row = e.prepare(prop, "id")
    with pytest.raises(ValueError, match="approval_required"):
        e.execute(row["id"])
    with pytest.raises(ValueError, match="bad_signature"):
        e.approve(row["id"], k.sign(b"ok").hex())
    e.approve(row["id"], k.sign(signed(row)).hex())
    assert e.execute(row["id"])["state"] == "FILLED"
    with pytest.raises(ValueError):
        e.approve(row["id"], "")
    s.close()
