"""Root-cause engine — *why is this salon underperforming?*

Consumes every agent result and produces causal chains with measured
evidence, business impact and linked fixes. This is the panel that answers
the owner's first question: "why?".

Each rule is a pure predicate over findings so results stay explainable,
testable and offline-reproducible.
"""

from __future__ import annotations

from typing import Dict, List, Optional

from .models import AgentResult, RootCause, Salon, Severity


class RootCauseEngine:
    version = "1.0.0"

    def analyse(self, salon: Salon, results: Dict[str, AgentResult]) -> List[RootCause]:
        audit = results.get("digital_audit")
        seo = results.get("seo_aeo_geo")
        ads = results.get("hyperlocal_ads")
        specialists = {k: v for k, v in results.items() if k.startswith("specialist.")}

        causes: List[RootCause] = []
        causes.append(self._invisible_in_local_search(salon, audit, seo))
        causes.append(self._booking_leakage(salon, audit))
        causes.append(self._losing_to_competitors(salon, audit, seo, specialists))
        causes.append(self._ai_blindspot(salon, seo))
        causes.append(self._trust_deficit(salon, audit, specialists))
        causes.append(self._paid_demand_capture(salon, ads, specialists))
        causes.append(self._tracking_blackhole(salon, ads))
        causes.append(self._content_thinness(salon, audit, seo))
        causes.append(self._mobile_friction(salon, audit))
        causes.append(self._reputation_decay(salon, specialists))

        out = [c for c in causes if c is not None]
        out.sort(key=lambda c: (-c.severity.weight, -c.confidence, c.id))
        return out

    # --------------------------------------------------------------- rules
    def _invisible_in_local_search(self, salon, audit, seo) -> Optional[RootCause]:
        if not audit or not seo:
            return None
        hyp = seo.findings.get("hyperlocal", {})
        top10 = hyp.get("top10_count", 0)
        tracked = hyp.get("keywords_tracked", 1) or 1
        geo = seo.findings.get("geo", {})
        gbp_ok = bool(salon.google_listing)
        if top10 / tracked >= 0.4 and gbp_ok and geo.get("near_me_ready"):
            return None

        missing = [k for k in ("map_embed", "geo_schema", "address_on_page", "pincode")
                   if not geo.get(k)]
        chain = []
        if not gbp_ok:
            chain.append("Google Business Profile not linked/claimed → no map-pack eligibility")
        if missing:
            chain.append("geo signals incomplete (" + ", ".join(missing) +
                         ") → weak proximity relevance")
        chain.append(f"only {top10}/{tracked} hyperlocal keywords in top 10 → "
                     "lost 'near me' impressions")
        chain.append("walk-ins divert to competitors who own the map pack")
        evidence = [
            f"hyperlocal top-10 rate: {round(100*top10/tracked)}%",
            f"avg position: {hyp.get('average_position') or 'n/a'}",
            f"GBP linked: {gbp_ok}",
        ]
        return RootCause(
            id="rc.invisible_local", title="Invisible in local (map-pack) search",
            category="visibility",
            severity=Severity.CRITICAL if not gbp_ok else Severity.MAJOR,
            chain=chain, evidence=evidence,
            business_impact="Every 'salon near me' search you don't appear in is a "
                            "walk-in handed to the shop three streets over.",
            confidence=0.9,
            fixes=["local.no_gbp", "geo.no_map_embed", "geo.no_geo_schema",
                   "geo.no_area_coverage"],
        )

    def _booking_leakage(self, salon, audit) -> Optional[RootCause]:
        if not audit:
            return None
        conv = next((d for d in (audit.score.dimensions if audit.score else [])
                     if d.key == "conversion"), None)
        if not conv or conv.score >= 75:
            return None
        failed = [k for k, v in conv.checks.items() if not v]
        chain = [
            "conversion surface incomplete (" + ", ".join(failed[:4]) + ")",
            "interested visitors hit dead-ends → bounce to WhatsApp-less alternatives",
            "traffic that exists never becomes a booking (silent revenue leak)",
        ]
        return RootCause(
            id="rc.booking_leakage", title="Booking funnel leaks visitors",
            category="conversion",
            severity=Severity.MAJOR if conv.score >= 40 else Severity.CRITICAL,
            chain=chain,
            evidence=[f"conversion dimension: {conv.score:.0f}/100",
                      f"failed checks: {', '.join(failed)}"],
            business_impact="Est. 20-40% of would-be bookings drop at the "
                            "call-to-action stage.",
            confidence=0.85,
            fixes=["conv.no_cta", "conv.no_whatsapp", "conv.no_phone",
                   "conv.no_booking_url", "conv.no_path"],
        )

    def _losing_to_competitors(self, salon, audit, seo, specialists) -> Optional[RootCause]:
        if not seo:
            return None
        comp = seo.findings.get("competitors", [])
        scored = [c for c in comp if c.get("health_score") is not None]
        if not scored:
            return None
        best = max(scored, key=lambda c: c["health_score"])
        kg = seo.findings.get("keyword_gap", {})
        own = audit.score.overall if (audit and audit.score) else None
        material = (own is not None and best["health_score"] - own >= 8) or \
            (kg.get("losing_count", 0) >= 4)
        if not material:
            return None
        leader_strengths = best.get("strengths", [])[:4]
        chain = [
            f"{best['name']} benchmarks {best['health_score']}/100 with edge in: "
            + (", ".join(leader_strengths) or "n/a"),
            f"you're losing {kg.get('losing_count', 0)} tracked keywords",
            "shoppers comparing options shortlist the stronger digital storefront",
            "demand compounds to the leader every month",
        ]
        return RootCause(
            id="rc.outmaneuvered", title="Being out-maneuvered by stronger competitors",
            category="competition",
            severity=Severity.MAJOR,
            chain=chain,
            evidence=[f"{c['name']}: {c['health_score']}" for c in scored[:4]]
                     + [f"losing keywords: {', '.join(kg.get('losing', [])[:5])}"],
            business_impact="Share shifts to rivals on every comparison journey "
                            "('best salon in <city>').",
            confidence=0.8,
            fixes=["comp.behind_leader", "comp.missing_table_stakes"],
        )

    def _ai_blindspot(self, salon, seo) -> Optional[RootCause]:
        if not seo:
            return None
        ai = seo.findings.get("ai_visibility", {})
        idx = ai.get("index", 100)
        if idx >= 65:
            return None
        missing = [f["label"] for f in ai.get("factors", {}).values()
                   if not f.get("passed") and f.get("weight", 0) >= 0.10][:4]
        chain = [
            "AI assistants can't extract a reliable entity for this salon "
            + (f"(missing: {', '.join(missing)})" if missing else ""),
            "answers to 'best salon in " + salon.city + "' describe competitors instead",
            "zero share of the fast-growing conversational discovery channel",
        ]
        return RootCause(
            id="rc.ai_blindspot", title=f"AI-blind (visibility {idx}/100)",
            category="visibility",
            severity=Severity.MAJOR if idx >= 30 else Severity.CRITICAL,
            chain=chain,
            evidence=[f"AI visibility index: {idx}/100 ({ai.get('grade')})",
                      "missing: " + (", ".join(missing) or "n/a")],
            business_impact="When customers ask ChatGPT/Gemini for salon "
                            "recommendations, this brand is absent from the answer.",
            confidence=0.85,
            fixes=["ai.low_visibility", "aeo.missing_faq", "aeo.no_llms_txt"],
        )

    def _trust_deficit(self, salon, audit, specialists) -> Optional[RootCause]:
        rep = specialists.get("specialist.reputation")
        on_site_reviews = False
        if audit:
            ct = next((d for d in (audit.score.dimensions if audit.score else [])
                       if d.key == "content_trust"), None)
            on_site_reviews = bool(ct and ct.checks.get("testimonials"))
        rating = None
        review_count = None
        if rep:
            rating = rep.findings.get("avg_rating")
            review_count = rep.findings.get("review_count")
        if on_site_reviews and (rating is None or rating >= 4.3):
            return None
        chain = []
        if not on_site_reviews:
            chain.append("no testimonials/ratings shown on the website")
        if rating is not None and rating < 4.2:
            chain.append(f"platform rating {rating}/5 below the 4.2 trust threshold")
        if review_count is not None and review_count < 100:
            chain.append(f"only {review_count} reviews — thin social proof vs "
                         "established rivals")
        if not chain:
            return None
        chain.append("shoppers distrust → click-through never converts")
        return RootCause(
            id="rc.trust_deficit", title="Trust deficit at the decision moment",
            category="trust",
            severity=Severity.MAJOR,
            chain=chain,
            evidence=[f"on-site testimonials: {on_site_reviews}",
                      f"platform rating: {rating}", f"review count: {review_count}"],
            business_impact="Even clicked-through visitors hesitate; conversion "
                            "rate stays below category benchmarks (~8-12%).",
            confidence=0.75,
            fixes=["content.no_reviews_on_site", "rep.low_rating",
                   "rep.review_generation_missing"],
        )

    def _paid_demand_capture(self, salon, ads, specialists) -> Optional[RootCause]:
        if not ads:
            return None
        f = ads.findings
        sov = f.get("share_of_voice_pct", 0)
        comp_spend = f.get("competitor_spend_band", {})
        our_active = any(v.get("passed") for k, v in
                         f.get("ad_readiness", {}).get("factors", {}).items()
                         if k in ("google_ads_active", "meta_ads_active"))
        if sov >= 30 and our_active:
            return None
        if not comp_spend and sov == 0 and not our_active:
            # nobody advertises — different story (no paid channel at all)
            chain = ["no paid acquisition channel exists at all",
                     "growth depends 100% on organic/word-of-mouth",
                     "competitors can buy the demand you'd otherwise earn"]
            sev = Severity.MINOR
        else:
            chain = [
                f"competitor paid pressure ({', '.join(list(comp_spend)[:3]) or 'rivals'}) "
                f"vs our SOV {sov}%",
                "local SERP/Meta inventory sold to others → demand captured pre-visit",
                "you only see the customers who already chose you",
            ]
            sev = Severity.MAJOR
        return RootCause(
            id="rc.paid_vacuum", title="Paid demand captured by competitors",
            category="demand",
            severity=sev,
            chain=chain,
            evidence=[f"our SOV: {sov}%",
                      f"competitor est. monthly spend: {comp_spend}",
                      f"our spend band: {f.get('our_spend_band')}"],
            business_impact="Catchment buyers seeing ads elsewhere never enter "
                            "your funnel; CAC advantage accrues to advertisers.",
            confidence=0.7,
            fixes=["ads.ad_vacuum", "ads.sov_dominated", "ads.brand_theft",
                   "ads.no_conversion_tracking"],
        )

    def _tracking_blackhole(self, salon, ads) -> Optional[RootCause]:
        if not ads:
            return None
        f = ads.findings
        tags = f.get("tracking_tags", {})
        if tags.get("google_ads_tag") or tags.get("meta_pixel"):
            return None
        if not salon.website:
            return None
        return RootCause(
            id="rc.tracking_blackhole", title="Marketing is flying blind (no tracking)",
            category="tracking",
            severity=Severity.MAJOR,
            chain=[
                "no conversion tag / pixel on the site",
                "marketing automation can't attribute bookings to sources",
                "budget decisions run on gut feel → wasted spend & missed winners",
            ],
            evidence=[f"google ads tag: {tags.get('google_ads_tag')}",
                      f"meta pixel: {tags.get('meta_pixel')}",
                      f"analytics: {tags.get('analytics')}"],
            business_impact="Every rupee of future ad spend is unmeasurable until "
                            "this is fixed — automation stays switched off.",
            confidence=0.9,
            fixes=["ads.no_conversion_tracking", "ads.no_meta_pixel",
                   "ads.no_analytics"],
        )

    def _content_thinness(self, salon, audit, seo) -> Optional[RootCause]:
        if not audit:
            return None
        # content dimension + geo content signals
        ct = next((d for d in (audit.score.dimensions if audit.score else [])
                   if d.key == "content_trust"), None)
        geo_content = bool(seo and seo.findings.get("geo", {}).get("area_coverage")) \
            if seo else False
        if ct and ct.score >= 75 and geo_content:
            return None
        chain = []
        if ct and ct.score < 75:
            failed = [k for k, v in ct.checks.items() if not v]
            chain.append("content depth gaps: " + ", ".join(failed))
        if seo and not seo.findings.get("geo", {}).get("area_coverage", True):
            chain.append("no service-area content → long-tail 'salon near <area>' "
                         "queries unanswerable")
        chain.append("thin, non-local content ranks for nothing competitive")
        chain.append("organic traffic plateaus regardless of other fixes")
        return RootCause(
            id="rc.content_thin", title="Content too thin / not local enough",
            category="visibility",
            severity=Severity.MAJOR,
            chain=chain,
            evidence=[f"content_trust: {ct.score:.0f}/100" if ct else "n/a",
                      f"area coverage: {geo_content}"],
            business_impact="Long-tail high-intent searches go to content-rich "
                            "competitors and aggregators.",
            confidence=0.75,
            fixes=["content.no_services", "content.no_pricing",
                   "geo.no_area_coverage", "seo.geo_not_in_content"],
        )

    def _mobile_friction(self, salon, audit) -> Optional[RootCause]:
        if not audit:
            return None
        web = next((d for d in (audit.score.dimensions if audit.score else [])
                    if d.key == "website"), None)
        if not web or web.score >= 80:
            return None
        failed = [k for k, v in web.checks.items() if not v]
        critical_failed = [k for k in failed if k in ("https", "mobile_viewport", "has_website")]
        if not critical_failed:
            return None
        return RootCause(
            id="rc.mobile_friction", title="Mobile foundation broken",
            category="conversion",
            severity=Severity.CRITICAL,
            chain=[
                "site fails mobile basics (" + ", ".join(critical_failed) + ")",
                "~85% of salon searches happen on phones → instant bounce",
                "Google also demotes non-mobile-friendly pages in mobile SERPs",
            ],
            evidence=[f"website dimension: {web.score:.0f}/100",
                      f"failed: {', '.join(failed)}"],
            business_impact="Mobile visitors — the majority — leave before seeing "
                            "an offer.",
            confidence=0.9,
            fixes=["web.no_viewport", "web.no_https", "web.no_website"],
        )

    def _reputation_decay(self, salon, specialists) -> Optional[RootCause]:
        rep = specialists.get("specialist.reputation")
        if not rep:
            return None
        f = rep.findings
        response_rate = f.get("response_rate_pct")
        velocity = f.get("review_velocity_per_month")
        if (response_rate is None or response_rate >= 70) and \
                (velocity is None or velocity >= 8):
            return None
        chain = []
        if response_rate is not None and response_rate < 70:
            chain.append(f"only {response_rate}% of reviews get an owner response")
        if velocity is not None and velocity < 8:
            chain.append(f"review velocity {velocity}/month — stagnant proof base")
        chain.append("stale/unanswered reviews drag local ranking & trust")
        chain.append("algorithmic feedback loop: fewer new reviews → less visibility")
        return RootCause(
            id="rc.reputation_decay", title="Reputation engine idling",
            category="trust",
            severity=Severity.MAJOR if (response_rate or 0) < 50 else Severity.MINOR,
            chain=chain,
            evidence=[f"response rate: {response_rate}%",
                      f"velocity: {velocity}/mo"],
            business_impact="Local ranking decay + shoppers picking rivals with "
                            "fresher, answered reviews.",
            confidence=0.7,
            fixes=["rep.unanswered_reviews", "rep.review_generation_missing"],
        )
