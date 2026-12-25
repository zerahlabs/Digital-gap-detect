from pathlib import Path

from salon_gap.agents import Context, DigitalAuditAgent, GrowthStrategyAgent, SEOAEOGEOAgent
from salon_gap.collectors import FixtureFetcher
from salon_gap.models import Salon

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "data" / "fixtures"


def make_salon(**over):
    base = dict(
        id="glow-up-studio", name="Glow Up Studio", area="R.S. Puram",
        city="Coimbatore", state="Tamil Nadu",
        website="glowupsalon.in", phone="+91 98430 55210",
        whatsapp="919843055210", email="hello@glowupsalon.in",
        address="42/3 Avinashi Road, R.S. Puram, Coimbatore 641002",
        instagram="https://instagram.com/glowupstudiocbe",
        facebook="https://facebook.com/glowupstudiocbe",
        google_listing="https://maps.google.com/?cid=glowupstudio",
        competitors=["stylecraftsalon.in", "urbanlooks.in"],
        services=["haircut", "hair colour", "facial"],
        fixture="glow-up",
    )
    base.update(over)
    return Salon(**base)


def make_ctx(salon=None):
    salon = salon or make_salon()
    return Context(salon=salon, fetcher=FixtureFetcher(FIXTURES / salon.fixture),
                   offline=True)


# ============================================================ AUDIT =========
def test_audit_scores_mid_tier_salon():
    res = DigitalAuditAgent().run(make_ctx())
    assert res.score is not None
    assert 45 <= res.score.overall <= 90, res.score.overall
    assert res.score.grade in "ABCDEF"
    # dimension weights sum to 1
    assert abs(sum(d.weight for d in res.score.dimensions) - 1.0) < 1e-6
    # mid-tier salon should miss FAQ + map
    ids = {g.id for g in res.gaps}
    assert "aeo.no_faq" in ids or "aeo.no_faq_schema" in ids
    assert "conv.no_map" in ids


def test_audit_flags_missing_gbp_and_website_for_bare_salon():
    salon = make_salon(id="diva", name="Diva Beauty Parlour", area="Peelamedu",
                       website=None, google_listing=None, justdial=None,
                       instagram=None, facebook=None, fixture=None,
                       booking_url=None, whatsapp=None, competitors=[])
    ctx = Context(salon=salon, fetcher=FixtureFetcher(FIXTURES / "glow-up"),
                  offline=True)  # fetcher unused: no website
    res = DigitalAuditAgent().run(ctx)
    ids = {g.id for g in res.gaps}
    assert "web.no_website" in ids
    assert "local.no_gbp" in ids
    assert "social.none" in ids
    assert res.score.overall < 45


def test_audit_strengths_present_for_good_signals():
    res = DigitalAuditAgent().run(make_ctx())
    strengths = res.findings["strengths"]
    assert any("Booking" in s or "booking" in s for s in strengths) or strengths


# ============================================================ SEO ===========
def test_seo_agent_full_output():
    res = SEOAEOGEOAgent().run(make_ctx())
    f = res.findings
    assert f["seo"]["geo_in_title"] is False   # glow-up title lacks location
    assert f["aeo"]["faq_content"] is False
    assert f["geo"]["map_embed"] is False
    assert f["ai_visibility"]["index"] < 100
    assert f["hyperlocal"]["keywords_tracked"] >= 8
    assert len(f["hyperlocal"]["rankings"]) == f["hyperlocal"]["keywords_tracked"]
    assert f["hyperlocal"]["provider"] == "modelled"
    # competitor benchmark ran against 2 fixture rivals
    assert len(f["competitors"]) == 2
    assert all(c["health_score"] is not None for c in f["competitors"])
    # discoverability score exists with6 dimensions
    assert res.score is not None
    assert {d.key for d in res.score.dimensions} == {
        "seo", "aeo", "geo", "ai_visibility", "hyperlocal", "competitive"}


def test_seo_rankings_are_deterministic():
    a = SEOAEOGEOAgent().run(make_ctx()).findings["hyperlocal"]["rankings"]
    b = SEOAEOGEOAgent().run(make_ctx()).findings["hyperlocal"]["rankings"]
    assert a == b


def test_seo_detects_trailing_competitor():
    res = SEOAEOGEOAgent().run(make_ctx())
    ids = {g.id for g in res.gaps}
    assert "comp.behind_leader" in ids
    assert "comp.missing_table_stakes" in ids


def test_strong_salon_has_high_ai_visibility():
    salon = make_salon(id="style-craft-unisex", name="StyleCraft Unisex Salon",
                       area="Gandhipuram", website="stylecraftsalon.in",
                       booking_url="https://book.stylecraftsalon.in",
                       fixture="style-craft", competitors=["glowupsalon.in"],
                       phone="+91 90031 44120")
    res = SEOAEOGEOAgent().run(make_ctx(salon))
    f = res.findings
    assert f["ai_visibility"]["index"] >= 80, f["ai_visibility"]
    assert f["aeo"]["faq_schema"] is True
    assert f["geo"]["map_embed"] is True
    assert f["seo"]["geo_in_title"] is True


# ============================================================ GROWTH ========
def test_growth_synthesises_plan_from_both_agents():
    ctx = make_ctx()
    audit = DigitalAuditAgent().run(ctx)
    ctx.remember(audit)
    seo = SEOAEOGEOAgent().run(ctx)
    ctx.remember(seo)
    growth = GrowthStrategyAgent().run(ctx)

    f = growth.findings
    assert f["total_gaps"] >= 5
    assert 0 < f["urgency_index"] <= 100
    assert f["action_plan"]["now"], "critical/low-effort items must be scheduled now"
    assert f["executive_summary"].startswith("Glow Up Studio")
    assert f["estimated_points_recoverable"] > 0
    # de-duplication: every gap id unique
    ids = [g.id for g in growth.gaps]
    assert len(ids) == len(set(ids))
    # priorities sorted descending within the "now" horizon
    plan_now = f["action_plan"]["now"]
    assert plan_now[0]["priority_score"] >= plan_now[-1]["priority_score"]


def test_growth_dedupes_identical_gap_ids():
    from salon_gap.models import Channel, Gap, Severity, Effort
    g1 = Gap(id="dup", title="A", severity=Severity.MINOR, channel=Channel.SEO,
             description="d", recommendation="r", effort=Effort.LOW)
    g2 = Gap(id="dup", title="A", severity=Severity.CRITICAL, channel=Channel.SEO,
             description="d", recommendation="r", effort=Effort.LOW)
    merged = GrowthStrategyAgent._dedupe([g1, g2])
    assert len(merged) == 1
    assert merged[0].severity == Severity.CRITICAL
