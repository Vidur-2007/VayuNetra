"""VayuNetra MCP server (B19, stretch): the investigation tools, read-only, for any MCP client.

    python -m vayunetra_intel.mcp_server                 # stdio (e.g. Claude Desktop / Claude Code)
    python -m vayunetra_intel.mcp_server --http 8002     # streamable HTTP on http://127.0.0.1:8002/mcp

Every tool is read-only (annotated readOnlyHint) and goes through the same ports and engines as the agents, so
numbers come from engines and every value keeps its provenance. Nothing here can approve, assign or write.
"""
from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from ..tools import call

RO = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)
server = MCPServer(name="vayunetra-intel", version="0.1.0",
                   instructions="Read-only air-quality investigation tools for Hyderabad (VayuNetra). Values carry "
                                "provenance; simulated and replay data are labelled. Use 'probable' and 'leading "
                                "hypothesis', never 'caused by'.")


def _out(name: str, **args) -> dict[str, Any]:
    o = call(name, **args)
    return {"data": o.summary(), "evidence": [e.model_dump(mode="json", exclude_none=True) for e in o.evidence]}


@server.tool(annotations=RO, description="Current Indian NAQI for a ward (value, band, dominant pollutant).")
def get_naqi(ward_id: str) -> dict:
    return _out("get_naqi", ward_id=ward_id)


@server.tool(annotations=RO, description="PM2.5/PM10 forecast with p10–p90 for a ward or station.")
def forecast(id: str, kind: str = "ward", pollutant: str = "pm25") -> dict:
    return _out("forecast", kind=kind, id=id, pollutant=pollutant)


@server.tool(annotations=RO, description="Probability of a pollution episode in the next 24 h for a ward.")
def episode_risk(ward_id: str) -> dict:
    return _out("episode_risk", ward_id=ward_id)


@server.tool(annotations=RO, description="Current hotspots; with lat/lng, the nearest one.")
def find_hotspots(lat: float | None = None, lng: float | None = None) -> dict:
    return _out("find_hotspots", lat=lat, lng=lng)


@server.tool(annotations=RO, description="NASA FIRMS fires within radius_km of a point in the last hours.")
def get_fires(lat: float, lng: float, radius_km: float = 25.0, hours: int = 24) -> dict:
    return _out("get_fires", lat=lat, lng=lng, radius_km=radius_km, hours=hours)


@server.tool(annotations=RO, description="Recent hourly wind, calm hours and boundary layer at a point.")
def get_wind(lat: float, lng: float, hours: int = 6) -> dict:
    return _out("get_wind", lat=lat, lng=lng, hours=hours)


@server.tool(annotations=RO, description="Search NAAQS, NAQI, WHO 2021 guidelines, GRAP and NCAP; hits cite title + URL.")
def search_regulations(query: str, k: int = 3) -> dict:
    return _out("search_regulations", query=query, k=k)


@server.tool(annotations=RO, description="Incidents, optionally filtered by status (detected … closed, dismissed).")
def list_incidents(status: str | None = None) -> list[dict]:
    from ..store import store
    return store.list_incidents(status)


@server.tool(annotations=RO, description="An investigation: agent steps, evidence, ranked hypotheses, portfolios, report.")
def get_investigation(investigation_id: str) -> dict:
    from ..store import store
    inv = store.investigation(investigation_id)
    if inv is None:
        raise ValueError(f"investigation {investigation_id} not found")
    return inv


def main(argv: list[str] | None = None) -> None:
    import sys
    args = sys.argv[1:] if argv is None else argv
    if "--http" in args:
        import uvicorn
        i = args.index("--http")
        port = int(args[i + 1]) if len(args) > i + 1 else 8002
        uvicorn.run(server.streamable_http_app(), host="127.0.0.1", port=port)
    else:
        server.run("stdio")
