from pathlib import Path

from naturals.accounts import Network
from naturals.governance import AUTOMATION_RULES, aggregate
from naturals.ops.pipeline import report_from_dict

ROOT = Path(__file__).resolve().parents[1]


def test_network_load_mother_child():
    net = Network.load(ROOT / "data" / "naturals_network.json")
    assert net.mother.name == "Naturals Salon"
    assert net.mother.total_outlets >= 1000
    assert len(net.outlets) == 10
    o = net.by_id("naturals-adyar")
    assert o is not None and o.city == "Chennai" and o.manager
    assert o.salon.website.endswith("adyar")
    assert net.by_id("nope") is None
    s = net.summary()
    assert s["with_website"] == 7 and s["with_gbp"] == 6


def test_governance_aggregate_from_reports():
    net = Network.load(ROOT / "data" / "naturals_network.json")
    reports = []
    import json
    out = ROOT / "output"
    for o in net.outlets:
        files = sorted(out.glob(f"{o.id}_*.json"))
        if files:
            reports.append(report_from_dict(
                json.loads(files[-1].read_text(encoding="utf-8"))))
    assert len(reports) >= 5, "expected prior run reports in output/"

    gov = aggregate(reports, mother=net.mother.to_dict())
    h = gov["health"]
    assert 0 < h["average"] <= 100
    assert set(h["distribution"]) == set("ABCDEF")
    assert gov["kpis"]["critical_gaps"] >= 1
    assert gov["at_risk"], "some outlets should breach policy (<60)"
    assert gov["systemic_issues"], "network-wide gaps should surface"
    assert gov["root_causes_network"]
    assert len(gov["automation_rules"]) == len(AUTOMATION_RULES)
    # R2 fires for at-risk outlets; R1 is always armed
    r2 = next(r for r in gov["automation_rules"] if r["id"] == "R2")
    assert r2["status"] == "firing" and r2["matches"] == len(gov["at_risk"])
    r1 = next(r for r in gov["automation_rules"] if r["id"] == "R1")
    assert r1["status"] == "armed" and r1["next_run"]
    # outliers flagged when spread exists
    assert isinstance(gov["outliers"], list)


def test_report_roundtrip():
    import json
    files = sorted((ROOT / "output").glob("naturals-adyar_*.json"))
    assert files, "run the pipeline first"
    data = json.loads(files[-1].read_text(encoding="utf-8"))
    rep = report_from_dict(data)
    assert rep.salon.id == "naturals-adyar"
    assert rep.health.overall == data["overall_health_score"]
    assert rep.ads is not None and rep.ads.agent == "hyperlocal_ads"
    assert any(s.agent.startswith("specialist.") for s in rep.specialists)
    # A-grade outlet: no *material* underperformance flagged → quiet list
    assert isinstance(rep.root_causes, list)
    # re-serialise keeps the essentials
    again = rep.to_dict()
    assert again["overall_health_score"] == data["overall_health_score"]
    assert len(again["root_causes"]) == len(data["root_causes"])

    # a weak outlet must carry full causal chains through the roundtrip
    peek_files = sorted((ROOT / "output").glob("naturals-peek_*.json"))
    assert peek_files
    peek = report_from_dict(
        json.loads(peek_files[-1].read_text(encoding="utf-8")))
    assert peek.root_causes, "weak outlet must have root causes"
    rc = peek.root_causes[0]
    assert rc.chain and rc.evidence and rc.business_impact and rc.fixes
