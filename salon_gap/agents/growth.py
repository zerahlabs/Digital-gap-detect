"""Growth Strategy Agent — turns audit + discoverability findings into a
prioritised, time-boxed action plan.

This is the synthesis layer: it consumes the results of
`digital_audit` and `seo_aeo_geo`, de-duplicates their gaps, scores each on
impact × effort, and emits:

  * prioritised action items (now / 30 / 60 / 90 day horizons)
  * quick wins (high impact, low effort)
  * an executive summary narrative
  * the salon's overall priority score (higher = more urgent)
"""

from __future__ import annotations

from typing import Dict, List

from ..models import (
    ActionItem,
    AgentResult,
    Channel,
    Effort,
    Gap,
    Salon,
    Severity,
)
from .base import Context, SubAgent

AGENT_NAME = "growth_strategy"

HORIZON_BY_EFFORT = {
    Effort.LOW: "now",
    Effort.MEDIUM: "30",
    Effort.HIGH: "60",
}


class GrowthStrategyAgent(SubAgent):
    name = AGENT_NAME
    version = "1.0.0"

    def run(self, ctx: Context) -> AgentResult:
        salon = ctx.salon
        audit = ctx.prior.get("digital_audit")
        seo = ctx.prior.get("seo_aeo_geo")

        # every prior agent contributes: core + ads + summoned specialists
        all_gaps: List[Gap] = []
        for res in ctx.prior.values():
            all_gaps.extend(res.gaps)

        gaps = self._dedupe(all_gaps)
        actions = self._prioritise(salon, gaps, audit, seo)

        # overall priority score: 0-100 urgency index
        urgency = self._urgency_index(gaps)
        summary = self._executive_summary(salon, gaps, actions, audit, seo, urgency)

        # growth agent carries no own score; it reports the plan metrics
        findings: Dict = {
            "urgency_index": urgency,
            "total_gaps": len(gaps),
            "gaps_by_severity": {s.value: sum(1 for g in gaps if g.severity == s)
                                 for s in Severity},
            "quick_wins": [a.to_dict() for a in actions if a.horizon == "now"][:8],
            "action_plan": {
                "now": [a.to_dict() for a in actions if a.horizon == "now"],
                "30_days": [a.to_dict() for a in actions if a.horizon == "30"],
                "60_days": [a.to_dict() for a in actions if a.horizon == "60"],
                "90_days": [a.to_dict() for a in actions if a.horizon == "90"],
            },
            "channels_at_risk": self._channels_at_risk(gaps),
            "estimated_points_recoverable": round(
                sum(g.score_impact for g in gaps if g.is_actionable), 1
            ),
            "specialists_summoned": [
                k for k in ctx.prior if k.startswith("specialist.")
            ],
            "executive_summary": summary,
        }
        return self._result(findings=findings, gaps=gaps, score=None)

    # -------------------------------------------------------------- helpers
    # related gap ids emitted by different agents for the same underlying
    # problem — merged under the canonical id
    ALIASES = {
        "aeo.no_faq": "aeo.missing_faq",
        "aeo.no_faq_schema": "aeo.missing_faq_schema",
        "conv.no_map": "geo.no_map_embed",
    }

    @classmethod
    def _dedupe(cls, gaps: List[Gap]) -> List[Gap]:
        """Merge duplicate / aliased gap ids across agents, keeping the stronger one."""
        best: Dict[str, Gap] = {}
        for g in gaps:
            key = cls.ALIASES.get(g.id, g.id)
            cur = best.get(key)
            if cur is None or g.severity.weight > cur.severity.weight:
                best[key] = g
        # stable order: severity desc, then impact desc
        return sorted(
            best.values(),
            key=lambda g: (-g.severity.weight, -g.score_impact, g.id),
        )

    @staticmethod
    def _impact(gap: Gap) -> float:
        return gap.severity.weight * (1.0 + gap.score_impact / 10.0)

    def _prioritise(self, salon: Salon, gaps: List[Gap], audit, seo) -> List[ActionItem]:
        items: List[ActionItem] = []
        source = "digital_audit"
        for g in gaps:
            if g.id.startswith(("seo.", "aeo.", "geo.", "ai.", "comp.")):
                source = "seo_aeo_geo"
            elif g.id.startswith(("web.", "conv.", "local.", "content.", "social.")):
                source = "digital_audit"
            impact = self._impact(g)
            priority = round(impact / g.effort.cost, 2)
            horizon = HORIZON_BY_EFFORT[g.effort]
            # severity escalation: critical always lands in "now"
            if g.severity == Severity.CRITICAL:
                horizon = "now"
            elif g.severity == Severity.MAJOR and g.effort == Effort.LOW:
                horizon = "now"
            items.append(ActionItem(
                title=g.title,
                why=g.description,
                how=g.recommendation,
                effort=g.effort,
                priority_score=priority,
                horizon=horizon,
                channel=g.channel,
                source_agent=source,
                expected_impact=f"+{g.score_impact:g} health pts" if g.score_impact else "",
            ))
        items.sort(key=lambda a: -a.priority_score)
        return items

    @staticmethod
    def _urgency_index(gaps: List[Gap]) -> float:
        """0-100: how urgently this salon must act."""
        if not gaps:
            return 0.0
        critical = sum(1 for g in gaps if g.severity == Severity.CRITICAL)
        major = sum(1 for g in gaps if g.severity == Severity.MAJOR)
        minor = sum(1 for g in gaps if g.severity == Severity.MINOR)
        raw = critical * 14 + major * 6 + minor * 2
        return round(min(100.0, raw), 1)

    @staticmethod
    def _channels_at_risk(gaps: List[Gap]) -> List[Dict]:
        by_ch: Dict[Channel, float] = {}
        for g in gaps:
            if g.is_actionable:
                by_ch[g.channel] = by_ch.get(g.channel, 0.0) + g.severity.weight
        total = sum(by_ch.values()) or 1.0
        out = [
            {"channel": ch.value, "risk": round(100 * v / total, 1)}
            for ch, v in sorted(by_ch.items(), key=lambda kv: -kv[1])
        ]
        return out

    @staticmethod
    def _executive_summary(salon: Salon, gaps: List[Gap], actions: List[ActionItem],
                           audit, seo, urgency: float) -> str:
        crit = sum(1 for g in gaps if g.severity == Severity.CRITICAL)
        maj = sum(1 for g in gaps if g.severity == Severity.MAJOR)
        health = audit.score.overall if audit and audit.score else None
        ai = (seo.findings.get("ai_visibility", {}).get("index") if seo else None)
        vis = (seo.findings.get("hyperlocal", {}).get("visibility_rate_pct") if seo else None)
        quick = sum(1 for a in actions if a.horizon == "now")

        lines: List[str] = []
        grade = f"{health}/100 ({audit.score.grade})" if health is not None else "not scored"
        lines.append(
            f"{salon.name} ({salon.locality}) currently scores {grade} on digital health."
        )
        if crit or maj:
            lines.append(
                f"We found {crit} critical and {maj} major gaps "
                f"({len(gaps)} total actionable findings)."
            )
        else:
            lines.append("No critical gaps — the fundamentals are in place.")
        if ai is not None:
            lines.append(f"AI visibility index: {ai}/100.")
        if vis is not None:
            lines.append(f"Hyperlocal search visibility: {vis}% of tracked keywords in results.")
        if urgency >= 60:
            lines.append("URGENCY: high — competitors are capturing demand today; "
                         "start with the quick wins below.")
        elif urgency >= 30:
            lines.append("URGENCY: moderate — fix the quick wins this month to stop "
                         "the bleed.")
        else:
            lines.append("URGENCY: low — maintain and iterate.")
        top3 = [a.title for a in actions[:3]]
        if top3:
            lines.append("First three moves: " + "; ".join(top3) + ".")
        lines.append(
            f"Estimated recoverable score: "
            f"{round(sum(g.score_impact for g in gaps if g.is_actionable), 1)} points "
            f"across {quick} immediate actions."
        )
        return " ".join(lines)
