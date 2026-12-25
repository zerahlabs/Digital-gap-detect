# System Design — Naturals Digital Governance Platform

> Centralised digital governance, marketing automation and business growth
> across a network of **1,000+ salons** through a **mother–child account
> structure** — designed and operating like a proper system.

---

## 1. Goals & non-goals

| Goal | How |
|---|---|
| Detect **real** digital gaps per outlet | 3 core agents + 5 summonable specialists, 60+ named checks with evidence |
| Explain **why** an outlet underperforms | Root-Cause Engine: measured causal chains → business impact → linked fixes |
| Own the **hyperlocal** dimension | Rankings · map-pack/geo signals · **ads intelligence** (SOV, brand theft, tracking) |
| **Advanced** competitor analysis | Battlecards: on-site scoring + positioning/price profiles + ad intensity + threat model |
| Operate reliably at network scale | **Temporal** workflows (durable fan-out, retries, dynamic child workflows) |
| Let AI harnesses drive it | **MCP** server (Claude Code / Codex / Antigravity) + **Google ADK** app |
| Show every task properly | Governance **dashboard**: live SSE task stream, network view, summon board, automation rules |
| Run locally out of the box | Dual execution backend with auto-detect; offline fixture providers |

**Non-goals (v2):** real SERP/Meta APIs (provider seams exist), auth/multi-tenant
SaaS, auto-remediation of third-party properties.

---

## 2. Layered architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│  HARNESS LAYER                                                      │
│  ┌──────────────┐  ┌──────────────┐  ┌───────────────────────────┐  │
│  │ Dashboard UI │  │ MCP server   │  │ Google ADK app            │  │
│  │ (SSE + REST) │  │ (stdio)      │  │ (Gemini orchestrator)     │  │
│  └──────┬───────┘  └──────┬───────┘  └────────────┬──────────────┘  │
├─────────┼─────────────────┼───────────────────────┼─────────────────┤
│         ▼                 ▼                       ▼                 │
│  ┌─────────────────────────────────────────────────────────────┐    │
│  │  ORCHESTRATION LAYER                                         │    │
│  │  NetworkGovernanceWorkflow (mother, Temporal)                │    │
│  │    ├─ OutletPipelineWorkflow × N  (bounded parallelism)      │    │
│  │    │    ├─ phase A activities                                │    │
│  │    │    ├─ supervisor_decide → SpecialistWorkflow × M (dyn.) │    │
│  │    │    └─ synthesis + persist activities                    │    │
│  │    ├─ signals: summon(outlet, specialist)   ← mid-run        │    │
│  │    └─ queries: progress                                   │    │
│  │  LocalOperationRunner (same graph, in-process fallback)      │    │
│  └────────────────────────────┬────────────────────────────────┘    │
│                               ▼                                     │
│  ┌─────────────────────────────────────────────────────────────┐    │
│  │  DOMAIN / AGENT LAYER  (salon_gap + naturals)                │    │
│  │                                                              │    │
│  │  Phase A (core)      Phase B (supervisor)   Phase C (synth)  │    │
│  │  ├ DigitalAudit      ├ trigger rules        ├ GrowthStrategy │    │
│  │  ├ SEOAEOGEO         └ summon specialists   └ RootCause      │    │
│  │  └ HyperlocalAds         ├ ads-war          (plan · why)     │    │
│  │                         ├ competitor                        │    │
│  │                         ├ reputation                        │    │
│  │                         ├ technical                         │    │
│  │                         └ content                           │    │
│  └────────────────────────────┬────────────────────────────────┘    │
│                               ▼                                     │
│  ┌─────────────────────────────────────────────────────────────┐    │
│  │  DATA / PROVIDER LAYER (every network touch is a seam)       │    │
│  │  Fetcher: HttpFetcher │ FixtureFetcher(+shared root)         │    │
│  │  RankingProvider: modelled (deterministic) │ SERP-API stub   │    │
│  │  AdsSnapshot: fixture ads_snapshot.json │ live provider TODO │    │
│  │  Reviews: reviews.json fixture │ GBP/JustDial feeds TODO     │    │
│  │  TaskStore: SQLite (runs · tasks · summons · report index)   │    │
│  └─────────────────────────────────────────────────────────────┘    │
└─────────────────────────────────────────────────────────────────────┘
```

### Why this shape
* **One domain pipeline, three harnesses** — the dashboard, MCP and ADK all
  call the same engine/runner, so a number never disagrees between surfaces.
* **Every network touch is a seam** — offline fixtures make the whole
  platform testable and demoable; live providers drop in without touching agents.
* **Supervisor = dynamic sub-agent summoning** — phase-B decisions are data
  (reasons recorded), consumable by Temporal child workflows, MCP tool calls
  and dashboard buttons alike.

---

## 3. Mother–child account model

```
MotherAccount (Naturals HQ · Chennai · 1,100+ outlets)
  governance_policies: min score 60 · min rating 4.2 · max critical 0 ·
                       required surfaces · weekly audits · 48h review SLA
  │
  ├─ Outlet (child)  NAT-CHE-016 · Adyar      → Salon record + outlet meta
  ├─ Outlet (child)  NAT-BLR-041 · Indiranagar
  └─ … 10 onboarded for the pilot, 1,090+ pending onboarding
```

* Child outlets embed the full `Salon` schema (site, NAP, social, listing,
  competitors, fixture) + outlet meta (code, region, manager, status).
* **Governance = aggregate(reports) → network KPIs, grade distribution,
  at-risk list (policy breach), z-score outliers, systemic issues (≥40% of
  outlets), network-wide root-cause frequency, automation rule board.**

---

## 4. Execution semantics (Temporal-first)

| Concern | Temporal backend | Local fallback |
|---|---|---|
| Unit of work | activities (`core_phase`, `supervisor_phase`, `specialist_phase`, `synthesis_phase`, `persist_report`, `aggregate_network`…) | same functions via `ops.pipeline` |
| Fan-out | `OutletPipelineWorkflow` children under `asyncio.Semaphore(concurrency)` | `ThreadPoolExecutor(concurrency)` |
| Dynamic summons | `SpecialistWorkflow` children started from runtime decision data | in-process specialist execution |
| Retries | `RetryPolicy(max 3, exp backoff)` per activity | `_retry(attempts=2)` |
| Failure isolation | per-activity + per-outlet workflow | per-outlet try/except → error entries |
| Mid-run control | `summon` signal · `progress` query | POST `/api/summon` |
| Events | activities write to TaskStore | identical emit → TaskStore |

**Backend selection:** `--backend auto` probes `TEMPORAL_ADDRESS`
(default `127.0.0.1:7233`) → real Temporal if reachable, otherwise the
LocalOperationRunner executes the identical graph and labels itself honestly.

```
python -m naturals.temporal_ops.runner                 # auto-detect
python -m naturals.temporal_ops.runner --backend temporal   # require server
temporal server start-dev                              # then auto → temporal
```

---

## 5. The analysis engine (what "real gaps" means)

**Phase A — core**
1. **DigitalAuditAgent** → 7-dimension health score
   (website 20 · conversion 20 · local 20 · seo 15 · aeo 10 · content 10 · social 5)
2. **SEOAEOGEOAgent** → geo-on-page checks, FAQ/llms.txt, map/geo-schema,
   AI-visibility index (8 weighted factors), modelled hyperlocal rankings,
   competitor quick-benchmarks
3. **HyperlocalAdsAgent** → tracking forensics (AW-/gtag/GTM/pixel/consent),
   ads snapshot → SOV war table, spend bands, brand-keyword theft, GBP offers

**Phase B — supervisor summons** (explainable trigger rules, capped at 5)

| specialist | trigger |
|---|---|
| competitor | rival benchmark − own ≥ 8 pts, or competitors declared |
| ads | brand theft · SOV < 25 vs active rivals · readiness < 50 |
| reputation | on-site testimonials missing · rating < 4.2 · response < 70% |
| technical | website < 70 or seo < 60 |
| content | content_trust < 70 · no area coverage |

**Phase C — synthesis**
* **GrowthStrategyAgent**: cross-agent gap de-dup + alias merge,
  `priority = severity_impact / effort`, now/30/60/90 horizons, urgency index
* **RootCauseEngine**: 10 causal rules (invisible-local, booking-leakage,
  outmaneuvered, AI-blindspot, trust-deficit, paid-vacuum, tracking-blackhole,
  content-thin, mobile-friction, reputation-decay) each with chain + evidence
  + business impact + linked fixes

---

## 6. Data contracts

* `SalonReport.to_dict()` — one JSON per outlet (health, all agent results,
  root causes, summon log, ads, run id) → `output/<id>_<date>.{json,md,html}`
* `TaskStore` (SQLite `output/state.db`):
  `runs(run_id, kind, backend, status…)` · `tasks(id, run_id, salon_id,
  agent, status, detail, ts)` · `summons(…) · reports(salon_id → path, health)`
* SSE contract: `GET /api/stream?after=<task_id>` → `data: {task row}` every ≤1s
* MCP tools return JSON strings (12 tools — see `docs/MCP.md`)

---

## 7. Scaling notes (1,000+ outlets)

* **Fan-out:** Temporal child workflows with semaphore — thousands of
  outlets are fine; per-outlet workflow history stays small (6-10 activities).
* **Idempotency:** activities are pure functions of (salon, prior, run_id);
  report index keyed by salon_id (latest wins).
* **Throughput:** raise `--concurrency`; workers are horizontally scalable
  on the same task queue; per-city task queues are a natural split
  (`naturals-governance-<region>`).
* **Providers:** swap fixture → live SERP/GBP/Meta providers per the seams;
  snapshot schemas are already the provider contracts.
* **State:** TaskStore is SQLite for local ops; Postgres is a drop-in for
  the same four tables when going multi-node.
* **Cost control:** phase-A caching (Fetcher.cache) + report reuse in
  aggregation means re-aggregation never re-crawls.

---

## 8. Security & tenancy (v2 path)

* Local-only bind by default (`0.0.0.0` for the sandbox preview); put the
  dashboard behind SSO + mother/child RBAC (child managers see own outlet).
* MCP server exposes read + summon only — no destructive ops.
* ADK app tools are stateless wrappers; no credential material in fixtures.
