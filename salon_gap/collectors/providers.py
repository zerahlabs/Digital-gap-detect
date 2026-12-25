"""Ranking providers — where hyperlocal positions come from.

`RankingProvider` is the seam for real SERP data (SerpAPI, DataForSEO,
Google Custom Search). Offline / default mode uses `ModelledRankingProvider`,
a deterministic estimator driven by on-page signals so the pipeline always
produces stable, explainable positions without network access.
"""

from __future__ import annotations

import hashlib
import abc
from typing import Dict, List, Optional

from ..models import RankingCheck, Salon


class RankingProvider(abc.ABC):
    name: str = "base"

    @abc.abstractmethod
    def positions(self, salon: Salon, keywords: List[str],
                  on_page: Dict[str, bool]) -> List[RankingCheck]:
        """Return a position per keyword (None = not in results)."""


class ModelledRankingProvider(RankingProvider):
    """Deterministic offline estimator.

    Position is a function of:
      * on-page strength (title/description/H1 contain the geo term)
      * local presence (google listing, NAP, directory)
      * a stable per-(salon, keyword) hash that emulates real-world variance

    Explainable and reproducible — same inputs always give same outputs.
    """

    name = "modelled"

    def __init__(self, salon_strength: float = 0.5):
        self.salon_strength = max(0.0, min(1.0, salon_strength))

    @staticmethod
    def _stable_unit(s: str) -> float:
        h = hashlib.sha256(s.encode("utf-8")).hexdigest()
        return int(h[:8], 16) / 0xFFFFFFFF

    def positions(self, salon: Salon, keywords: List[str],
                  on_page: Dict[str, bool]) -> List[RankingCheck]:
        strength = self.salon_strength
        strength += 0.12 if on_page.get("title_geo") else 0.0
        strength += 0.10 if on_page.get("h1_geo") else 0.0
        strength += 0.08 if on_page.get("description_geo") else 0.0
        strength += 0.10 if on_page.get("local_schema") else 0.0
        strength += 0.08 if on_page.get("google_listing") else 0.0
        strength += 0.05 if on_page.get("directory") else 0.0
        strength = min(0.97, strength)

        out: List[RankingCheck] = []
        for kw in keywords:
            # "near me" queries are far more competitive
            difficulty = 0.35 if "near me" in kw else (
                0.15 if kw.count(" ") <= 2 else 0.05
            )
            roll = self._stable_unit(f"{salon.id}|{kw}")
            score = strength - difficulty + (roll - 0.5) * 0.3
            if score < 0.18:
                pos: Optional[int] = None
            else:
                # map score 0.18..0.95 -> position 40..1 (log-ish)
                norm = (score - 0.18) / 0.77
                pos = max(1, min(40, round(41 - (norm ** 0.6) * 40)))
            on_page_match = bool(on_page.get("title_geo")) and any(
                term in kw for term in (salon.area.lower(), salon.city.lower(), "near me")
            )
            out.append(RankingCheck(
                keyword=kw, position=pos, source=self.name, on_page_match=on_page_match
            ))
        return out


class SerpApiProvider(RankingProvider):
    """Real SERP integration stub.

    Wire a key via env var and implement the HTTP call; the interface above
    keeps the agents unchanged. Kept intentionally minimal — network egress
    in this environment only allows package registries.
    """

    name = "serp-api"

    def __init__(self, api_key: str = "", engine: str = "google"):
        self.api_key = api_key
        self.engine = engine

    def positions(self, salon: Salon, keywords: List[str],
                  on_page: Dict[str, bool]) -> List[RankingCheck]:
        raise NotImplementedError(
            "SerpApiProvider requires an API key and network egress. "
            "Use ModelledRankingProvider (default) or implement the call."
        )
