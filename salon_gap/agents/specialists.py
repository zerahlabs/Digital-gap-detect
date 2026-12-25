"""Summonable specialist sub-agents.

The supervisor (or a human / MCP client / ADK orchestrator) can summon any
of these **mid-pipeline** once phase-1 signals justify the deep-dive.
Each specialist returns the standard `AgentResult` envelope and its gaps are
merged into the final plan.

Registry metadata powers the dashboard's Sub-Agents board and the MCP
`list_sub_agents` / `summon_sub_agent` tools.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, List, Optional, Type

from ..ads import load_snapshot
from ..collectors.html_signals import analyse_html
from ..models import AgentResult, Channel, Effort, Gap, Salon, Severity
from .base import Context, SubAgent

# ---------------------------------------------------------------- registry
SPECIALIST_META: Dict[str, Dict] = {
    "ads": {
        "label": "Ads War Specialist",
        "icon": "📣",
        "description": "Deep hyperlocal paid-demand analysis: share-of-voice wars, "
                       "brand-keyword theft, campaign angles, budget playbook.",
        "triggers": "summoned when an ad vacuum, SOV domination or brand-bidding "
                    "theft is detected",
    },
    "competitor": {
        "label": "Competitor Battlecard Specialist",
        "icon": "🏁",
        "description": "Per-rival battlecards: positioning, pricing index, threats, "
                       "ad intensity, review edge — and how to beat each one.",
        "triggers": "summoned whenever competitors are declared and benchmarking "
                    "shows a material gap",
    },
    "reputation": {
        "label": "Reputation Specialist",
        "icon": "⭐",
        "description": "Cross-platform review health: ratings, velocity, response "
                       "rate, sentiment themes, review-generation system.",
        "triggers": "summoned when rating < 4.2, reviews are thin, unanswered, "
                    "or testimonials are missing on-site",
    },
    "technical": {
        "label": "Technical Deep-Dive Specialist",
        "icon": "🛠️",
        "description": "Performance, crawlability, tracking integrity, security and "
                       "render-blocking forensics beyond the surface audit.",
        "triggers": "summoned when the audit flags heavy pages, missing tags or "
                    "technical hygiene failures",
    },
    "content": {
        "label": "Content & Keyword Specialist",
        "icon": "✍️",
        "description": "Service-page coverage vs category keywords, localised "
                       "content, freshness, media depth and content gaps vs rivals.",
        "triggers": "summoned when content is thin, non-local, or keyword coverage "
                    "lags competitors",
    },
}


def _load_json(path: Optional[Path]) -> Dict:
    if not path or not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


class SpecialistAgent(SubAgent):
    """Base class for summonable specialists."""

    spec_key: str = ""

    @property
    def name(self) -> str:
        return f"specialist.{self.spec_key}"

    @property
    def label(self) -> str:
        return SPECIALIST_META[self.spec_key]["label"]


# --------------------------------------------------------------------- ads
class AdsSpecialist(SpecialistAgent):
    spec_key = "ads"
    version = "1.0.0"

    def run(self, ctx: Context) -> AgentResult:
        ctx.event(self.name, "running", "ad-war deep dive")
        snap = load_snapshot(ctx.fixture_path)
        findings: Dict = {"available": snap.available}
        gaps: List[Gap] = []

        if not snap.available:
            findings["note"] = "No ads snapshot — run the core HyperlocalAdsAgent " \
                               "against live properties for the full picture."
            return self._result(findings=findings, gaps=[], errors=["no snapshot"])

        # share-of-voice war table
        from ..ads import HyperlocalAdsAgent
        sov = HyperlocalAdsAgent._share_of_voice(snap, ctx.salon)
        findings["sov_war"] = sov["breakdown"]
        findings["our_sov_pct"] = sov["our_pct"]
        findings["spend_bands"] = snap.competitor_spend
        findings["our_spend_band"] = snap.our_spend_band

        # campaign angle intelligence from competitor Meta activity
        angles: Dict[str, List[str]] = {}
        for c in snap.meta_competitors:
            angles[c.get("name", "?")] = c.get("angles", [])
        findings["competitor_angles"] = angles

        # paid SERP landscape on hyperlocal terms
        findings["paid_serps"] = snap.google_serp_paid[:10]
        findings["brand_keywords_stolen"] = [
            p for p in snap.google_serp_paid
            if not p.get("advertiser_is_our_brand")
            and ctx.salon.name.lower().split()[0] in str(p.get("keyword", "")).lower()
        ]

        # budget playbook (INR hyperlocal bands)
        findings["budget_playbook"] = self._budget_playbook(ctx.salon, sov, snap)

        # actionable war gaps
        if sov["our_pct"] < 25:
            gaps.append(Gap(
                id="spec.ads.launch_counter", title="Launch counter-campaign now",
                severity=Severity.MAJOR, channel=Channel.SOCIAL,
                description=f"Own only {sov['our_pct']}% of paid SOV while rivals "
                            f"hold {', '.join(d['name'] for d in sov['breakdown'][:3])}.",
                recommendation=findings["budget_playbook"]["first_move"],
                effort=Effort.MEDIUM, score_impact=4.0,
            ))
        if findings["brand_keywords_stolen"]:
            gaps.append(Gap(
                id="spec.ads.defend_brand", title="Defend brand keywords immediately",
                severity=Severity.MAJOR, channel=Channel.COMPETITIVE,
                description="Rivals bid on your brand terms: "
                            + "; ".join(f"{p['advertiser']} on '{p['keyword']}'"
                                        for p in findings["brand_keywords_stolen"][:3]),
                recommendation="Exact-match brand campaign, ₹100-300/day, plus "
                               "sitelink to booking page.",
                effort=Effort.LOW, score_impact=3.0,
            ))
        if not snap.our_ads.get("meta_ads_active"):
            top_angle = next((a for lst in angles.values() for a in lst), "offer")
            gaps.append(Gap(
                id="spec.ads.meta_gap", title="No Meta campaigns while rivals run them",
                severity=Severity.MAJOR, channel=Channel.SOCIAL,
                description=f"Competitors run {sum(int(c.get('campaigns', 1)) for c in snap.meta_competitors)} "
                            f"Meta campaigns (top angle: '{top_angle}'); you run 0.",
                recommendation="Spin up a 3-creative test (offer / bridal / "
                               "before-after reel) radius-targeted 3-5 km.",
                effort=Effort.MEDIUM, score_impact=3.0,
            ))
        ctx.event(self.name, "done", f"SOV {sov['our_pct']}%, {len(gaps)} war gaps")
        return self._result(findings=findings, gaps=gaps, errors=[])

    @staticmethod
    def _budget_playbook(salon: Salon, sov: Dict, snap) -> Dict:
        comp_max = max(snap.competitor_spend.values(), default=0)
        band = "₹30k-60k/mo" if comp_max > 50000 else (
            "₹15k-30k/mo" if comp_max > 15000 else "₹8k-15k/mo")
        return {
            "recommended_band": band,
            "rival_top_band": f"₹{comp_max:,}/mo est." if comp_max else "unknown",
            "split": {"search": "55%", "meta": "35%", "directories": "10%"},
            "first_move": (
                f"Start {band} hyperlocal split (search 55% / meta 35% / "
                "directories 10%) with a first-visit offer landing page; "
                "review cost-per-booking after 14 days."
            ),
            "kpi": "cost per booking ≤ ₹250, ROAS ≥ 4x on bridal/priority services",
        }


# ------------------------------------------------------------- competitor
class CompetitorSpecialist(SpecialistAgent):
    spec_key = "competitor"
    version = "1.0.0"

    def run(self, ctx: Context) -> AgentResult:
        ctx.event(self.name, "running", "building competitor battlecards")
        salon = ctx.salon
        profiles: Dict = {}
        if ctx.shared_fixture_path:
            profiles = _load_json(ctx.shared_fixture_path / "profiles.json")
        snap = load_snapshot(ctx.fixture_path)

        battlecards: List[Dict] = []
        gaps: List[Gap] = []
        for site in salon.competitors:
            if not site:
                continue
            url = site if site.startswith("http") else "https://" + site
            res = ctx.fetcher.get(url)
            if not (res.ok and res.html):
                battlecards.append({"name": self._pretty(site), "website": url,
                                    "reachable": False})
                continue
            sig = analyse_html(url, res.html, area=salon.area, city=salon.city)
            checks = self._quick_checks(sig)
            score = round(100.0 * sum(checks.values()) / len(checks), 1)
            host_key = re.sub(r"^https?://(www\.)?", "", site).split("/")[0]
            profile = profiles.get(host_key) or profiles.get(self._pretty(site).lower()) or {}
            ad_intensity = None
            if snap.available:
                comp_names = {c.get("name", "").lower() for c in snap.meta_competitors}
                spend = {k.lower(): v for k, v in snap.competitor_spend.items()}
                pretty = self._pretty(site).lower()
                ad_intensity = {
                    "meta_campaigns": next((c.get("campaigns") for c in snap.meta_competitors
                                            if c.get("name", "").lower() == pretty), 0),
                    "est_monthly_spend": spend.get(pretty),
                    "runs_meta": pretty in comp_names,
                }
            card = {
                "name": self._pretty(site),
                "website": url,
                "reachable": True,
                "digital_score": score,
                "strengths": [k.replace("_", " ") for k, v in checks.items() if v][:6],
                "weaknesses": [k.replace("_", " ") for k, v in checks.items() if not v][:6],
                "profile": profile,
                "ad_intensity": ad_intensity,
                "threat_level": self._threat(score, profile, ad_intensity),
                "how_to_beat": self._how_to_beat(score, checks, profile),
                "content_edge": {
                    "words": sig.word_count,
                    "images": sig.images_total,
                    "has_faq": sig.has_faq_schema or bool(sig.faq_signals),
                    "has_blog": any("blog" in (h + a).lower() for h, a in sig.all_links),
                },
            }
            battlecards.append(card)
            if card["threat_level"] == "high":
                gaps.append(Gap(
                    id=f"spec.comp.threat_{self._slug(site)}",
                    title=f"High threat: {card['name']} outclasses this salon",
                    severity=Severity.MAJOR, channel=Channel.COMPETITIVE,
                    description=(f"{card['name']} scores {score}/100 with "
                                 f"{card['threat_level']} threat "
                                 f"({', '.join(card['strengths'][:3])})."),
                    recommendation=card["how_to_beat"][0] if card["how_to_beat"]
                                   else "Close their top strengths here.",
                    effort=Effort.MEDIUM, score_impact=3.0,
                    evidence=[f"profile: {profile}" ] if profile else [],
                ))
        threats = [c for c in battlecards if c.get("threat_level") == "high"]
        findings = {
            "battlecards": battlecards,
            "high_threat_count": len(threats),
            "our_positioning": self._positioning_note(salon, battlecards),
            "category_price_index": {
                c["name"]: c.get("profile", {}).get("price_index")
                for c in battlecards if c.get("profile")
            },
        }
        ctx.event(self.name, "done", f"{len(battlecards)} battlecards, {len(threats)} high threats")
        return self._result(findings=findings, gaps=gaps, errors=[])

    @staticmethod
    def _quick_checks(sig) -> Dict[str, bool]:
        return {
            "https": sig.has_https,
            "title": sig.has_title,
            "meta_description": sig.has_meta_description,
            "h1": sig.has_h1,
            "mobile": sig.has_viewport,
            "local_schema": sig.has_local_business_schema,
            "faq": sig.has_faq_schema or bool(sig.faq_signals),
            "map": sig.has_map_embed,
            "photos": sig.images_total >= 4,
            "reviews": bool(re.search(r"(review|rating|testimonial|★|⭐)", sig.text, re.I)),
            "booking": bool(sig.booking_signals),
            "content_depth": sig.word_count >= 250,
        }

    @staticmethod
    def _threat(score: float, profile: Dict, ad: Optional[Dict]) -> str:
        t = score / 100 * 0.5
        t += 0.25 if profile.get("price_index", 1) <= 1.05 else 0.1
        t += 0.15 if profile.get("outlets", 0) >= 100 else 0.05
        t += 0.15 if (ad and (ad.get("meta_campaigns") or ad.get("est_monthly_spend"))) else 0.0
        if profile.get("rating", 0) >= 4.4:
            t += 0.1
        return "high" if t >= 0.62 else ("medium" if t >= 0.42 else "low")

    @staticmethod
    def _how_to_beat(score: float, checks: Dict, profile: Dict) -> List[str]:
        moves: List[str] = []
        missing = [k.replace("_", " ") for k, v in checks.items() if not v]
        if missing:
            moves.append("Close their proven surface advantages here: "
                         + ", ".join(missing[:4]) + ".")
        if profile.get("weakness"):
            moves.append("Attack their known weakness: " + str(profile["weakness"]) + ".")
        pi = profile.get("price_index")
        if pi and pi > 1.1:
            moves.append(f"They price ~{round((pi-1)*100)}% above category — "
                         "run value-led comparison offers.")
        if not checks.get("reviews"):
            moves.append("They under-show social proof — out-publish review volume "
                         "and testimonials.")
        moves.append("Out-localise them: area pages, landmark mentions, GBP posts "
                     "they don't run.")
        return moves

    @staticmethod
    def _positioning_note(salon: Salon, cards: List[Dict]) -> str:
        if not cards:
            return "No rivals profiled — define the competitive set."
        best = max((c for c in cards if c.get("reachable")), key=lambda c: c["digital_score"],
                   default=None)
        if best:
            return (f"{salon.name} competes as the local challenger against "
                    f"{best['name']} (digital {best['digital_score']}/100). "
                    "Win on responsiveness, local content and review velocity.")
        return "Competitors unreachable — positioning based on profile data only."

    @staticmethod
    def _pretty(url: str) -> str:
        host = re.sub(r"^https?://(www\.)?", "", url).split("/")[0]
        stem = host.split(".")[0]
        for sfx in ("salon", "salons", "parlour", "hair"):
            if stem.lower().endswith(sfx) and len(stem) > len(sfx):
                stem = stem[: -len(sfx)]
                break
        return stem.capitalize() or host.capitalize()

    @staticmethod
    def _slug(url: str) -> str:
        return re.sub(r"[^a-z0-9]+", "_", re.sub(r"^https?://(www\.)?", "", url)
                      .split(".")[0]).strip("_")


# ------------------------------------------------------------- reputation
class ReputationSpecialist(SpecialistAgent):
    spec_key = "reputation"
    version = "1.0.0"

    def run(self, ctx: Context) -> AgentResult:
        ctx.event(self.name, "running", "cross-platform review health")
        data = _load_json(ctx.fixture_path and (ctx.fixture_path / "reviews.json"))
        gaps: List[Gap] = []
        if not data:
            return self._result(
                findings={"available": False},
                errors=["no reviews fixture — connect GBP/JustDial review feeds"],
            )

        platforms = data.get("platforms", {})
        ratings = [p["rating"] for p in platforms.values() if p.get("rating")]
        avg = round(sum(ratings) / len(ratings), 2) if ratings else None
        total = sum(p.get("count", 0) for p in platforms.values())
        response = data.get("response_rate_pct")
        velocity = data.get("review_velocity_per_month")
        themes = data.get("themes", {})
        unanswered = data.get("unanswered_count", 0)
        competitor_avg = data.get("competitor_avg_rating")

        findings = {
            "available": True,
            "avg_rating": avg,
            "review_count": total,
            "platforms": platforms,
            "response_rate_pct": response,
            "review_velocity_per_month": velocity,
            "unanswered_count": unanswered,
            "sentiment_themes": themes,
            "competitor_avg_rating": competitor_avg,
            "review_system": data.get("review_generation", {}),
        }

        if avg is not None and avg < 4.2:
            gaps.append(Gap(
                id="rep.low_rating", title=f"Platform rating {avg}/5 below trust threshold",
                severity=Severity.MAJOR, channel=Channel.REPUTATION,
                description=f"Average {avg}/5 across platforms"
                            + (f" vs competitor set {competitor_avg}" if competitor_avg else "")
                            + " — below the 4.2 threshold where click-to-book rates fall off.",
                recommendation="Recovery sprint: respond to every review <7 days, "
                               "fix top complaint theme, prompt happy clients for "
                               "new reviews (QR at billing).",
                effort=Effort.MEDIUM, score_impact=3.5,
            ))
        if response is not None and response < 70:
            gaps.append(Gap(
                id="rep.unanswered_reviews", title=f"{unanswered} reviews unanswered ({response}% response)",
                severity=Severity.MAJOR if response < 50 else Severity.MINOR,
                channel=Channel.REPUTATION,
                description="Unanswered reviews signal an absent owner to both "
                            "shoppers and ranking algorithms.",
                recommendation="Reply to all reviews within 48h — template + "
                               "personalisation; aim for ≥90% response rate.",
                effort=Effort.LOW, score_impact=2.5,
            ))
        if velocity is not None and velocity < 8:
            gaps.append(Gap(
                id="rep.review_generation_missing", title="No systematic review generation",
                severity=Severity.MAJOR, channel=Channel.REPUTATION,
                description=f"Only {velocity} new reviews/month — the proof base is "
                            "stagnant while competitors compound theirs.",
                recommendation="Automation: post-service WhatsApp sequence asking "
                               "for a review (day 0 thank-you, day 1 request), "
                               "target 25+/month.",
                effort=Effort.MEDIUM, score_impact=3.0,
            ))
        negative = themes.get("negative", [])
        if negative:
            gaps.append(Gap(
                id="rep.negative_theme", title=f"Recurring complaint theme: {negative[0]}",
                severity=Severity.MAJOR, channel=Channel.REPUTATION,
                description="Repeated negative sentiment: " + ", ".join(negative[:3]),
                recommendation="Operational fix first (it's a delivery problem, "
                               "not marketing), then reply publicly with the change made.",
                effort=Effort.MEDIUM, score_impact=2.0,
            ))
        ctx.event(self.name, "done", f"avg {avg}, {total} reviews, {len(gaps)} gaps")
        return self._result(findings=findings, gaps=gaps, errors=[])


# -------------------------------------------------------------- technical
class TechnicalSpecialist(SpecialistAgent):
    spec_key = "technical"
    version = "1.0.0"

    def run(self, ctx: Context) -> AgentResult:
        ctx.event(self.name, "running", "performance & tracking forensics")
        salon = ctx.salon
        gaps: List[Gap] = []
        if not salon.website:
            return self._result(findings={"available": False},
                                errors=["no website"])
        url = salon.website if salon.website.startswith("http") else "https://" + salon.website
        res = ctx.fetcher.get(url)
        if not (res.ok and res.html):
            return self._result(findings={"available": False, "fetch_error": res.error},
                                errors=[res.error])
        sig = analyse_html(url, res.html, area=salon.area, city=salon.city)
        html = res.body
        low = html.lower()

        blockers = {
            "render_blocking_css": sig.stylesheets > 4,
            "script_bloat": sig.scripts > 12,
            "mixed_content": sig.mixed_content,
            "no_charset": 'charset="utf-8"' not in low and "charset=" not in low,
            "no_index": "noindex" in sig.meta_robots,
            "inline_event_handlers": bool(re.search(r'\son(click|load|error)=', low)),
            "missing_form_labels": sig.has_form and "<label" not in low,
            "large_dom": html.count("<") > 3000,
            "http_assets_on_https": sig.has_https and bool(
                re.search(r'(?:src|href)\s*=\s*["\']http://(?!localhost|127\.)', html)),
        }
        weight_kb = round(len(html.encode("utf-8", "ignore")) / 1024, 1)
        findings = {
            "available": True,
            "page_weight_kb": weight_kb,
            "stylesheets": sig.stylesheets,
            "scripts": sig.scripts,
            "images": sig.images_total,
            "images_missing_alt": sig.images_missing_alt,
            "load_ms": sig.load_ms,
            "blockers": blockers,
            "https": sig.has_https,
            "noindex": blockers["no_index"],
            "tracking_integrity": {
                "gtag": "gtag(" in low or "googletagmanager" in low,
                "gtm": "gtm.js" in low,
                "pixel": "fbq(" in low,
                "consent_signal": bool(re.search(r"cookie|consent", low)),
            },
        }

        if weight_kb > 300 or blockers["script_bloat"]:
            gaps.append(Gap(
                id="spec.tech.heavy", title=f"Page payload {weight_kb} KB / "
                                            f"{sig.scripts} scripts",
                severity=Severity.MINOR, channel=Channel.TECHNICAL,
                description="Heavy page on mobile networks → slow LCP, higher bounce.",
                recommendation="Defer non-critical JS, lazy-load below-fold media, "
                               "target < 200 KB HTML+assets for first paint.",
                effort=Effort.MEDIUM, score_impact=1.5,
            ))
        if blockers["no_index"]:
            gaps.append(Gap(
                id="spec.tech.noindex", title="Page marked noindex",
                severity=Severity.CRITICAL, channel=Channel.SEO,
                description="meta robots noindex — the site is excluded from search "
                            "entirely.",
                recommendation="Remove the noindex meta/robots header immediately.",
                effort=Effort.LOW, score_impact=5.0,
            ))
        if blockers["http_assets_on_https"] or blockers["mixed_content"]:
            gaps.append(Gap(
                id="spec.tech.mixed_content", title="Mixed content on HTTPS page",
                severity=Severity.MAJOR, channel=Channel.TECHNICAL,
                description="HTTP assets on an HTTPS page — browsers block/mixed-"
                            "warn, trust signals degrade.",
                recommendation="Rewrite asset URLs to https:// or protocol-relative; "
                               "enforce HSTS.",
                effort=Effort.LOW, score_impact=2.0,
            ))
        if sig.images_total and sig.images_missing_alt > sig.images_total * 0.5:
            gaps.append(Gap(
                id="spec.tech.alt_coverage", title=f"{sig.images_missing_alt}/"
                                                   f"{sig.images_total} images lack alt text",
                severity=Severity.MINOR, channel=Channel.SEO,
                description="Poor image semantics — hurts accessibility and "
                            "image-search reach.",
                recommendation="Bulk-add descriptive alt text (service + locality terms).",
                effort=Effort.LOW, score_impact=1.0,
            ))
        ti = findings["tracking_integrity"]
        if not any(ti.values()):
            gaps.append(Gap(
                id="spec.tech.no_telemetry", title="Zero measurement stack",
                severity=Severity.MAJOR, channel=Channel.TECHNICAL,
                description="No analytics/consent signals at all — the marketing "
                            "automation layer has no input.",
                recommendation="Install GA4 + GTM + consent banner as one bundle.",
                effort=Effort.LOW, score_impact=2.5,
            ))
        ctx.event(self.name, "done", f"{weight_kb} KB, {sum(blockers.values())} blockers")
        return self._result(findings=findings, gaps=gaps, errors=[])


# ---------------------------------------------------------------- content
class ContentSpecialist(SpecialistAgent):
    spec_key = "content"
    version = "1.0.0"

    CATEGORY_KEYWORDS = [
        "haircut", "hair colour", "colouring", "facial", "cleanup", "clean-up",
        "threading", "waxing", "manicure", "pedicure", "nail", "makeup", "bridal",
        "spa", "massage", "smoothening", "keratin", "dandruff", "skin", "beard",
    ]

    def run(self, ctx: Context) -> AgentResult:
        ctx.event(self.name, "running", "content & keyword coverage")
        salon = ctx.salon
        gaps: List[Gap] = []
        if not salon.website:
            return self._result(findings={"available": False}, errors=["no website"])
        url = salon.website if salon.website.startswith("http") else "https://" + salon.website
        res = ctx.fetcher.get(url)
        if not (res.ok and res.html):
            return self._result(findings={"available": False}, errors=[res.error])
        sig = analyse_html(url, res.html, area=salon.area, city=salon.city)
        text_l = sig.text.lower()

        covered = [k for k in self.CATEGORY_KEYWORDS if k in text_l]
        missing = [k for k in self.CATEGORY_KEYWORDS if k not in text_l]

        # service pages: internal links suggesting service/pricing/area pages
        pages = {"service": False, "pricing": False, "area": False, "blog": False,
                 "gallery": False, "faq": False}
        for href, anchor in sig.all_links:
            t = (href + " " + anchor).lower()
            for key in pages:
                if key in t or (key == "area" and any(w in t for w in
                                                      ("areas", "locations", "we-serve", "neighbourhood"))):
                    pages[key] = True

        localised = salon.area.lower() in text_l and salon.city.lower() in text_l
        freshness = bool(re.search(r"20(2[4-9])", text_l))

        findings = {
            "available": True,
            "word_count": sig.word_count,
            "keyword_coverage": {
                "covered": covered,
                "missing": missing,
                "coverage_pct": round(100 * len(covered) / len(self.CATEGORY_KEYWORDS), 1),
            },
            "pages": pages,
            "localised": localised,
            "mentions_current_year": freshness,
            "headings": {"h1": sig.h1, "h2": sig.h2[:8]},
            "faq_present": bool(sig.faq_signals),
            "images": sig.images_total,
            "verdict": self._verdict(sig.word_count, len(covered), pages, localised),
        }

        if findings["keyword_coverage"]["coverage_pct"] < 50:
            gaps.append(Gap(
                id="spec.content.keyword_coverage",
                title=f"Only {findings['keyword_coverage']['coverage_pct']}% of "
                      "category keywords covered",
                severity=Severity.MAJOR, channel=Channel.CONTENT,
                description="Missing service terms: " + ", ".join(missing[:8]) + ". "
                            "You can't rank for what you never mention.",
                recommendation="Rewrite services section covering every category "
                               "term naturally; one sub-heading per service family.",
                effort=Effort.MEDIUM, score_impact=3.0,
            ))
        if not pages["pricing"]:
            gaps.append(Gap(
                id="spec.content.no_price_page", title="No pricing page",
                severity=Severity.MAJOR, channel=Channel.CONTENT,
                description="'how much' searches + AI answers need numbers; no "
                            "pricing page means zero presence there.",
                recommendation="Publish an indicative price list (from ₹X) — also "
                               "fuels AEO answers.",
                effort=Effort.LOW, score_impact=2.5,
            ))
        if not pages["area"]:
            gaps.append(Gap(
                id="spec.content.no_area_pages", title="No localised area/locations content",
                severity=Severity.MAJOR, channel=Channel.GEO,
                description=f"No 'areas we serve' / location pages around "
                            f"{salon.area} — long-tail local queries unprotected.",
                recommendation="Add a short area page per nearby locality "
                               "(300-500 words + landmark mentions + map).",
                effort=Effort.MEDIUM, score_impact=3.0,
            ))
        if sig.word_count < 250:
            gaps.append(Gap(
                id="spec.content.thin_home", title=f"Homepage thin ({sig.word_count} words)",
                severity=Severity.MINOR, channel=Channel.CONTENT,
                description="Too little text for engines to classify the business.",
                recommendation="Grow to 450-700 words across scannable sections.",
                effort=Effort.MEDIUM, score_impact=1.5,
            ))
        if not localised:
            gaps.append(Gap(
                id="spec.content.not_localised", title="Copy doesn't mention locality",
                severity=Severity.MAJOR, channel=Channel.GEO,
                description=f"'{salon.area}'/'{salon.city}' absent from body copy.",
                recommendation="Weave locality into intro, FAQ and footer naturally.",
                effort=Effort.LOW, score_impact=2.5,
            ))
        if not freshness:
            gaps.append(Gap(
                id="spec.content.stale", title="No current-year freshness signal",
                severity=Severity.MINOR, channel=Channel.CONTENT,
                description="No 2025/2026 mentions — reads abandoned to crawlers.",
                recommendation="Refresh offers, stats and copyright year; add a "
                               "dated offer block.",
                effort=Effort.LOW, score_impact=1.0,
            ))
        ctx.event(self.name, "done",
                  f"coverage {findings['keyword_coverage']['coverage_pct']}%, {len(gaps)} gaps")
        return self._result(findings=findings, gaps=gaps, errors=[])

    @staticmethod
    def _verdict(words: int, covered: int, pages: Dict[str, bool],
                 localised: bool) -> str:
        if words < 250 and not localised:
            return "thin & non-local — high risk"
        if words < 400 or not localised:
            return "adequate but under-localised"
        if not any(pages.values()):
            return "good copy, weak site structure"
        return "strong content foundation"


# ----------------------------------------------------------------- registry
SPECIALIST_REGISTRY: Dict[str, Type[SpecialistAgent]] = {
    "ads": AdsSpecialist,
    "competitor": CompetitorSpecialist,
    "reputation": ReputationSpecialist,
    "technical": TechnicalSpecialist,
    "content": ContentSpecialist,
}


def get_specialist(key: str) -> SpecialistAgent:
    if key not in SPECIALIST_REGISTRY:
        raise KeyError(f"unknown specialist '{key}'. "
                       f"available: {', '.join(SPECIALIST_REGISTRY)}")
    return SPECIALIST_REGISTRY[key]()
