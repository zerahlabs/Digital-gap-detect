"""Core domain models for the salon digital-gap engine.

Everything flows through plain dataclasses so reports are serialisable to
JSON without external dependencies.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class Severity(str, Enum):
    CRITICAL = "critical"   # actively losing customers today
    MAJOR = "major"         # significant gap vs competitors
    MINOR = "minor"         # polish / best-practice
    INFO = "info"           # observation, no action required

    @property
    def weight(self) -> float:
        return {"critical": 4.0, "major": 2.5, "minor": 1.0, "info": 0.0}[self.value]


class Effort(str, Enum):
    LOW = "low"        # under an hour, no developer needed
    MEDIUM = "medium"  # a day of work / small dev task
    HIGH = "high"      # multi-day project

    @property
    def cost(self) -> float:
        return {"low": 1.0, "medium": 2.0, "high": 3.5}[self.value]


class Channel(str, Enum):
    WEBSITE = "website"
    BOOKING = "booking"
    LISTINGS = "listings"
    SOCIAL = "social"
    CONTENT = "content"
    TECHNICAL = "technical"
    SEO = "seo"
    AEO = "aeo"
    GEO = "geo"
    AI_VISIBILITY = "ai_visibility"
    COMPETITIVE = "competitive"
    REPUTATION = "reputation"


@dataclass
class Salon:
    """A salon to be audited."""

    id: str
    name: str
    area: str
    city: str
    state: str = ""
    country: str = "IN"
    website: Optional[str] = None
    phone: Optional[str] = None
    whatsapp: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    instagram: Optional[str] = None
    facebook: Optional[str] = None
    justdial: Optional[str] = None
    google_listing: Optional[str] = None
    booking_url: Optional[str] = None
    competitors: List[str] = field(default_factory=list)
    services: List[str] = field(default_factory=list)
    # offline fixture mode: slug under data/fixtures used by the FixtureFetcher
    fixture: Optional[str] = None

    @property
    def locality(self) -> str:
        return f"{self.area}, {self.city}"

    @property
    def hyperlocal_keywords(self) -> List[str]:
        """Generate the keyword set this salon must win hyperlocally."""
        base = [
            f"salon in {self.area}",
            f"salon in {self.city}",
            f"beauty parlour in {self.area}",
            f"hair salon near {self.area}",
            f"best salon in {self.city}",
            "salon near me",
            f"ladies salon {self.city}",
            f"beauty salon {self.area}",
        ]
        for svc in self.services[:4]:
            base.append(f"{svc} in {self.city}")
        # de-dupe, keep order
        seen, out = set(), []
        for k in base:
            if k.lower() not in seen:
                seen.add(k.lower())
                out.append(k)
        return out

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "Salon":
        known = {f.name for f in dataclasses.fields(cls)}
        return cls(**{k: v for k, v in d.items() if k in known})

    def to_dict(self) -> Dict[str, Any]:
        return dataclasses.asdict(self)


@dataclass
class Gap:
    """A single detected gap with a recommendation."""

    id: str
    title: str
    severity: Severity
    channel: Channel
    description: str
    recommendation: str
    effort: Effort = Effort.LOW
    score_impact: float = 0.0          # points lost on the 100-pt health score
    evidence: List[str] = field(default_factory=list)

    @property
    def priority(self) -> float:
        """Priority = severity weight / effort cost (higher = do first)."""
        return round(self.severity.weight / self.effort.cost, 2)

    @property
    def is_actionable(self) -> bool:
        return self.severity not in (Severity.INFO,)

    def to_dict(self) -> Dict[str, Any]:
        d = dataclasses.asdict(self)
        d["severity"] = self.severity.value
        d["channel"] = self.channel.value
        d["effort"] = self.effort.value
        d["priority"] = self.priority
        return d

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "Gap":
        return cls(
            id=d["id"], title=d["title"], severity=Severity(d["severity"]),
            channel=Channel(d["channel"]), description=d.get("description", ""),
            recommendation=d.get("recommendation", ""),
            effort=Effort(d.get("effort", "low")),
            score_impact=float(d.get("score_impact", 0)),
            evidence=list(d.get("evidence", [])),
        )


@dataclass
class DimensionScore:
    """Score of one scoring dimension (0-100 within the dimension)."""

    key: str
    label: str
    score: float            # 0-100 within dimension
    weight: float           # share of the overall health score (weights sum to 1)
    max_points: float       # points this dimension contributes
    points_awarded: float
    checks: Dict[str, bool] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return dataclasses.asdict(self)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "DimensionScore":
        return cls(**{k: d[k] for k in
                      ("key", "label", "score", "weight", "max_points",
                       "points_awarded")}, checks=d.get("checks", {}))


@dataclass
class HealthScore:
    """The digital health score (0-100) with dimension breakdown."""

    overall: float
    grade: str
    band: str
    dimensions: List[DimensionScore] = field(default_factory=list)
    score_history_note: str = ""

    @staticmethod
    def grade_for(score: float) -> str:
        if score >= 90:
            return "A"
        if score >= 80:
            return "B"
        if score >= 70:
            return "C"
        if score >= 60:
            return "D"
        if score >= 45:
            return "E"
        return "F"

    @staticmethod
    def band_for(score: float) -> str:
        if score >= 80:
            return "Strong"
        if score >= 60:
            return "Competitive"
        if score >= 45:
            return "At Risk"
        return "Critical"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "overall": self.overall,
            "grade": self.grade,
            "band": self.band,
            "score_history_note": self.score_history_note,
            "dimensions": [d.to_dict() for d in self.dimensions],
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "HealthScore":
        return cls(
            overall=d["overall"], grade=d["grade"], band=d["band"],
            score_history_note=d.get("score_history_note", ""),
            dimensions=[DimensionScore.from_dict(x)
                        for x in d.get("dimensions", [])],
        )


@dataclass
class CompetitorSnapshot:
    name: str
    website: Optional[str] = None
    health_score: Optional[float] = None
    strengths: List[str] = field(default_factory=list)
    weaknesses: List[str] = field(default_factory=list)
    notes: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return dataclasses.asdict(self)


@dataclass
class RankingCheck:
    """Position of the salon for one hyperlocal keyword (real or modelled)."""

    keyword: str
    position: Optional[int]        # None = not found in top results
    source: str                    # e.g. "serp-provider" | "modelled"
    on_page_match: bool = False    # keyword appears on the salon's own pages

    def to_dict(self) -> Dict[str, Any]:
        return dataclasses.asdict(self)


@dataclass
class AgentResult:
    """Uniform envelope returned by every sub-agent."""

    agent: str
    version: str
    findings: Dict[str, Any] = field(default_factory=dict)
    gaps: List[Gap] = field(default_factory=list)
    score: Optional[HealthScore] = None
    errors: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "agent": self.agent,
            "version": self.version,
            "findings": self.findings,
            "gaps": [g.to_dict() for g in self.gaps],
            "score": self.score.to_dict() if self.score else None,
            "errors": self.errors,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "AgentResult":
        return cls(
            agent=d.get("agent", ""), version=d.get("version", "1.0.0"),
            findings=d.get("findings", {}),
            gaps=[Gap.from_dict(g) for g in d.get("gaps", [])],
            score=HealthScore.from_dict(d["score"]) if d.get("score") else None,
            errors=list(d.get("errors", [])),
        )


@dataclass
class ActionItem:
    """A prioritised action produced by the Growth Strategy Agent."""

    title: str
    why: str
    how: str
    effort: Effort
    priority_score: float
    horizon: str            # "now" | "30" | "60" | "90"
    channel: Channel
    source_agent: str
    expected_impact: str = ""

    def to_dict(self) -> Dict[str, Any]:
        d = dataclasses.asdict(self)
        d["effort"] = self.effort.value
        d["channel"] = self.channel.value
        return d


@dataclass
class RootCause:
    """A causal explanation of *why* a salon is underperforming."""

    id: str
    title: str
    category: str                     # demand | conversion | visibility | trust | competition | tracking
    severity: Severity
    chain: List[str] = field(default_factory=list)      # cause → effect steps
    evidence: List[str] = field(default_factory=list)   # measured signals
    business_impact: str = ""
    confidence: float = 0.8           # 0-1
    fixes: List[str] = field(default_factory=list)      # related gap ids

    def to_dict(self) -> Dict[str, Any]:
        d = dataclasses.asdict(self)
        d["severity"] = self.severity.value
        return d

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "RootCause":
        return cls(
            id=d["id"], title=d["title"], category=d.get("category", ""),
            severity=Severity(d["severity"]), chain=list(d.get("chain", [])),
            evidence=list(d.get("evidence", [])),
            business_impact=d.get("business_impact", ""),
            confidence=float(d.get("confidence", 0.8)),
            fixes=list(d.get("fixes", [])),
        )


@dataclass
class SummonRecord:
    """Record of a specialist sub-agent summoned mid-pipeline."""

    agent: str
    reason: str
    triggered_by: str                 # "supervisor" | "manual" | "mcp" | "adk"
    duration_ms: int = 0
    summary: str = ""
    findings_count: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return dataclasses.asdict(self)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "SummonRecord":
        return cls(
            agent=d["agent"], reason=d.get("reason", ""),
            triggered_by=d.get("triggered_by", "supervisor"),
            duration_ms=int(d.get("duration_ms", 0)),
            summary=d.get("summary", ""),
            findings_count=int(d.get("findings_count", 0)),
        )


@dataclass
class SalonReport:
    """The consolidated, end-to-end report for one salon."""

    salon: Salon
    generated_at: str
    health: HealthScore
    audit: AgentResult
    discoverability: AgentResult
    growth: AgentResult
    executive_summary: str = ""
    overall_priority_score: float = 0.0
    # extended pipeline (v2)
    ads: Optional[AgentResult] = None
    specialists: List[AgentResult] = field(default_factory=list)
    root_causes: List[RootCause] = field(default_factory=list)
    summon_log: List[SummonRecord] = field(default_factory=list)
    run_id: str = ""

    def agent_results(self) -> Dict[str, AgentResult]:
        out = {
            "digital_audit": self.audit,
            "seo_aeo_geo": self.discoverability,
            "growth_strategy": self.growth,
        }
        if self.ads:
            out["hyperlocal_ads"] = self.ads
        for s in self.specialists:
            out[s.agent] = s
        return out

    def all_gaps(self) -> List[Gap]:
        seen, out = set(), []
        for res in self.agent_results().values():
            for g in res.gaps:
                if g.id not in seen:
                    seen.add(g.id)
                    out.append(g)
        return out

    def to_dict(self) -> Dict[str, Any]:
        return {
            "salon": self.salon.to_dict(),
            "generated_at": self.generated_at,
            "run_id": self.run_id,
            "overall_health_score": self.health.overall,
            "grade": self.health.grade,
            "band": self.health.band,
            "executive_summary": self.executive_summary,
            "overall_priority_score": self.overall_priority_score,
            "health": self.health.to_dict(),
            "root_causes": [rc.to_dict() for rc in self.root_causes],
            "summon_log": [s.to_dict() for s in self.summon_log],
            "ads": self.ads.to_dict() if self.ads else None,
            "agents": {
                name: res.to_dict() for name, res in self.agent_results().items()
            },
        }
