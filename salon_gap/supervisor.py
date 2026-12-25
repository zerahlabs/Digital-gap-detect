"""Supervisor — decides which specialist sub-agents to summon mid-pipeline.

Runs after phase-1 (audit · discoverability · ads) and applies explainable
trigger rules. Every decision carries its reason, which is recorded in the
report's `summon_log` and streamed to the operations layer / dashboard.

This is the "summon the sub-agents properly mid-way" mechanic: humans, the
MCP harness (Claude Code / Codex / Antigravity) or the ADK orchestrator can
also force specific summons on top of the rules.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

from .agents.base import Context
from .agents.specialists import SPECIALIST_REGISTRY, get_specialist
from .models import AgentResult, SummonRecord

MAX_AUTO_SUMMONS = 5


@dataclass
class SummonDecision:
    specialist: str
    reason: str
    triggered_by: str = "supervisor"     # supervisor | manual | mcp | adk
    priority: int = 5                    # 1 = highest


class SupervisorAgent:
    """Rule-based summoning policy + execution."""

    name = "supervisor"
    version = "1.0.0"

    # ------------------------------------------------------------- deciding
    def decide(self, ctx: Context, extra: Optional[List[str]] = None,
               triggered_by: str = "manual") -> List[SummonDecision]:
        salon = ctx.salon
        prior = ctx.prior
        decisions: List[SummonDecision] = []

        audit = prior.get("digital_audit")
        seo = prior.get("seo_aeo_geo")
        ads = prior.get("hyperlocal_ads")

        # --- competitor specialist --------------------------------------
        if salon.competitors and seo:
            comp = seo.findings.get("competitors", [])
            best = max((c.get("health_score") or 0 for c in comp), default=0)
            own = 0.0
            if audit and audit.score:
                own = audit.score.overall
            if comp and best - own >= 8:
                decisions.append(SummonDecision(
                    "competitor",
                    f"competitor gap detected (rival {best} vs own {own})",
                    priority=1))
            elif comp:
                decisions.append(SummonDecision(
                    "competitor",
                    f"{len(comp)} competitors declared — battlecards required",
                    priority=3))

        # --- ads specialist ----------------------------------------------
        if ads:
            f = ads.findings
            sov = f.get("share_of_voice_pct", 0)
            readiness = f.get("ad_readiness", {}).get("score", 100)
            brand_stolen = [g for g in ads.gaps if g.id == "ads.brand_theft"]
            if brand_stolen:
                decisions.append(SummonDecision(
                    "ads", "brand-keyword theft detected — ad war response needed",
                    priority=1))
            elif sov < 25 and (f.get("competitor_spend_band") or
                               f.get("meta_competitor_activity")):
                decisions.append(SummonDecision(
                    "ads", f"ad vacuum: our SOV {sov}% vs active rivals",
                    priority=2))
            elif readiness < 50:
                decisions.append(SummonDecision(
                    "ads", f"ad readiness only {readiness}/100",
                    priority=4))

        # --- reputation specialist ----------------------------------------
        rep_needed = False
        rep_reason = ""
        if audit:
            ct = next((d for d in (audit.score.dimensions if audit.score else [])
                       if d.key == "content_trust"), None)
            if ct and not ct.checks.get("testimonials"):
                rep_needed, rep_reason = True, "no testimonials on website"
        # reviews fixture available? cheap probe
        if ctx.fixture_path and (ctx.fixture_path / "reviews.json").exists():
            import json
            try:
                data = json.loads((ctx.fixture_path / "reviews.json")
                                  .read_text(encoding="utf-8"))
                avg = None
                ratings = [p.get("rating") for p in data.get("platforms", {}).values()
                           if p.get("rating")]
                if ratings:
                    avg = sum(ratings) / len(ratings)
                if avg is not None and avg < 4.2:
                    rep_needed = True
                    rep_reason = f"platform rating {round(avg,2)} < 4.2"
                elif data.get("response_rate_pct", 100) < 70:
                    rep_needed = True
                    rep_reason = f"review response rate {data['response_rate_pct']}%"
            except Exception:
                pass
        if rep_needed:
            decisions.append(SummonDecision("reputation", rep_reason, priority=2))

        # --- technical specialist ------------------------------------------
        if audit:
            web = next((d for d in (audit.score.dimensions if audit.score else [])
                        if d.key == "website"), None)
            seo_dim = next((d for d in (audit.score.dimensions if audit.score else [])
                            if d.key == "seo"), None)
            tech_bad = (web and web.score < 70) or (seo_dim and seo_dim.score < 60)
            if tech_bad:
                decisions.append(SummonDecision(
                    "technical",
                    f"website {web.score if web else '-'}/seo "
                    f"{seo_dim.score if seo_dim else '-'} below threshold",
                    priority=3))

        # --- content specialist ---------------------------------------------
        if audit:
            ct = next((d for d in (audit.score.dimensions if audit.score else [])
                       if d.key == "content_trust"), None)
            geo_area = bool(seo and seo.findings.get("geo", {}).get("area_coverage"))
            if (ct and ct.score < 70) or (seo and not geo_area):
                decisions.append(SummonDecision(
                    "content",
                    f"content_trust {ct.score if ct else '-'}/100, "
                    f"area coverage {geo_area}",
                    priority=4))

        # --- manual / external summons (mcp, adk, cli) -----------------------
        for key in extra or []:
            if key in SPECIALIST_REGISTRY:
                decisions.append(SummonDecision(
                    key, "explicitly requested", triggered_by=triggered_by,
                    priority=1))

        # de-dupe by specialist (highest priority wins), cap, stable order
        best: Dict[str, SummonDecision] = {}
        for d in decisions:
            cur = best.get(d.specialist)
            if cur is None or d.priority < cur.priority:
                best[d.specialist] = d
        ordered = sorted(best.values(), key=lambda d: (d.priority, d.specialist))
        return ordered[:MAX_AUTO_SUMMONS]

    # ------------------------------------------------------------ executing
    def execute(self, ctx: Context, decisions: List[SummonDecision]
                ) -> List[AgentResult]:
        results: List[AgentResult] = []
        for d in decisions:
            ctx.event(f"specialist.{d.specialist}", "summoned", d.reason)
            try:
                agent = get_specialist(d.specialist)
                res = agent.run(ctx)
            except Exception as exc:  # a failing specialist must not kill the run
                res = AgentResult(agent=f"specialist.{d.specialist}", version="1.0.0",
                                  errors=[f"{type(exc).__name__}: {exc}"])
            res.findings.setdefault("_summon", {
                "reason": d.reason, "triggered_by": d.triggered_by,
            })
            ctx.remember(res)
            ctx.event(f"specialist.{d.specialist}", "done",
                      f"{len(res.gaps)} gaps, {len(res.errors)} errors")
            results.append(res)
        return results

    @staticmethod
    def records(results: List[AgentResult], decisions: List[SummonDecision]) -> List[SummonRecord]:
        reasons = {d.specialist: d for d in decisions}
        out: List[SummonRecord] = []
        for res in results:
            key = res.agent.replace("specialist.", "")
            d = reasons.get(key)
            summary = "; ".join(g.title for g in res.gaps[:3]) or \
                (res.errors[0] if res.errors else "no findings")
            out.append(SummonRecord(
                agent=res.agent,
                reason=d.reason if d else "unknown",
                triggered_by=d.triggered_by if d else "supervisor",
                summary=summary,
                findings_count=len(res.gaps),
            ))
        return out


def summon_by_name(ctx: Context, specialist: str, reason: str = "manual summon",
                   triggered_by: str = "manual") -> AgentResult:
    """Single specialist summon — used by MCP / ADK / dashboard button."""
    agent = get_specialist(specialist)
    res = agent.run(ctx)
    res.findings.setdefault("_summon", {"reason": reason, "triggered_by": triggered_by})
    ctx.remember(res)
    return res
