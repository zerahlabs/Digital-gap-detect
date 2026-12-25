# 🌿 Naturals · Digital Gap Detect

**Multi-agent digital governance for a network of 1,000+ salons — mother–child
accounts, Temporal operations, Google ADK agents, MCP harnesses, hyperlocal ads
intelligence and a live governance UI. Runs fully local.**

```
┌ 3 core agents ────────────────┐   ┌ 5 summonable specialists ─────────┐
│ 1️⃣ Digital Audit       → health score (0-100, 7 dims)               │
│ 2️⃣ SEO · AEO · GEO     → rankings · AI visibility · competitors    │
│ 3️⃣ Hyperlocal Ads      → tracking · SOV · brand theft · GBP offers │
└──────────────┬──────────────┘   └──────────────┬────────────────────┘
               ▼                                ▼
        🧠 Supervisor ── mid-pipeline summons ──► ads-war · competitor ·
               │                                   reputation · technical ·
               ▼                                   content
        🚀 Growth plan (now/30/60/90)  +  🔍 Root-Cause Engine (“why?”)
               │
               ▼
   Temporal workflows  ·  LocalOperationRunner  ·  MCP  ·  ADK  ·  Dashboard
```

## Quick start

```bash
python -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/python scripts/generate_outlet_fixtures.py   # idempotent demo data

# 1 — run the network audit (auto-detects Temporal, falls back to local ops)
.venv/bin/python -m naturals.temporal_ops.runner

# 2 — open the governance dashboard (live preview also works in Arena)
.venv/bin/python -m naturals.dashboard.server --port 8080

# 3 — tests (fully offline)
.venv/bin/pytest                      # 48 tests
```

Demo network: **Naturals HQ → 10 child outlets** across Chennai · Coimbatore ·
Bengaluru · Madurai (2 × A-grade, 3 × B, 2 × E, 3 × F — a realistic spread).

## The dashboard

`http://localhost:8080` — four tabs:

| Tab | Shows |
|---|---|
| 🌐 **Network** | KPI strip · child-outlet cards (grade, score, root causes, specialists) · *“Why is the network underperforming?”* · systemic issues · grade distribution |
| ⚙️ **Operations** | **Live SSE task stream** (every agent/phase, statuses, timings) · run history with backend (temporal/local) · store stats |
| 🤖 **Sub-agents** | Phase A→C pipeline cards + specialist summon board (pick outlet → Summon → watch the stream) |
| 🛰️ **Automation** | Marketing-automation & governance rule board (schedules · thresholds · events, firing states, matched outlets) + mother-account policies |

Click any outlet → drawer with: health gauge · **why-underperforming causal
chains** · dimension bars · gaps by severity · hyperlocal rankings · ads panel
(SOV war table, tracking tags) · competitor battlecards · action plan ·
summon log (+ summon another specialist inline).

## Operations — Temporal first, local by default

```bash
temporal server start-dev                 # if you have the CLI
python -m naturals.temporal_ops.runner    # auto → temporal when reachable
python -m naturals.temporal_ops.runner --backend local   # force in-process
python -m naturals.temporal_ops.runner --only naturals-adyar --concurrency 8
```

* **Temporal backend:** `NetworkGovernanceWorkflow` (mother) fans out
  `OutletPipelineWorkflow` children with bounded parallelism, starts
  **dynamic `SpecialistWorkflow` children from runtime decisions**, exposes
  `summon` signal + `progress` query, retries with backoff, aggregates
  governance on completion.
* **Local fallback:** `LocalOperationRunner` executes the *identical*
  activity graph with the same retries/event stream — only the `backend`
  column differs. That's why it runs in this sandbox with no server binary.

Task events land in SQLite (`output/state.db`) → the dashboard streams them.

## AI harnesses

### MCP (Claude Code · Codex · Antigravity)

```bash
claude mcp add naturals -- python -m naturals.mcp_server     # Claude Code
```

Codex → `~/.codex/config.toml`:

```toml
[mcp_servers.naturals]
command = "python"
args    = ["-m", "naturals.mcp_server"]
```

12 tools including `get_root_causes` (*why underperforming*),
`summon_sub_agent` (*mid-conversation specialist summon*) and
`get_network_overview`. Full reference → [`docs/MCP.md`](docs/MCP.md).

### Google ADK (Antigravity / Gemini)

```bash
export GEMINI_API_KEY=...
adk web naturals          # app: adk_app
```

`naturals_mother_governor` (root) + `digital_audit_analyst`,
`discoverability_analyst`, `growth_strategist` sub-agents — all tools wrap the
same deterministic engine, so ADK, MCP and the dashboard always agree.

## What the analysis actually does

**Real gaps** — 60+ named checks with evidence and exact fixes: HTTPS,
viewport, booking CTA/WhatsApp, NAP completeness, GBP, LocalBusiness+geo
schema, FAQ/FAQPage, llms.txt, area coverage, meta/canonical/robots/sitemap,
testimonials, pricing, alt text, pixels/conversion tags, offer paths…

**Hyperlocal** — auto keyword set (`salon in <area>`, `salon near me`,
`<service> in <city>`…) via a pluggable `RankingProvider`
(deterministic offline model calibrated on observed signals; SERP-API stub
for live), map-pack readiness, AI visibility index (8 weighted factors).

**Ads** — on-site tracking forensics + ads snapshots → ad-readiness score,
**share-of-voice war table**, competitor spend bands, brand-keyword theft,
GBP offer gaps, budget playbook (search/meta/directory split + KPI).

**Advanced competitors** — battlecards per rival: 12-point site scoring +
positioning/price-index/outlets profiles + ad intensity + threat model +
*how-to-beat* moves.

**Why underperforming** — Root-Cause Engine with 10 rules producing
`chain (cause→effect) → evidence (numbers) → business impact → linked fixes`.

## Architecture

Full system design → [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)
(layers, Temporal topology, mother-child model, scaling to 1,000+ outlets).

```
naturals/
├── accounts.py          # MotherAccount · Outlet · Network
├── governance.py        # aggregation · outliers · systemic · automation rules
├── ops/                 # TaskStore (SQLite) · pipeline · LocalOperationRunner
├── temporal_ops/        # workflows · activities · worker · runner (CLI)
├── adk_app/             # Google ADK agents + tools
├── mcp_server.py        # MCP stdio server (12 tools)
└── dashboard/           # governance UI (stdlib HTTP + SSE)
salon_gap/               # analysis engine
├── agents/              # audit · seo_aeo_geo · growth · specialists · supervisor
├── ads.py  rootcause.py # ads intelligence · why-underperforming
├── collectors/          # fetchers (http/fixture) · html signals · providers
├── scoring/ report/     # health score · md+html renderers
scripts/generate_outlet_fixtures.py   # regenerates demo data
```

## Conventions

* Reports → `output/<outlet>_<date>.{json,md,html}` (+ `network_governance_*.json`)
* State → `output/state.db` (runs · tasks · summons · report index) — git-ignored
* Live mode: `--live` swaps fixtures for real HTTP; SERP/ads/review providers
  plug into the existing seams
* Regenerate demo fixtures anytime: `python scripts/generate_outlet_fixtures.py`

---
*Digital Audit · SEO/AEO/GEO · Hyperlocal Ads → Supervisor → Growth + Root Cause ·
 Temporal · Google ADK · MCP · governance UI*
