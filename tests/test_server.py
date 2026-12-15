import asyncio

from conftest import NOW

from mt5_mcp.domain import Settings
from mt5_mcp.oms import Engine
from mt5_mcp.server import build
from mt5_mcp.store import Store


def test_registered(tmp_path, sim, cfg, prop):
    s = Store(tmp_path / "data")
    read = build(Engine(sim, Settings(), s, lambda: NOW))
    write = build(Engine(sim, cfg, s, lambda: NOW))
    assert "place_order" not in read.names and "prepare_order" not in read.names
    assert "place_order" in write.names

    async def run():
        for name, args in [
            ("get_rates", {"symbol": "X"}),
            ("get_indicators", {"symbol": "X"}),
            ("get_account_info", {}),
            ("calculate_margin", dict(symbol="X", side="buy", volume=1, price=100)),
            (
                "prepare_order",
                dict(proposal=prop.model_dump(mode="json"), idempotency_key="example_1"),
            ),
        ]:
            result = await write.server.call_tool(name, args)
            assert result.structured_content and result.structured_content["ok"], result

    asyncio.run(run())
    s.close()
