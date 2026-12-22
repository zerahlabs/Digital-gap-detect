"""MCP server — plug the Naturals governance engine into AI harnesses.

Connect from:

  Claude Code   claude mcp add naturals -- python -m naturals.mcp_server
  Codex         ~/.codex/config.toml → [mcp_servers.naturals]
  Antigravity   MCP config JSON (see docs/MCP.md)
  any MCP client: stdio transport, JSON-RPC 2.0

All tools wrap the same deterministic engine used by Temporal / the local
runner / the dashboard — one source of truth, three harnesses.
"""

from __future__ import annotations

import json

from mcp.server.mcpserver import MCPServer

from .adk_app import agents as A

server = MCPServer(
    name="naturals-digital-gap",
    title="Naturals Digital Governance",
    description=(
        "Multi-agent digital gap detection for the Naturals salon network: "
        "health scores, root causes, hyperlocal ads, competitor battlecards, "
        "sub-agent summoning and network governance."
    ),
    version="1.0.0",
    instructions=(
        "Tools operate on the local Naturals network "
        "(data/naturals_network.json). Start with get_network_overview; "
        "use analyse_salon before per-outlet questions; get_root_causes "
        "answers 'why is this outlet underperforming'; summon_sub_agent "
        "pulls in specialist sub-agents mid-analysis."
    ),
)


def _dump(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2, default=str)


# ------------------------------------------------------------- tools
@server.tool()
def get_network_overview() -> str:
    """Mother-account governance overview: network health, grade
    distribution, at-risk outlets, systemic issues, network-wide root
    causes and the marketing-automation rule board."""
    return _dump(A.get_network_overview())


@server.tool()
def list_outlets(city: str = "") -> str:
    """List child outlets (optionally by city) with health score, grade,
    manager and analysis status."""
    return _dump(A.list_outlets(city))


@server.tool()
def analyse_salon(salon_id: str, force_specialists: str = "") -> str:
    """Run the full 3-phase multi-agent pipeline for one outlet
    (audit → SEO/AEO/GEO → ads → supervisor summons → growth → root cause).
    force_specialists: comma-separated specialists to force
    (ads,competitor,reputation,technical,content)."""
    return _dump(A.analyse_salon(salon_id, force_specialists))


@server.tool()
def get_report(salon_id: str) -> str:
    """Latest analysis summary for an outlet: score, dimensions, exec
    summary, root causes, summon log."""
    return _dump(A.get_report(salon_id))


@server.tool()
def list_gaps(salon_id: str, severity: str = "") -> str:
    """Detected digital gaps (filter: critical|major|minor|info) with
    evidence and exact fixes."""
    return _dump(A.list_gaps(salon_id, severity))


@server.tool()
def get_root_causes(salon_id: str) -> str:
    """WHY the outlet underperforms: ordered causal chains with evidence,
    business impact and linked fixes."""
    return _dump(A.get_root_causes(salon_id))


@server.tool()
def get_hyperlocal_ads(salon_id: str) -> str:
    """Hyperlocal ads intelligence: ad readiness, tracking tags,
    share-of-voice war, competitor spend, paid SERP slots, GBP offers."""
    return _dump(A.get_hyperlocal_ads(salon_id))


@server.tool()
def competitor_battlecards(salon_id: str) -> str:
    """Per-competitor battlecards: score, strengths/weaknesses, threat
    level, positioning, price index and how to beat each rival."""
    return _dump(A.competitor_battlecards(salon_id))


@server.tool()
def get_action_plan(salon_id: str) -> str:
    """Prioritised now/30/60/90-day growth plan with urgency index and
    quick wins."""
    return _dump(A.get_action_plan(salon_id))


@server.tool()
def list_sub_agents() -> str:
    """Summonable specialist sub-agents (icons, descriptions, triggers)."""
    return _dump(A.list_sub_agents())


@server.tool()
def summon_sub_agent(salon_id: str, specialist: str) -> str:
    """Summon one specialist sub-agent mid-analysis for an outlet:
    ads | competitor | reputation | technical | content. Re-runs the
    pipeline with it forced in and returns the refreshed summary."""
    return _dump(A.summon_sub_agent(salon_id, specialist))


@server.tool()
def get_task_stream(limit: int = 40) -> str:
    """Latest operations task stream from the governance run log."""
    return _dump(A.get_task_stream(limit))


def main() -> None:
    import asyncio
    asyncio.run(server.run_stdio_async())


if __name__ == "__main__":
    main()
