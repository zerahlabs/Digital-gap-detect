from pathlib import Path

from salon_gap.agents import Context, DigitalAuditAgent, SEOAEOGEOAgent
from salon_gap.agents.specialists import (
    SPECIALIST_META,
    SPECIALIST_REGISTRY,
    get_specialist,
)
from salon_gap.ads import HyperlocalAdsAgent
from salon_gap.collectors import FixtureFetcher
from salon_gap.models import Salon
from salon_gap.supervisor import SupervisorAgent, summon_by_name

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "data" / "fixtures"


def make_ctx(fixture="naturals-t-nagar", **over) -> Context:
    slug = fixture.replace("naturals-", "")
    base = dict(
        id=fixture, name="Naturals — X", area="T. Nagar", city="Chennai",
        website=f"www.naturalsalon.com/{slug}", fixture=fixture,
        address="9, Usman Road, Chennai 600017", phone="+91 98410 77889",
        google_listing="https://maps.google.com/?cid=x",
        instagram="https://instagram.com/x",
        competitors=["greentrends.in", "looksalon.in"],
        services=["haircut", "facial"],
    )
    base.update(over)
    salon = Salon(**base)
    ctx = Context(salon=salon,
                  fetcher=FixtureFetcher(FIX / fixture, shared_root=FIX / "_shared"),
                  fixture_path=FIX / fixture,
                  shared_fixture_path=FIX / "_shared", offline=True)
    for a in (DigitalAuditAgent(), SEOAEOGEOAgent(), HyperlocalAdsAgent()):
        ctx.remember(a.run(ctx))
    return ctx


def test_registry_complete():
    assert set(SPECIALIST_REGISTRY) == {"ads", "competitor", "reputation",
                                        "technical", "content"}
    for k, meta in SPECIALIST_META.items():
        assert meta["label"] and meta["description"] and meta["triggers"]
        assert k in SPECIALIST_REGISTRY


def test_supervisor_summons_on_triggers():
    ctx = make_ctx()
    decisions = SupervisorAgent().decide(ctx)
    keys = {d.specialist for d in decisions}
    assert "competitor" in keys      # rival outbenchmarks
    assert "ads" in keys             # ad vacuum / brand theft
    assert "reputation" in keys      # reviews fixture < 4.2
    for d in decisions:
        assert d.reason and d.triggered_by == "supervisor"


def test_supervisor_execute_records_and_isolates_failures():
    ctx = make_ctx()
    decisions = SupervisorAgent().decide(ctx)
    results = SupervisorAgent().execute(ctx, decisions)
    assert len(results) == len(decisions)
    for res in results:
        assert res.agent.startswith("specialist.")
        assert "_summon" in res.findings
    records = SupervisorAgent.records(results, decisions)
    assert all(r.reason for r in records)


def test_manual_summon_by_name():
    ctx = make_ctx()
    res = summon_by_name(ctx, "reputation", reason="unit test",
                         triggered_by="mcp")
    assert res.findings.get("avg_rating") is not None
    assert res.findings["_summon"]["triggered_by"] == "mcp"
    assert res.gaps  # low rating + slow response produce gaps


def test_competitor_battlecards():
    ctx = make_ctx()
    res = get_specialist("competitor").run(ctx)
    cards = res.findings["battlecards"]
    assert len(cards) == 2
    for c in cards:
        assert c["reachable"] and c["threat_level"] in ("high", "medium", "low")
        assert c["how_to_beat"]
    # greentrends profile loaded from shared fixtures
    greent = next(c for c in cards if c["name"] == "Greentrends")
    assert greent["profile"]["price_index"] == 0.92


def test_content_specialist_flags_missing_area_pages():
    ctx = make_ctx("naturals-peek", area="Peelamedu", city="Coimbatore",
                   website="www.naturalsalon.com/peek")
    res = get_specialist("content").run(ctx)
    ids = {g.id for g in res.gaps}
    assert "spec.content.no_area_pages" in ids
    assert "spec.content.keyword_coverage" in ids
    assert res.findings["keyword_coverage"]["coverage_pct"] < 60
