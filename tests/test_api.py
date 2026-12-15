import asyncio
from unittest.mock import Mock

from mt5_mcp.api import Registry, basic
from mt5_mcp.domain import Settings


def test_sdk():
    b = Mock(spec=["call"])
    b.call.return_value = {"login": 1, "balance": 100, "currency": "EUR"}
    r = Registry(b, Settings(calls_minute=1))
    basic(r)

    async def run():
        tools = await r.server.list_tools()
        assert all(t.annotations.read_only_hint for t in tools)
        res = await r.server.call_tool("get_account_balance", {})
        assert res.structured_content["data"]["balance"] == 100
        assert (await r.server.call_tool("get_system_status", {})).structured_content[
            "error"
        ] == "rate_limit"

    asyncio.run(run())
