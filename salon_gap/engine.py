"""Orchestrator — spins up the three sub-agents in order and assembles
the consolidated `SalonReport`.

Pipeline::

    salon + fetcher
        │
        ├─► DigitalAuditAgent     (presence, gaps, health score)
        │         │  findings + gaps stored in Context
        ├─► SEOAEOGEOAgent        (ranks, AI visibility, competitors)
        │         │  consumes prior audit context
        └─► GrowthStrategyAgent   (synthesis, plan, executive summary)
                  │
                  ▼
            SalonReport  →  JSON + Markdown + HTML
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, List, Optional

from .agents import Context, DigitalAuditAgent, GrowthStrategyAgent, SEOAEOGEOAgent
from .collectors import FixtureFetcher, HttpFetcher
from .models import Salon, SalonReport


class SalonGapEngine:
    """Runs the full 3-agent pipeline for one or many salons."""

    def __init__(
        self,
        fixture_root: Path | str = "data/fixtures",
        live: bool = False,
        output_dir: Path | str = "output",
    ):
        self.fixture_root = Path(fixture_root)
        self.live = live
        self.output_dir = Path(output_dir)
        self.agents = [
            DigitalAuditAgent(),
            SEOAEOGEOAgent(),
            GrowthStrategyAgent(),
        ]

    # ------------------------------------------------------------- pipeline
    def _fetcher_for(self, salon: Salon):
        if salon.fixture and not self.live:
            return FixtureFetcher(self.fixture_root / salon.fixture)
        return HttpFetcher()

    def analyse(self, salon: Salon) -> SalonReport:
        ctx = Context(
            salon=salon,
            fetcher=self._fetcher_for(salon),
            offline=not self.live,
        )
        for agent in self.agents:
            result = agent.run(ctx)
            ctx.remember(result)

        audit = ctx.prior["digital_audit"]
        seo = ctx.prior["seo_aeo_geo"]
        growth = ctx.prior["growth_strategy"]

        health = audit.score
        # if the site is absent, audit already scored ~0; keep audit as source of truth
        summary = growth.findings.get("executive_summary", "")
        urgency = growth.findings.get("urgency_index", 0.0)

        return SalonReport(
            salon=salon,
            generated_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            health=health,
            audit=audit,
            discoverability=seo,
            growth=growth,
            executive_summary=summary,
            overall_priority_score=urgency,
        )

    def analyse_many(self, salons: Iterable[Salon]) -> List[SalonReport]:
        return [self.analyse(s) for s in salons]

    # ------------------------------------------------------------- outputs
    def save(self, report: SalonReport, out_dir: Optional[Path] = None) -> dict:
        """Write JSON + Markdown + HTML; return the file paths."""
        from .report import render_html, render_markdown

        out = Path(out_dir or self.output_dir)
        out.mkdir(parents=True, exist_ok=True)
        base = f"{report.salon.id}_{report.generated_at[:10]}"

        json_path = out / f"{base}.json"
        md_path = out / f"{base}.md"
        html_path = out / f"{base}.html"

        json_path.write_text(
            json.dumps(report.to_dict(), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        md_path.write_text(render_markdown(report), encoding="utf-8")
        html_path.write_text(render_html(report), encoding="utf-8")
        return {"json": json_path, "markdown": md_path, "html": html_path}


def load_salons(path: Path | str) -> List[Salon]:
    """Load salons from a JSON file (object or list)."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(raw, dict):
        raw = raw.get("salons", [raw])
    return [Salon.from_dict(d) for d in raw]
