import asyncio
import sys

import pytest
from mcp import Client
from mcp.client.stdio import StdioServerParameters
from starlette.testclient import TestClient

from mt5_mcp.domain import Settings
from mt5_mcp.http import http_app
from mt5_mcp.oms import Engine
from mt5_mcp.server import build
from mt5_mcp.store import Store


def test_stdio(tmp_path):
    async def run():
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "mt5_mcp.cli", "--home", str(tmp_path / "local"), "start"],
        )
        async with Client(params) as client:
            tools = await client.list_tools()
            assert "place_order" not in {t.name for t in tools.tools}
            assert (await client.call_tool("get_system_status", {})).structured_content["data"][
                "mode"
            ] == "READ_ONLY"
            assert (await client.list_resources()).resources
            assert (await client.list_prompts()).prompts

    asyncio.run(run())


def test_http(tmp_path, sim, cfg):
    db = Store(tmp_path / "local")
    with pytest.raises(PermissionError):
        http_app(build(Engine(sim, cfg, db)), b"x" * 32)
    app = http_app(build(Engine(sim, Settings(), db)), b"x" * 32)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        assert client.get("/mcp").status_code == 401
        auth = {
            "Authorization": "Bearer " + "x" * 32,
            "Accept": "application/json, text/event-stream",
        }
        assert (
            client.get("/mcp", headers={**auth, "Origin": "https://untrusted.invalid"}).status_code
            == 403
        )
        res = client.post(
            "/mcp",
            headers=auth,
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
        )
        assert res.status_code == 200, res.text
        assert all(t["annotations"]["readOnlyHint"] for t in res.json()["result"]["tools"])
    db.close()
