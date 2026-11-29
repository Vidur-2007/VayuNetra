"""B19 MCP server: tools listed read-only, callable, and the stdio transport answers a real MCP client."""
import asyncio
import json
import os
import sys
from pathlib import Path

from vayunetra_intel.mcp_server import server

EXPECTED = {"get_naqi", "forecast", "episode_risk", "find_hotspots", "get_fires", "get_wind", "search_regulations",
            "list_incidents", "get_investigation"}


def test_tools_are_listed_and_read_only():
    tools = asyncio.run(server.list_tools())
    assert {t.name for t in tools} == EXPECTED
    assert all(t.annotations and t.annotations.read_only_hint and not t.annotations.destructive_hint for t in tools)


def test_tools_return_engine_data_with_provenance(client):
    res = asyncio.run(server.call_tool("search_regulations", {"query": "PM2.5 24-hour standard India"}))
    payload = json.loads(res.content[0].text)
    assert payload["data"]["citations"][0]["url"].startswith("https://")
    assert payload["evidence"][0]["provenance"]["provider"] == "regulations"
    res = asyncio.run(server.call_tool("list_incidents", {"status": "awaiting_approval"}))
    inc = [json.loads(c.text) for c in res.content]                  # one text block per list item
    assert inc and inc[0]["id"] == "inc_diwali_kkp"


def test_stdio_transport_with_a_real_client():
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    async def go():
        params = StdioServerParameters(command=sys.executable, args=["-m", "vayunetra_intel.mcp_server"],
                                       cwd=str(Path(__file__).resolve().parents[1]),
                                       env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        async with stdio_client(params) as (r, w):
            async with ClientSession(r, w) as s:
                await s.initialize()
                names = {t.name for t in (await s.list_tools()).tools}
                out = await s.call_tool("get_naqi", {"ward_id": "kukatpally"})
                return names, out
    names, out = asyncio.run(go())
    assert names == EXPECTED
    assert json.loads(out.content[0].text)["data"]["naqi"]["band"] == "very_poor"
