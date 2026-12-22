"""Hyperlocal ads intelligence — *is this salon capturing local paid demand?*

Two evidence sources, both behind one interface:

  1. **On-site tracking forensics** — Google Ads tags (AW-/G-), gtag, Google
     Tag Manager, Meta pixel, LinkedIn/TikTok pixels, conversion events.
     Detected from fetched HTML (works live and offline).
  2. **Ads snapshot** (`ads_snapshot.json` in the salon's fixture dir, or a
     future live provider) — modelled local SERP paid slots, Meta Ad Library
     activity, JustDial sponsored placements, Google Business Profile offers,
     competitor estimated spend and share-of-voice.

Outputs: ad-readiness score (0-100), share-of-voice model, spend bands,
and gaps (tracking black-holes, brand-keyword theft, ad vacuums).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from .models import AgentResult, Channel, Effort, Gap, Salon, Severity
from .agents.base import Context, SubAgent

AGENT_NAME = "hyperlocal_ads"

# on-site tracking tags → (key, label, weight)
TAG_SIGNALS = {
    "google_ads_tag": (0.16, "Google Ads tag (AW-/gtag conversion)"),
    "google_tag_manager": (0.12, "Google Tag Manager container"),
    "meta_pixel": (0.16, "Meta (Facebook) pixel"),
    "conversion_event": (0.14, "Explicit conversion event (book/purchase)"),
    "analytics": (0.10, "Web analytics (GA4/other)"),
    "remarketing_tag": (0.10, "Remarketing/audience tag"),
    "offer_landing": (0.12, "Offer/campaign landing path"),
    "utm_discipline": (0.10, "Campaign (UTM) discipline on internal links"),
}

# snapshot-derived signals → (key, label, weight)
SNAP_SIGNALS = {
    "google_ads_active": (0.16, "Google Ads campaigns running"),
    "meta_ads_active": (0.14, "Meta campaigns running"),
    "gbp_offers": (0.12, "Google Business Profile offers/posts (30d)"),
    "justdial_sponsored": (0.10, "JustDial sponsored placement"),
    "brand_keywords_protected": (0.16, "Own brand keywords defended in SERPs"),
    "conversion_tracking_live": (0.16, "Conversion tracking confirmed live"),
    "ad_creative_freshness": (0.16, "Creative refreshed (< 45 days)"),
}


@dataclass
class AdsSnapshot:
    """Structured view of the ads fixture / provider payload."""

    raw: Dict = field(default_factory=dict)
    available: bool = False

    @property
    def our_ads(self) -> Dict:
        return self.raw.get("our_ads", {})

    @property
    def google_serp_paid(self) -> List[Dict]:
        return self.raw.get("google_serp_paid", [])

    @property
    def meta_competitors(self) -> List[Dict]:
        return self.raw.get("meta_competitors", [])

    @property
    def justdial(self) -> Dict:
        return self.raw.get("justdial", {})

    @property
    def gbp_offers(self) -> int:
        return int(self.raw.get("gbp_offer_posts_30d", 0))

    @property
    def competitor_spend(self) -> Dict[str, int]:
        return self.raw.get("competitor_monthly_est_spend", {})

    @property
    def our_spend_band(self) -> str:
        return self.raw.get("our_monthly_est_spend_band", "unknown")


def load_snapshot(fixture_path: Optional[Path]) -> AdsSnapshot:
    if not fixture_path:
        return AdsSnapshot()
    p = fixture_path / "ads_snapshot.json"
    if not p.exists():
        return AdsSnapshot()
    try:
        return AdsSnapshot(raw=json.loads(p.read_text(encoding="utf-8")), available=True)
    except (json.JSONDecodeError, OSError):
        return AdsSnapshot()


class HyperlocalAdsAgent(SubAgent):
    """Digital-ads forensics + local competitive ad pressure."""

    name = AGENT_NAME
    version = "1.0.0"

    def run(self, ctx: Context) -> AgentResult:
        salon = ctx.salon
        ctx.event(self.name, "running", "analysing tracking tags & ad snapshots")
        errors: List[str] = []
        gaps: List[Gap] = []

        html_blob = self._page_blob(ctx, salon, errors)
        tags = self._detect_tags(html_blob)
        snapshot = load_snapshot(ctx.fixture_path)
        if not snapshot.available:
            errors.append("no ads snapshot (offline provider) — on-site tags only")

        # ---- ad readiness score ------------------------------------------
        factors: Dict[str, bool] = {}
        for key, (w, _label) in TAG_SIGNALS.items():
            factors[key] = tags.get(key, False)

        snap_ok = snapshot.available
        snap_factors = self._snapshot_factors(snapshot, tags)
        for key, (w, _label) in SNAP_SIGNALS.items():
            factors[key] = snap_factors.get(key, False) if snap_ok else False

        tag_score = 100.0 * sum(
            w for k, (w, _) in TAG_SIGNALS.items() if factors.get(k)
        )
        snap_score = 100.0 * sum(
            w for k, (w, _) in SNAP_SIGNALS.items() if factors.get(k)
        )
        readiness = round(
            (tag_score * 0.45 + snap_score * 0.55) if snap_ok else tag_score, 1
        )

        # ---- share of voice (modelled from snapshot) ----------------------
        sov = self._share_of_voice(snapshot, salon)

        # ---- gaps ---------------------------------------------------------
        gaps += self._tracking_gaps(salon, factors, tags)
        gaps += self._pressure_gaps(salon, snapshot, sov, factors)

        # ---- findings -------------------------------------------------------
        findings = {
            "ad_readiness": {
                "score": readiness,
                "grade": self._grade(readiness),
                "factors": {
                    k: {"passed": v,
                        "label": (TAG_SIGNALS.get(k) or SNAP_SIGNALS.get(k))[1],
                        "weight": (TAG_SIGNALS.get(k) or SNAP_SIGNALS.get(k))[0],
                        "source": "site" if k in TAG_SIGNALS else "snapshot"}
                    for k, v in factors.items()
                },
                "tag_score": round(tag_score, 1),
                "snapshot_score": round(snap_score, 1) if snap_ok else None,
            },
            "tracking_tags": tags,
            "snapshot_available": snap_ok,
            "share_of_voice_pct": sov["our_pct"],
            "sov_breakdown": sov["breakdown"],
            "our_ads": snapshot.our_ads,
            "our_spend_band": snapshot.our_spend_band if snap_ok else "unknown",
            "competitor_spend_band": snapshot.competitor_spend,
            "paid_slots_on_hyperlocal_serps": snapshot.google_serp_paid[:8],
            "meta_competitor_activity": snapshot.meta_competitors,
            "gbp_offer_posts_30d": snapshot.gbp_offers,
            "justdial_sponsored": snapshot.justdial,
        }

        ctx.event(self.name, "done",
                  f"ad readiness {readiness}/100, SOV {sov['our_pct']}%")
        return self._result(findings=findings, gaps=gaps, score=None, errors=errors)

    # ------------------------------------------------------------- helpers
    @staticmethod
    def _page_blob(ctx: Context, salon: Salon, errors: List[str]) -> str:
        if not salon.website:
            return ""
        url = salon.website if salon.website.startswith("http") else "https://" + salon.website
        res = ctx.fetcher.get(url)
        if not res.ok:
            errors.append(f"website fetch failed: {res.error or res.status}")
            return ""
        # also pull a linked sub-page for tag coverage
        blob = res.body
        m = re.search(r'href="([^"]*(?:book|offer|campaign|landing)[^"]*)"', res.body, re.I)
        if m:
            sub = ctx.fetcher.get(m.group(1) if m.group(1).startswith("http")
                                  else url.rstrip("/") + "/" + m.group(1).lstrip("/"))
            if sub.ok:
                blob += "\n" + sub.body
        return blob

    @staticmethod
    def _detect_tags(html: str) -> Dict[str, bool]:
        low = html.lower()
        return {
            "google_ads_tag": bool(re.search(r"aw-\d{6,}|googletagmanager\.com/gtag/js|gtag\(", low))
            and bool(re.search(r"AW-\d+|conversion|gtag\('config'", html)),
            "google_tag_manager": "googletagmanager.com/gtm.js" in low,
            "meta_pixel": ("fbq(" in low or "facebook.net/en_US/fbevents.js" in low),
            "conversion_event": bool(re.search(
                r"conversion|gtag\('event'|track\(['\"]Purchase|book_success", low)),
            "analytics": ("google-analytics.com/analytics.js" in low or "ga(" in low
                          or "gtag/js" in low),
            "remarketing_tag": bool(re.search(r"remarketing|audience|awct\(|googletag", low)),
            "offer_landing": bool(re.search(r"/offers?|/campaign|/promo|coupon|discount", low)),
            "utm_discipline": bool(re.search(r"[?&]utm_", low)),
        }

    @staticmethod
    def _snapshot_factors(s: AdsSnapshot, tags: Dict[str, bool]) -> Dict[str, bool]:
        if not s.available:
            return {}
        our = s.our_ads
        brand_defended = any(
            p.get("advertiser_is_our_brand") for p in s.google_serp_paid
        ) or our.get("brand_keywords_defended", False)
        return {
            "google_ads_active": bool(our.get("google_ads_active")),
            "meta_ads_active": bool(our.get("meta_ads_active")),
            "gbp_offers": s.gbp_offers > 0,
            "justdial_sponsored": bool(s.justdial.get("sponsored")),
            "brand_keywords_protected": brand_defended,
            "conversion_tracking_live": tags.get("google_ads_tag") and
                bool(our.get("conversion_tracking_confirmed")),
            "ad_creative_freshness": bool(our.get("creative_last_updated_days", 999) <= 45),
        }

    @staticmethod
    def _share_of_voice(s: AdsSnapshot, salon: Salon) -> Dict:
        """Modelled paid SOV: weighted by active campaigns + spend bands."""
        if not s.available:
            return {"our_pct": 0.0, "breakdown": []}
        weights: Dict[str, float] = {}

        def add(name: str, w: float) -> None:
            weights[name] = weights.get(name, 0.0) + w

        our = s.our_ads
        if our.get("google_ads_active"):
            add(salon.name, 3.0 + (2.0 if our.get("conversion_tracking_confirmed") else 0))
        if our.get("meta_ads_active"):
            add(salon.name, 2.0)
        for p in s.google_serp_paid:
            if p.get("advertiser") and not p.get("advertiser_is_our_brand"):
                add(p["advertiser"], 2.5)
        for c in s.meta_competitors:
            add(c.get("name", "?"), 1.0 + 0.5 * int(c.get("campaigns", 1)))
        if s.justdial.get("sponsored"):
            for c in s.justdial.get("sponsored_competitors", []):
                add(c, 1.5)
        total = sum(weights.values()) or 1.0
        breakdown = sorted(
            ({"name": k, "share_pct": round(100 * v / total, 1)}
             for k, v in weights.items()),
            key=lambda d: -d["share_pct"],
        )
        our_pct = round(100.0 * weights.get(salon.name, 0.0) / total, 1)
        return {"our_pct": our_pct, "breakdown": breakdown}

    # ---------------------------------------------------------------- gaps
    def _tracking_gaps(self, salon: Salon, factors: Dict[str, bool],
                       tags: Dict[str, bool]) -> List[Gap]:
        gaps: List[Gap] = []
        if not salon.website:
            gaps.append(Gap(
                id="ads.no_site_no_tracking", title="No website → no paid-traffic foundation",
                severity=Severity.CRITICAL, channel=Channel.BOOKING,
                description="There is no destination to send ad traffic to and no "
                            "surface to measure conversions.",
                recommendation="Ship a booking landing page first; ads without one "
                               "burn budget.",
                effort=Effort.HIGH, score_impact=5.0,
            ))
            return gaps
        if not factors.get("google_ads_tag") and not factors.get("google_tag_manager"):
            gaps.append(Gap(
                id="ads.no_conversion_tracking", title="No Google Ads / conversion tracking",
                severity=Severity.MAJOR, channel=Channel.SOCIAL,
                description="No AW- tag, gtag conversion or GTM container found — "
                            "any Google Ads spend would be unmeasurable and "
                            "unoptimisable.",
                recommendation="Install Google Tag Manager + a conversion action for "
                               "'booking submitted' before spending on ads.",
                effort=Effort.LOW, score_impact=3.0,
            ))
        if not factors.get("meta_pixel"):
            gaps.append(Gap(
                id="ads.no_meta_pixel", title="Meta pixel not installed",
                severity=Severity.MAJOR, channel=Channel.SOCIAL,
                description="Without the Meta pixel you cannot retarget website "
                            "visitors or build lookalike audiences for Instagram ads — "
                            "the primary salon discovery channel.",
                recommendation="Install the Meta pixel (via GTM) with "
                               "'ViewContent' + 'Contact' events.",
                effort=Effort.LOW, score_impact=2.5,
            ))
        if not factors.get("analytics"):
            gaps.append(Gap(
                id="ads.no_analytics", title="No web analytics detected",
                severity=Severity.MINOR, channel=Channel.TECHNICAL,
                description="No GA4/analytics tag — marketing automation has no "
                            "data feed.",
                recommendation="Install GA4 with enhanced measurement.",
                effort=Effort.LOW, score_impact=1.5,
            ))
        if not factors.get("offer_landing"):
            gaps.append(Gap(
                id="ads.no_offer_path", title="No offer / campaign landing path",
                severity=Severity.MINOR, channel=Channel.CONTENT,
                description="No /offers or promo path exists to send ad traffic to; "
                            "hyperlocal ads convert best on offer pages.",
                recommendation="Create one evergreen offer page "
                               "(first-visit %, bridal package) as the ad destination.",
                effort=Effort.LOW, score_impact=1.5,
            ))
        return gaps

    def _pressure_gaps(self, salon: Salon, s: AdsSnapshot, sov: Dict,
                       factors: Dict[str, bool]) -> List[Gap]:
        gaps: List[Gap] = []
        if not s.available:
            return gaps
        our_active = factors.get("google_ads_active") or factors.get("meta_ads_active")
        comp_active = bool(s.meta_competitors) or bool(s.google_serp_paid) or \
            bool(s.competitor_spend)

        if comp_active and not our_active:
            gaps.append(Gap(
                id="ads.ad_vacuum", title="Ad vacuum — competitors advertise, you don't",
                severity=Severity.MAJOR, channel=Channel.SOCIAL,
                description=(
                    "Competitors are running local paid campaigns ("
                    + ", ".join(sorted({c.get("name", "") for c in s.meta_competitors}
                                       | {p.get("advertiser", "")
                                          for p in s.google_serp_paid
                                          if not p.get("advertiser_is_our_brand")})[:3])
                    + f") while {salon.name} has no active campaigns. Paid demand "
                      "in your catchment is being captured elsewhere."
                ),
                recommendation="Launch a capped hyperlocal test: ₹500-1000/day "
                               "radius 3 km on 'salon near me' + offer landing page, "
                               "measure cost-per-booking for 2 weeks.",
                effort=Effort.MEDIUM, score_impact=4.0,
                evidence=[f"our SOV {sov['our_pct']}%",
                          f"spend bands: {s.competitor_spend}"],
            ))
        if sov["our_pct"] < 25 and sov["breakdown"]:
            leader = sov["breakdown"][0]
            if leader["name"] != salon.name and leader["share_pct"] >= 35:
                gaps.append(Gap(
                    id="ads.sov_dominated", title=f"{leader['name']} dominates paid share of voice",
                    severity=Severity.MAJOR, channel=Channel.COMPETITIVE,
                    description=f"{leader['name']} holds ~{leader['share_pct']}% of "
                                f"modelled local ad SOV vs {sov['our_pct']}% here.",
                    recommendation="Counter-program: bid on your own brand terms, "
                                   "run offer-led carousel ads, and mirror their "
                                   "best-performing angle (see specialist battlecard).",
                    effort=Effort.MEDIUM, score_impact=3.0,
                    evidence=[str(sov["breakdown"][:4])],
                ))
        brand_stolen = [
            p for p in s.google_serp_paid
            if not p.get("advertiser_is_our_brand")
            and salon.name.lower().split()[0] in str(p.get("keyword", "")).lower()
        ]
        if brand_stolen and not factors.get("brand_keywords_protected"):
            gaps.append(Gap(
                id="ads.brand_theft", title="Competitors bidding on your brand keywords",
                severity=Severity.MAJOR, channel=Channel.COMPETITIVE,
                description="Paid competitors appear on searches for your own brand: "
                            + "; ".join(f"'{p.get('keyword')}' → {p.get('advertiser')}"
                                        for p in brand_stolen[:3]),
                recommendation="Run a always-on brand campaign on exact-match brand "
                               "terms (cheap CPC) and fix organic brand presence.",
                effort=Effort.LOW, score_impact=3.0,
            ))
        if s.gbp_offers == 0 and s.available:
            gaps.append(Gap(
                id="ads.no_gbp_offers", title="No Google Business Profile offers in 30 days",
                severity=Severity.MINOR, channel=Channel.LISTINGS,
                description="GBP offer posts are free local ad inventory; zero in "
                            "30 days means an empty local ad slot while rivals fill it.",
                recommendation="Publish one GBP offer/month (e.g., 'First visit 20% "
                               "off') with a booking link.",
                effort=Effort.LOW, score_impact=1.5,
            ))
        if not factors.get("conversion_tracking_live") and s.available and \
                (factors.get("google_ads_active") or s.competitor_spend):
            gaps.append(Gap(
                id="ads.tracking_blackhole", title="Ad spend without confirmed conversion tracking",
                severity=Severity.MAJOR, channel=Channel.TECHNICAL,
                description="Campaigns/competitor pressure exist but conversion "
                            "tracking is unconfirmed — spend can't be optimised to "
                            "bookings (marketing automation blind spot).",
                recommendation="Wire a 'booking submitted' conversion action and "
                               "verify in Google Ads diagnostics.",
                effort=Effort.LOW, score_impact=2.5,
            ))
        return gaps

    @staticmethod
    def _grade(score: float) -> str:
        if score >= 85:
            return "Excellent"
        if score >= 65:
            return "Good"
        if score >= 45:
            return "Fair"
        if score >= 25:
            return "Weak"
        return "Dark"
