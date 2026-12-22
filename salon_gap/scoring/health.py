"""Digital health score builder.

The overall score is a weighted sum of dimension scores (each 0-100),
scaled to 0-100. Weights are tuned for salons: getting found and getting
booked matter more than technical polish.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List

from ..models import DimensionScore, HealthScore

# dimension key -> (label, weight)
DEFAULT_WEIGHTS: Dict[str, float] = {
    "website": 0.20,       # does a credible site exist & work
    "conversion": 0.20,    # can a visitor become a booking
    "local_presence": 0.20,  # NAP, listings, maps, citations
    "seo": 0.15,           # technical + on-page SEO basics
    "aeo": 0.10,           # answer-engine readiness
    "content_trust": 0.10, # services, proof, reviews, photos
    "social": 0.05,        # linked, active-looking social channels
}


@dataclass
class HealthScoreBuilder:
    """Accumulate check results per dimension, then build the score."""

    weights: Dict[str, float] = field(default_factory=lambda: dict(DEFAULT_WEIGHTS))
    _checks: Dict[str, Dict[str, bool]] = field(default_factory=dict)
    _penalties: Dict[str, float] = field(default_factory=dict)  # optional extra deductions

    def check(self, dimension: str, key: str, passed: bool) -> None:
        self._checks.setdefault(dimension, {})[key] = bool(passed)

    @property
    def all_checks(self) -> Dict[str, Dict[str, bool]]:
        """All accumulated checks, keyed by dimension."""
        return self._checks

    def checks(self, dimension: str) -> Dict[str, bool]:
        return self._checks.get(dimension, {})

    def build(self) -> HealthScore:
        dimensions: List[DimensionScore] = []
        total = 0.0
        for dim, weight in self.weights.items():
            checks = self._checks.get(dim, {})
            if checks:
                passed = sum(1 for v in checks.values() if v)
                score = 100.0 * passed / len(checks)
            else:
                score = 0.0
            penalty = self._penalties.get(dim, 0.0)
            score = max(0.0, score - penalty)
            max_points = round(weight * 100, 2)
            points = round(score * weight, 2)
            total += points
            dimensions.append(
                DimensionScore(
                    key=dim,
                    label=dim.replace("_", " ").title(),
                    score=round(score, 1),
                    weight=weight,
                    max_points=max_points,
                    points_awarded=points,
                    checks=checks,
                )
            )
        overall = round(min(100.0, total), 1)
        return HealthScore(
            overall=overall,
            grade=HealthScore.grade_for(overall),
            band=HealthScore.band_for(overall),
            dimensions=dimensions,
        )
