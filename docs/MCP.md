# MCP — connect your AI harness

The platform ships a **Model Context Protocol server** (`naturals.mcp_server`,
stdio transport, MCP v2) exposing 12 tools so external AI agents can analyse
the salon network, read root causes and **summon sub-agents mid-conversation**.

## Tools

| Tool | What it does |
|---|---|
| `get_network_overview` | Mother-account KPIs, grade distribution, at-risk, systemic issues, automation rules |
| `list_outlets` | Child outlets + latest health/grade (optional `city` filter) |
| `analyse_salon` | Run the full 3-phase pipeline for one outlet (`force_specialists` optional) |
| `get_report` | Latest summary: score, dimensions, exec summary, root causes, summon log |
| `list_gaps` | Gaps with evidence + fixes (filter by severity) |
| `get_root_causes` | **"Why is it underperforming?"** — causal chains with evidence |
| `get_hyperlocal_ads` | Ad readiness, tracking tags, SOV war table, spend bands |
| `competitor_battlecards` | Per-rival threat levels + how-to-beat |
| `get_action_plan` | Urgency + now/30/60/90 buckets |
| `list_sub_agents` | Summonable specialists (icons, triggers) |
| `summon_sub_agent` | **Summon a specialist mid-analysis** (`ads\|competitor\|reputation\|technical\|content`) |
| `get_task_stream` | Live operations task log |

Smoke-test it:

```bash
printf '%s\n' \
 '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"t","version":"0"}}}' \
 '{"jsonrpc":"2.0","method":"notifications/initialized"}' \
 '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' \
 | python -m naturals.mcp_server
```

## Claude Code

```bash
# from the repo root
claude mcp add naturals -- python -m naturals.mcp_server

# or scoped to this project
claude mcp add --scope project naturals -- python -m naturals.mcp_server
```

Then in Claude Code:

> “why is naturals-peek underperforming, and summon the reputation specialist”

## Codex CLI

`~/.codex/config.toml`:

```toml
[mcp_servers.naturals]
command = "python"
args    = ["-m", "naturals.mcp_server"]
cwd     = "/path/to/Digital-gap-detect"
env     = { PYTHONUNBUFFERED = "1" }
```

## Google Antigravity / AI Studio-style clients

Any MCP client speaking stdio works. Generic config JSON:

```json
{
  "mcpServers": {
    "naturals": {
      "command": "python",
      "args": ["-m", "naturals.mcp_server"],
      "cwd": "/path/to/Digital-gap-detect"
    }
  }
}
```

## Google ADK (in-process alternative)

The ADK app exposes the same capability as native ADK agents (no MCP hop):

```bash
export GEMINI_API_KEY=...          # required for live LLM turns
adk web naturals                   # Dev UI → app "adk_app"
```

Root agent: `naturals_mother_governor` with sub-agents
`digital_audit_analyst`, `discoverability_analyst`, `growth_strategist`
plus the `summon_sub_agent` tool for mid-flight specialist pulls.
