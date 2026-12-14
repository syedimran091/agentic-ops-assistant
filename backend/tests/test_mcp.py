import json
import sys
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from app.mcp_server import mcp

BACKEND = Path(__file__).resolve().parent.parent


async def test_tools_are_registered_with_annotations():
    tools = {t.name: t for t in await mcp.list_tools()}
    assert set(tools) == {"lookup_customer", "customer_invoices", "check_refund", "open_ticket"}
    assert tools["check_refund"].annotations.read_only_hint is True
    assert tools["open_ticket"].annotations.read_only_hint is False


@pytest.mark.timeout(60)
async def test_real_stdio_round_trip(tmp_path):
    """Starts the server as a subprocess and talks MCP to it, like Claude Desktop would."""
    import os

    env = {**os.environ}
    params = StdioServerParameters(command=sys.executable, args=["-m", "app.mcp_server"], cwd=str(BACKEND), env=env)
    async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        names = {t.name for t in (await session.list_tools()).tools}
        assert "check_refund" in names
        res = await session.call_tool("check_refund", {"invoice_id": "INV-1002"})
        payload = res.structured_content or json.loads(res.content[0].text)
        payload = payload.get("result", payload)
        assert payload["needs_approval"] is True
