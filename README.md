# 🎯 Digital Gap Detect — AI agents for salons

**Find the gaps between a salon's digital presence and the demand it's losing —
then turn them into a prioritised plan.**

A multi-agent analysis engine purpose-built for salons that spins up **3 sub-agents**
per salon and synthesises their findings into one report
(JSON · Markdown · HTML dashboard):

| # | Sub-agent | Mission |
|---|---|---|
| 1 | **Digital Audit Agent** | Analyse each salon's digital presence (website, booking paths, NAP/listings, content, social), identify gaps and generate the **digital health score** (0–100, letter grade) |
| 2 | **SEO, AEO & GEO Agent** | Monitor **hyperlocal discoverability** — search rankings for geo keywords, **answer-engine** readiness (ChatGPT/Gemini/Perplexity), **geo** signals (map pack, NAP, service areas), **AI visibility index** and **competitor performance** benchmarking |
| 3 | **Growth Strategy Agent** | Synthesise both agents' findings into a de-duplicated, prioritised **now / 30 / 60 / 90-day action plan** with an urgency index and executive summary |

```
salon + fetcher
     │
     ├─► 1. DigitalAuditAgent ──── presence · gaps · HEALTH SCORE (0-100)
     │            │  findings + gaps → shared Context
     ├─► 2. SEOAEOGEOAgent ─────── rankings · AI visibility · competitors
     │            │  consumes audit context
     └─► 3. GrowthStrategyAgent ── priority plan · urgency · exec summary
                  │
                  ▼
        SalonReport → output/<salon>_<date>.{json,md,html}
```

## Quick start

```bash
# zero runtime dependencies — Python 3.9+ stdlib only
python -m salon_gap run                 # analyse all salons in data/salons.json
python -m salon_gap run --salon glow-up-studio
python -m salon_gap run --live          # real HTTP fetches instead of fixtures
python -m salon_gap run --out reports/  # custom output dir
```

Run the test suite:

```bash
python -m venv .venv && .venv/bin/pip install pytest
.venv/bin/pytest          # 27 tests, fully offline
```

Reports land in `output/`:

```
output/
├── glow-up-studio_2026-12-22.html      ← dark dashboard w/ gauge, gaps, action plan
├── glow-up-studio_2026-12-22.md        ← portable markdown report
├── glow-up-studio_2026-12-22.json      ← full machine-readable result
└── …
```

## What each agent actually checks

### 1️⃣ Digital Audit Agent → digital health score

Seven weighted dimensions (weights tuned for salons — *getting found* and
*getting booked* outweigh technical polish):

| Dimension | Weight | Checks (examples) |
|---|---:|---|
| Website | 20% | exists, HTTPS, mobile viewport, page weight, title, H1 |
| Conversion | 20% | tap-to-call, WhatsApp click-to-chat, booking CTA/URL, contact form, map, opening hours |
| Local presence | 20% | address + phone published, Google Business Profile, directory listings, LocalBusiness schema, NAP completeness |
| SEO | 15% | meta description, canonical, robots.txt + sitemap, one-H1, image alts, internal linking |
| Content & trust | 10% | services listed, pricing visible, photos, testimonials, about story |
| AEO | 10% | FAQ content, FAQPage schema, machine-readable entity, answer blocks |
| Social | 5% | Instagram/Facebook linked (site + record), sameAs |

Every failed check becomes a **Gap** with `severity` (critical/major/minor),
`effort` (low/medium/high), `score_impact` (recoverable points), evidence and a
concrete recommendation — then `score = Σ dimension_score × weight`.

### 2️⃣ SEO, AEO & GEO Agent → discoverability score

* **SEO** — geo terms in title/description/H1/body, robots, sitemap, canonical, mobile/HTTPS
* **AEO** — FAQ content + FAQPage JSON-LD, question-style headings, answer-first
  opening copy, `llms.txt`
* **GEO** — address/pincode on page, Google Maps embed, `geo` coordinates in
  structured data, service-area coverage, NAP consistency
* **AI visibility index (0–100)** — weighted factors: LocalBusiness schema,
  geo coordinates, on-page NAP, FAQ markup/content, clear entity, `sameAs`,
  `llms.txt` → graded *Invisible → Excellent*
* **Hyperlocal rankings** — auto-generated keyword set
  (`salon in <area>`, `salon near me`, `<service> in <city>`, …) scored by a
  **pluggable RankingProvider**:
  * `ModelledRankingProvider` (default, offline, deterministic) — positions
    calibrated from observed on-page/local signals + stable per-keyword variance
  * `SerpApiProvider` — interface stub for live SERP APIs (drop-in)
* **Competitor performance** — each declared rival is fetched and scored on the
  same 12-point quick-check rubric → benchmark table, *trailing the leader* gap,
  *missing table-stakes* gap

### 3️⃣ Growth Strategy Agent → action plan

* de-duplicates + aliases overlapping gaps across agents
* `priority = severity_impact / effort_cost` → sorted action items
* horizon routing: critical & low-effort major → **now**, then **30 / 60 / 90 days**
* **urgency index** (0–100), channels-at-risk breakdown, recoverable-points total
* executive summary narrative woven from all three agents

## Demo dataset

`data/salons.json` ships with three Coimbatore salons spanning the spectrum:

| Salon | Profile | Result (offline run) |
|---|---|---|
| **StyleCraft Unisex Salon** (Gandhipuram) | Optimised site, FAQ schema, map, llms.txt, booking | **96.7 · A** |
| **Glow Up Studio** (R.S. Puram) | Decent site, missing FAQ/map/geo signals, trailing rivals | **82.6 · B**, 16 findings |
| **Diva Beauty Parlour** (Peelamedu) | No website, no GBP, no social | **11.7 · F**, 4 critical |

All backed by HTML fixtures under `data/fixtures/` so the full pipeline —
including competitor benchmarking — runs **offline and reproducibly**.

## Project layout

```
salon_gap/
├── engine.py              # orchestrator: spins the 3 agents, assembles SalonReport
├── models.py              # Salon · Gap · HealthScore · AgentResult · ActionItem …
├── cli.py                 # `python -m salon_gap run`
├── agents/
│   ├── base.py            # SubAgent ABC + shared Context
│   ├── audit.py           # 1️⃣ Digital Audit Agent
│   ├── seo.py             # 2️⃣ SEO / AEO / GEO Agent
│   └── growth.py          # 3️⃣ Growth Strategy Agent
├── collectors/
│   ├── fetcher.py         # HttpFetcher · FixtureFetcher (offline)
│   ├── html_signals.py    # stdlib HTML signal extractor (JSON-LD, NAP, FAQ…)
│   └── providers.py       # RankingProvider: modelled (default) | SERP API stub
├── scoring/health.py      # weighted dimension → 0-100 health score builder
└── report/render.py       # markdown + self-contained HTML dashboard
```

## Extending it

* **New check** — add a `b.check(dimension, key, passed)` + `Gap(...)` in the
  relevant agent method; the score and plan pick it up automatically.
* **New agent** — subclass `SubAgent`, implement `run(ctx)`, append it to
  `SalonGapEngine.agents`. Results flow through `Context.prior` by name.
* **Live rankings** — implement `RankingProvider.positions()` against your SERP
  API and pass it to `SEOAEOGEOAgent(ranking_provider=…)`.
* **Live mode** — `--live` swaps fixtures for `HttpFetcher` (timeouts, size
  caps, UA, charset handling built in).

## Design principles

* **stdlib only** at runtime — no dependency drift, runs anywhere Python runs
* **every network touch is a seam** (`Fetcher`, `RankingProvider`) → fully
  testable offline, production-ready for live APIs
* **explainable scoring** — every point traces back to a named check with evidence
* **one finding, one action** — cross-agent de-duplication keeps plans honest

---
*Generated by Digital Gap Detect — Digital Audit · SEO/AEO/GEO · Growth Strategy*
