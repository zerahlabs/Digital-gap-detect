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

    def to_dict(self) -> Dict[str, Any]:
        return {
            "salon": self.salon.to_dict(),
            "generated_at": self.generated_at,
            "overall_health_score": self.health.overall,
            "grade": self.health.grade,
            "band": self.health.band,
            "executive_summary": self.executive_summary,
            "overall_priority_score": self.overall_priority_score,
            "health": self.health.to_dict(),
            "agents": {
                "digital_audit": self.audit.to_dict(),
                "seo_aeo_geo": self.discoverability.to_dict(),
                "growth_strategy": self.growth.to_dict(),
            },
        }
