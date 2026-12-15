import asyncio
import time
from datetime import timedelta

import pytest
from conftest import NOW

from mt5_mcp.cli import execute, parser
from mt5_mcp.oms import Engine
from mt5_mcp.server import build
from mt5_mcp.store import Store


def test_extra_keys(tmp_path, cfg, sim, prop):
    store = Store(tmp_path / "local")
    server = build(Engine(sim, cfg, store, lambda: NOW)).server

    async def run():
        for attack in [
            {"mode": "AUTOMATED_DEMO"},
            {
                "proposal": prop.model_dump(mode="json"),
                "idempotency_key": "example12",
                "approve": True,
            },
        ]:
            result = await server.call_tool("prepare_order", attack)
            assert result.is_error and result.structured_content["error"] == "invalid_arguments"
        assert not sim.sent

    asyncio.run(run())
    store.close()


def test_expired_after_validation(tmp_path, cfg, sim, prop):
    store = Store(tmp_path / "local")
    e = Engine(sim, cfg, store, lambda: NOW)
    row = e.prepare(prop, "id")
    e.clock = lambda: NOW + timedelta(seconds=cfg.ttl)
    with pytest.raises(ValueError, match="expired"):
        e.execute(row["id"])
    assert not sim.sent
    store.close()


def test_head_tampering(tmp_path):
    store = Store(tmp_path / "local")
    store.switch(True)
    store.head.write_text("bad")
    with pytest.raises(PermissionError):
        store.verify()
    store.close()


def test_cli_readback(tmp_path, sim, monkeypatch):
    from mt5_mcp import cli

    sim.close = lambda: None
    original = sim.call
    sim.call = lambda m, **p: (
        {"mt5": "test"}
        if m == "health"
        else {"time_msc": int(time.time() * 1000) - 500, "symbols": 1}
        if m == "server_time"
        else original(m, **p)
    )
    monkeypatch.setattr(cli, "Bridge", lambda *a: sim)

    def run(*args):
        return execute(parser().parse_args(["--home", str(tmp_path / "local"), *args]))

    assert run("account", "verify")["server"] == "demo"
    status = run("status")
    assert status["connected"] and status["server_clock"]["offset_seconds"] == 0
    probe = run("probe", "X")
    assert probe["portfolio_read"] and probe["server_clock"]["source"] == "detected"
    assert run("risk", "status")["limits"] is None
    with pytest.raises(ValueError, match="profile_required"):
        run("ftmo", "status")
    with pytest.raises(ValueError, match="baseline_required"):
        run("reconcile")
    with pytest.raises(ValueError, match="intent_not_found"):
        run("challenge", "another")
    with pytest.raises(ValueError, match="intent_not_found"):
        run("approve", "another", "bad")
    assert run("kill-switch", "activate")["halted"]
    assert run("kill-switch", "activate")["halted"]
    assert not sim.sent
