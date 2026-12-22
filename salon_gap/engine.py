"""Orchestrator — runs the phased multi-agent pipeline for one salon.

Phases (each phase emits task events to the operations layer)::

    Phase A  core analysis
             ├─ DigitalAuditAgent        (presence · gaps · health score)
             ├─ SEOAEOGEOAgent           (rankings · AI visibility · competitors)
             └─ HyperlocalAdsAgent       (tracking forensics · ad pressure)

    Phase B  supervisor
             └─ decides + summons specialist sub-agents mid-pipeline
                (ads-war · competitor · reputation · technical · content)

    Phase C  synthesis
             ├─ GrowthStrategyAgent      (de-duped prioritised plan)
             └─ RootCauseEngine          (why it's underperforming)

    SalonReport → JSON + Markdown + HTML

The same phase functions are executed by the Temporal activities *and* the
LocalOperationRunner — one domain pipeline, two execution backends.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Optional

from .agents import Context, DigitalAuditAgent, GrowthStrategyAgent, SEOAEOGEOAgent
from .agents.base import EmitFn, _noop_emit
from .ads import HyperlocalAdsAgent
from .collectors import FixtureFetcher, HttpFetcher
from .models import AgentResult, Salon, SalonReport
from .rootcause import RootCauseEngine
from .supervisor import SupervisorAgent


class SalonGapEngine:
    """Runs the full multi-agent pipeline for one or many salons."""

    def __init__(
        self,
        fixture_root: Path | str = "data/fixtures",
        live: bool = False,
        output_dir: Path | str = "output",
    ):
        self.fixture_root = Path(fixture_root)
        self.live = live
        self.output_dir = Path(output_dir)
        self.audit = DigitalAuditAgent()
        self.discoverability = SEOAEOGEOAgent()
        self.ads_agent = HyperlocalAdsAgent()
        self.supervisor = SupervisorAgent()
        self.growth = GrowthStrategyAgent()
        self.rootcause = RootCauseEngine()

    # ----------------------------------------------------------- context
    def build_context(self, salon: Salon, emit: Optional[EmitFn] = None) -> Context:
        fixture_path: Optional[Path] = None
        if salon.fixture and not self.live:
            fixture_path = self.fixture_root / salon.fixture
            fetcher = FixtureFetcher(fixture_path,
                                     shared_root=self.fixture_root / "_shared")
        else:
            fetcher = HttpFetcher()
        return Context(
            salon=salon,
            fetcher=fetcher,
            offline=not self.live,
            fixture_path=fixture_path,
            shared_fixture_path=self.fixture_root / "_shared",
            emit=emit or _noop_emit,
        )

    # ------------------------------------------------------------ phases
    def phase_core(self, ctx: Context) -> List[AgentResult]:
        """Phase A — the three core analysis agents."""
        out = []
        for agent in (self.audit, self.discoverability, self.ads_agent):
            res = agent.run(ctx)
            ctx.remember(res)
            out.append(res)
        return out

    def phase_supervisor(self, ctx: Context,
                         force: Optional[List[str]] = None,
                         force_triggered_by: str = "manual") -> tuple:
        """Phase B — summon specialist sub-agents mid-pipeline.

        Returns (results, decisions).
        """
        decisions = self.supervisor.decide(ctx, extra=force,
                                           triggered_by=force_triggered_by)
        if not decisions:
            return [], []
        results = self.supervisor.execute(ctx, decisions)
        return results, decisions

    def phase_synthesis(self, ctx: Context) -> tuple:
        """Phase C — growth plan + root-cause analysis. Returns (growth, causes)."""
        growth = self.growth.run(ctx)
        ctx.remember(growth)
        root_causes = self.rootcause.analyse(ctx.salon, ctx.prior)
        ctx.event("root_cause", "done",
                  f"{len(root_causes)} causal chains")
        return growth, root_causes

    # ----------------------------------------------------------- pipeline
    def analyse(self, salon: Salon, emit: Optional[EmitFn] = None,
                force_specialists: Optional[List[str]] = None,
                run_id: str = "",
                force_triggered_by: str = "manual") -> SalonReport:
        ctx = self.build_context(salon, emit=emit)
        specialists, decisions, root_causes = self.run_all_phases(
            ctx, force=force_specialists, force_triggered_by=force_triggered_by)
        return self.assemble_report(ctx, specialists, decisions, root_causes,
                                    run_id=run_id)

    def run_all_phases(self, ctx: Context,
                       force: Optional[List[str]] = None,
                       force_triggered_by: str = "manual") -> tuple:
        """Execute phases A→B→C. Returns (specialists, decisions, root_causes)."""
        ctx.event("pipeline", "started",
                  f"phase A: core agents on {ctx.salon.name}")
        self.phase_core(ctx)

        ctx.event("supervisor", "running", "evaluating summon rules")
        specialists, decisions = self.phase_supervisor(
            ctx, force=force, force_triggered_by=force_triggered_by)

        ctx.event("pipeline", "running", "phase C: synthesis")
        _growth, root_causes = self.phase_synthesis(ctx)
        return specialists, decisions, root_causes

    def restore_context(self, salon: Salon, prior: Dict[str, AgentResult],
                        emit: Optional[EmitFn] = None) -> Context:
        """Rebuild a Context from serialised phase results (Temporal-friendly)."""
        ctx = self.build_context(salon, emit=emit)
        ctx.prior.update(prior)
        return ctx

    def assemble_report(self, ctx: Context, specialists: List[AgentResult],
                        decisions: list, root_causes: list,
                        run_id: str = "") -> SalonReport:
        from .supervisor import SummonDecision
        norm_decisions = [
            d if isinstance(d, SummonDecision) else SummonDecision(
                specialist=d["specialist"], reason=d.get("reason", ""),
                triggered_by=d.get("triggered_by", "supervisor"),
                priority=int(d.get("priority", 5)))
            for d in decisions
        ]
        summon_log = SupervisorAgent.records(specialists, norm_decisions)
        growth = ctx.prior["growth_strategy"]
        health = ctx.prior["digital_audit"].score

        report = SalonReport(
            salon=ctx.salon,
            generated_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            health=health,
            audit=ctx.prior["digital_audit"],
            discoverability=ctx.prior["seo_aeo_geo"],
            growth=growth,
            executive_summary=growth.findings.get("executive_summary", ""),
            overall_priority_score=growth.findings.get("urgency_index", 0.0),
            ads=ctx.prior.get("hyperlocal_ads"),
            specialists=list(specialists),
            root_causes=list(root_causes),
            summon_log=summon_log,
            run_id=run_id,
        )
        ctx.event("pipeline", "done",
                  f"health {health.overall if health else '?'} · "
                  f"{len(report.all_gaps())} gaps · {len(root_causes)} root causes")
        return report

    def analyse_many(self, salons: Iterable[Salon],
                     emit: Optional[EmitFn] = None) -> List[SalonReport]:
        return [self.analyse(s, emit=emit) for s in salons]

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

    def list_specialists(self) -> Dict[str, Dict]:
        """Registry metadata for MCP / dashboard / ADK."""
        from .agents.specialists import SPECIALIST_META
        return SPECIALIST_META


def load_salons(path: Path | str) -> List[Salon]:
    """Load salons from a JSON file (object or list)."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(raw, dict):
        raw = raw.get("salons", [raw])
    return [Salon.from_dict(d) for d in raw]
