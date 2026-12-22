"""Mother–child account structure.

  MotherAccount  — the brand HQ (centralised digital governance)
  Outlet         — a child account (one salon / franchise outlet)
  Network        — mother + outlets, loaded from one JSON document

Outlet entries embed the full `Salon` schema plus outlet-meta fields;
`Salon.from_dict` picks the salon fields, the rest stays on the outlet.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from salon_gap.models import Salon


@dataclass
class MotherAccount:
    id: str
    name: str
    brand: str = ""
    total_outlets: int = 0
    regions: List[str] = field(default_factory=list)
    hq: str = ""
    governance_policies: Dict = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: Dict) -> "MotherAccount":
        return cls(
            id=d.get("id", "mother"),
            name=d.get("name", ""),
            brand=d.get("brand", ""),
            total_outlets=int(d.get("total_outlets", 0)),
            regions=list(d.get("regions", [])),
            hq=d.get("hq", ""),
            governance_policies=dict(d.get("governance_policies", {})),
        )

    def to_dict(self) -> Dict:
        return {
            "id": self.id, "name": self.name, "brand": self.brand,
            "total_outlets": self.total_outlets, "regions": self.regions,
            "hq": self.hq, "governance_policies": self.governance_policies,
        }


@dataclass
class Outlet:
    """A child account — wraps a Salon with outlet-meta."""

    raw: Dict
    salon: Salon

    @property
    def id(self) -> str:
        return self.salon.id

    @property
    def name(self) -> str:
        return self.salon.name

    @property
    def code(self) -> str:
        return self.raw.get("outlet_code", self.salon.id.upper())

    @property
    def city(self) -> str:
        return self.salon.city

    @property
    def region(self) -> str:
        return self.raw.get("region", self.salon.city)

    @property
    def manager(self) -> str:
        return self.raw.get("manager", "")

    @property
    def status(self) -> str:
        return self.raw.get("status", "active")

    @property
    def opened(self) -> str:
        return self.raw.get("opened", "")

    @classmethod
    def from_dict(cls, d: Dict) -> "Outlet":
        return cls(raw=d, salon=Salon.from_dict(d))

    def to_dict(self) -> Dict:
        return dict(self.raw)


@dataclass
class Network:
    mother: MotherAccount
    outlets: List[Outlet]
    source_path: Optional[Path] = None

    @classmethod
    def load(cls, path: Path | str) -> "Network":
        p = Path(path)
        raw = json.loads(p.read_text(encoding="utf-8"))
        mother = MotherAccount.from_dict(raw.get("mother", {}))
        outlets = [Outlet.from_dict(d) for d in raw.get("outlets", [])]
        return cls(mother=mother, outlets=outlets, source_path=p)

    def by_id(self, outlet_id: str) -> Optional[Outlet]:
        for o in self.outlets:
            if o.id == outlet_id:
                return o
        return None

    def salons(self) -> List[Salon]:
        return [o.salon for o in self.outlets]

    def summary(self) -> Dict:
        return {
            "mother": self.mother.to_dict(),
            "outlet_count": len(self.outlets),
            "cities": sorted({o.city for o in self.outlets}),
            "regions": sorted({o.region for o in self.outlets}),
            "with_website": sum(1 for o in self.outlets if o.salon.website),
            "with_gbp": sum(1 for o in self.outlets if o.salon.google_listing),
        }
