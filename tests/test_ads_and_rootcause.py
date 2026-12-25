from pathlib import Path

from salon_gap.ads import HyperlocalAdsAgent, load_snapshot
from salon_gap.agents import Context, DigitalAuditAgent, SEOAEOGEOAgent
from salon_gap.collectors import FixtureFetcher
from salon_gap.models import Salon
from salon_gap.rootcause import RootCauseEngine

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "data" / "fixtures"


def ctx_for(fixture: str, **over) -> Context:
    base = dict(
        id=fixture, name="Naturals — X", area="Adyar", city="Chennai",
        website=f"www.naturalsalon.com/{fixture.replace('naturals-', '')}",
        fixture=fixture,
        address="12, 2nd Avenue, Adyar, Chennai 640020",
        phone="+91 98400 11223",
        google_listing="https://maps.google.com/?cid=x",
        competitors=["greentrends.in"],
        services=["haircut", "facial"],
    )
    base.update(over)
    salon = Salon(**base)
    return Context(salon=salon,
                   fetcher=FixtureFetcher(FIX / fixture, shared_root=FIX / "_shared"),
                   fixture_path=FIX / fixture,
                   shared_fixture_path=FIX / "_shared",
                   offline=True)


def test_snapshot_loading():
    s = load_snapshot(FIX / "naturals-adyar")
    assert s.available and s.our_ads["google_ads_active"] is True
    empty = load_snapshot(None)
    assert not empty.available


def test_ads_agent_strong_vs_mid():
    strong = HyperlocalAdsAgent().run(ctx_for("naturals-adyar"))
    mid = HyperlocalAdsAgent().run(ctx_for("naturals-t-nagar"))
    sr = strong.findings["ad_readiness"]["score"]
    mr = mid.findings["ad_readiness"]["score"]
    assert sr > mr, (sr, mr)
    assert sr >= 60
    mid_ids = {g.id for g in mid.gaps}
    assert "ads.ad_vacuum" in mid_ids          # rivals advertise, outlet doesn't
    assert "ads.brand_theft" in mid_ids        # competitor bids on brand term
    assert "ads.no_meta_pixel" in mid_ids      # mid site has no pixel
    strong_ids = {g.id for g in strong.gaps}
    assert "ads.ad_vacuum" not in strong_ids
    # SOV war table exists
    assert strong.findings["sov_breakdown"]


def test_ads_agent_no_website_is_critical():
    salon = Salon(id="x", name="X", area="A", city="C", website=None)
    ctx = Context(salon=salon, fetcher=FixtureFetcher(FIX / "glow-up"),
                  offline=True)
    res = HyperlocalAdsAgent().run(ctx)
    assert any(g.id == "ads.no_site_no_tracking" and
               g.severity.value == "critical" for g in res.gaps)


def _phase1(fixture: str, **over) -> Context:
    ctx = ctx_for(fixture, **over)
    for agent in (DigitalAuditAgent(), SEOAEOGEOAgent(), HyperlocalAdsAgent()):
        ctx.remember(agent.run(ctx))
    return ctx


def test_rootcause_chains_for_mid_outlet():
    ctx = _phase1("naturals-t-nagar")
    causes = RootCauseEngine().analyse(ctx.salon, ctx.prior)
    ids = {c.id for c in causes}
    assert "rc.invisible_local" in ids          # no map/geo schema
    assert "rc.paid_vacuum" in ids              # competitors advertise
    assert "rc.tracking_blackhole" in ids       # no tags at all
    for c in causes:
        assert c.chain and c.evidence and c.business_impact
        assert 0 < c.confidence <= 1


def test_rootcause_strong_outlet_is_quiet():
    ctx = _phase1("naturals-adyar")
    causes = RootCauseEngine().analyse(ctx.salon, ctx.prior)
    ids = {c.id for c in causes}
    # strong outlet should not be flagged for booking/tracking/mobile
    assert "rc.booking_leakage" not in ids
    assert "rc.tracking_blackhole" not in ids
    assert "rc.mobile_friction" not in ids


def test_rootcause_no_website_outlet():
    salon = Salon(id="n", name="N", area="A", city="C", website=None)
    ctx = Context(salon=salon, fetcher=FixtureFetcher(FIX / "glow-up"),
                  offline=True)
    for agent in (DigitalAuditAgent(), SEOAEOGEOAgent(), HyperlocalAdsAgent()):
        ctx.remember(agent.run(ctx))
    causes = RootCauseEngine().analyse(salon, ctx.prior)
    ids = {c.id for c in causes}
    assert "rc.mobile_friction" in ids
    assert "rc.invisible_local" in ids
