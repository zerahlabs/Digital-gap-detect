"""Digital Audit Agent — analyse a salon's digital presence, identify gaps
and generate the digital health score.

What it inspects
----------------
website presence & quality   · booking / conversion paths
NAP consistency & listings   · social channels
on-page SEO basics           · content & trust proof
answer-engine readiness      · technical hygiene (HTTPS, mobile, speed hints)
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional

from ..collectors.html_signals import (
    PageSignals,
    analyse_html,
    extract_entity_from_jsonld,
    normalise_phone,
)
from ..models import (
    AgentResult,
    Channel,
    Effort,
    Gap,
    Salon,
    Severity,
)
from ..scoring import HealthScoreBuilder
from .base import Context, SubAgent

AGENT_NAME = "digital_audit"


class DigitalAuditAgent(SubAgent):
    name = AGENT_NAME
    version = "1.0.0"

    # ------------------------------------------------------------------ run
    def run(self, ctx: Context) -> AgentResult:
        salon = ctx.salon
        errors: List[str] = []
        gaps: List[Gap] = []
        builder = HealthScoreBuilder()

        # 1. website ------------------------------------------------------
        home: Optional[PageSignals] = None
        if salon.website:
            url = salon.website if salon.website.startswith("http") else "https://" + salon.website
            res = ctx.fetcher.get(url)
            if res.ok and res.html:
                home = analyse_html(url, res.html, area=salon.area, city=salon.city)
                home.status = res.status
                home.load_ms = res.elapsed_ms
            else:
                errors.append(f"website fetch failed: {res.error or res.status}")
        else:
            errors.append("salon has no website configured")

        # fetch a second linked page (services / about) for depth signals
        inner: Optional[PageSignals] = None
        if home:
            inner_url = self._pick_inner_page(home, salon)
            if inner_url:
                res2 = ctx.fetcher.get(inner_url)
                if res2.ok and res2.html:
                    inner = analyse_html(inner_url, res2.html, area=salon.area, city=salon.city)

        nap = self._resolve_nap(salon, home)
        findings: Dict = {
            "website_present": bool(home and home.fetched),
            "nap": nap,
            "pages_crawled": [p.url for p in (home, inner) if p],
        }

        # 2. dimension checks ---------------------------------------------
        g_website = self._check_website(builder, salon, home, errors)
        g_conversion = self._check_conversion(builder, salon, home, inner)
        g_local = self._check_local_presence(builder, salon, home, nap, ctx)
        g_seo = self._check_seo(builder, home, inner, ctx)
        g_aeo = self._check_aeo(builder, home, inner)
        g_content = self._check_content(builder, salon, home, inner)
        g_social = self._check_social(builder, salon, home, ctx)

        gaps = g_website + g_conversion + g_local + g_seo + g_aeo + g_content + g_social

        # 3. score ---------------------------------------------------------
        health = builder.build()
        findings["score_breakdown"] = {
            d.key: {"score": d.score, "points": d.points_awarded}
            for d in health.dimensions
        }
        findings["gaps_by_severity"] = self._tally(gaps)
        findings["strengths"] = self._strengths(builder)

        return self._result(findings=findings, gaps=gaps, score=health, errors=errors)

    # ------------------------------------------------------------- helpers
    @staticmethod
    def _pick_inner_page(home: PageSignals, salon: Salon) -> Optional[str]:
        """Choose one linked sub-page (services / about / price) for depth checks."""
        wanted = ("service", "about", "price", "menu", "gallery", "contact")
        best: Optional[str] = None
        for href, anchor in home.all_links:
            if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
                continue
            target = (href + " " + anchor).lower()
            if any(w in target for w in wanted):
                absu = href if href.startswith("http") else home.url.rstrip("/") + "/" + href.lstrip("/")
                if absu.startswith(home.url.split("/")[0]):
                    return absu
                best = best or absu
        return best

    @staticmethod
    def _resolve_nap(salon: Salon, home: Optional[PageSignals]) -> Dict[str, Optional[str]]:
        phone = salon.phone
        if home and not phone and home.phone_hits:
            phone = home.phone_hits[0]
        address = salon.address
        if home and not address and home.address_hits:
            address = home.address_hits[0]
        if home and home.has_local_business_schema:
            ent = extract_entity_from_jsonld(home.json_ld)
            phone = phone or (ent.get("telephone") or None)  # type: ignore[assignment]
            addr = ent.get("address")
            if not address and isinstance(addr, dict):
                address = ", ".join(
                    str(addr.get(k, "")) for k in
                    ("streetAddress", "addressLocality", "addressRegion", "postalCode")
                    if addr.get(k)
                ) or None
        digits = normalise_phone(phone) if phone else ""
        return {
            "name": salon.name,
            "phone": phone,
            "phone_digits": digits or None,
            "address": address,
            "email": salon.email,
            "city": salon.city,
            "area": salon.area,
        }

    @staticmethod
    def _tally(gaps: List[Gap]) -> Dict[str, int]:
        out = {s.value: 0 for s in Severity}
        for g in gaps:
            out[g.severity.value] += 1
        return out

    @staticmethod
    def _strengths(builder: HealthScoreBuilder) -> List[str]:
        labels = {
            "website": "Website is live and reachable",
            "conversion": "Clear booking / contact paths exist",
            "local_presence": "Local presence signals (NAP, maps, listings) are solid",
            "seo": "On-page SEO fundamentals are in place",
            "aeo": "Content is structured for answer engines",
            "content_trust": "Services, proof and trust content are strong",
            "social": "Social channels are linked and discoverable",
        }
        return [
            labels[k] for k, checks in builder.all_checks.items()
            if checks and sum(checks.values()) / len(checks) >= 0.75
        ]

    # -------------------------------------------------- dimension: website
    def _check_website(self, b: HealthScoreBuilder, salon: Salon,
                       home: Optional[PageSignals], errors: List[str]) -> List[Gap]:
        gaps: List[Gap] = []
        d = "website"
        has_site = home is not None
        b.check(d, "has_website", has_site)
        if not has_site:
            gaps.append(Gap(
                id="web.no_website", title="No website found", severity=Severity.CRITICAL,
                channel=Channel.WEBSITE,
                description=f"{salon.name} has no working website. Customers, Google and "
                            "AI assistants all look for one before booking.",
                recommendation="Launch a fast, mobile-first 1-page site (home, services, "
                               "prices, gallery, contact) or at minimum a booking landing page.",
                effort=Effort.HIGH, score_impact=8.0,
                evidence=["website fetch failed or not configured"],
            ))
            for k in ("https", "mobile_viewport", "fast_load", "light_pages"):
                b.check(d, k, False)
            return gaps

        b.check(d, "https", home.has_https)
        if not home.has_https:
            gaps.append(Gap(
                id="web.no_https", title="Site not served over HTTPS",
                severity=Severity.CRITICAL, channel=Channel.TECHNICAL,
                description="HTTP-only site: browsers show 'Not secure' and Google "
                            "ranks it lower.",
                recommendation="Install a free TLS certificate (Let's Encrypt / hosting "
                               "panel) and 301-redirect all http:// traffic to https://.",
                effort=Effort.LOW, score_impact=4.0,
                evidence=[home.url],
            ))

        b.check(d, "mobile_viewport", home.has_viewport)
        if not home.has_viewport:
            gaps.append(Gap(
                id="web.no_viewport", title="Missing mobile viewport meta tag",
                severity=Severity.MAJOR, channel=Channel.TECHNICAL,
                description="Without <meta name=viewport> the site renders like a "
                            "desktop page on phones — most salon searches happen on mobile.",
                recommendation='Add <meta name="viewport" content="width=device-width, '
                              'initial-scale=1"> and test on a real phone.',
                effort=Effort.LOW, score_impact=3.0, evidence=[home.url],
            ))

        # crude speed proxies: resource counts
        light = home.stylesheets <= 6 and home.scripts <= 15
        fast = light and home.load_ms < 3000 if home.load_ms else light
        b.check(d, "light_pages", light)
        b.check(d, "fast_load", fast)
        if not light:
            gaps.append(Gap(
                id="web.heavy_pages", title="Heavy page (many scripts/styles)",
                severity=Severity.MINOR, channel=Channel.TECHNICAL,
                description=f"{home.stylesheets} stylesheets and {home.scripts} external "
                            "scripts slow first paint on mobile networks.",
                recommendation="Remove unused widgets/tracking, defer non-critical JS, "
                               "and target < 500 KB on the homepage.",
                effort=Effort.MEDIUM, score_impact=2.0,
                evidence=[f"{home.stylesheets} css / {home.scripts} js"],
            ))

        b.check(d, "has_title", home.has_title)
        b.check(d, "has_h1", home.has_h1)
        if not home.has_title:
            gaps.append(Gap(
                id="web.no_title", title="Homepage has no <title>",
                severity=Severity.MAJOR, channel=Channel.SEO,
                description="The title is the #1 on-page ranking and click signal.",
                recommendation=f"Set a title like '{salon.name} — {salon.area}, {salon.city} | "
                               "Hair, Skin & Beauty Salon' (≤ 60 chars).",
                effort=Effort.LOW, score_impact=2.0, evidence=[home.url],
            ))
        if not home.has_h1:
            gaps.append(Gap(
                id="web.no_h1", title="Homepage has no H1 heading",
                severity=Severity.MINOR, channel=Channel.SEO,
                description="Search and AI engines use the H1 to understand the page topic.",
                recommendation="Add one clear H1 that names the salon and what it does.",
                effort=Effort.LOW, score_impact=1.0, evidence=[home.url],
            ))

        b.check(d, "mobile_ok", home.has_viewport and home.has_https)
        return gaps

    # -------------------------------------------------------- dimension: conversion
    def _check_conversion(self, b: HealthScoreBuilder, salon: Salon,
                          home: Optional[PageSignals],
                          inner: Optional[PageSignals]) -> List[Gap]:
        gaps: List[Gap] = []
        d = "conversion"
        if not home:
            for k in ("phone_visible", "whatsapp", "booking_cta", "contact_form",
                      "map", "opening_hours"):
                b.check(d, k, False)
            gaps.append(Gap(
                id="conv.no_path", title="No conversion path at all",
                severity=Severity.CRITICAL, channel=Channel.BOOKING,
                description="With no website there is no way for a customer to book online.",
                recommendation="Add WhatsApp click-to-chat + a booking link everywhere.",
                effort=Effort.MEDIUM, score_impact=10.0,
            ))
            return gaps

        all_signals = home
        if inner:
            all_signals.booking_signals = sorted(set(home.booking_signals + inner.booking_signals))

        phone_ok = bool(home.phone_hits) or bool(salon.phone)
        b.check(d, "phone_visible", phone_ok)
        if not phone_ok:
            gaps.append(Gap(
                id="conv.no_phone", title="No phone number visible on the site",
                severity=Severity.CRITICAL, channel=Channel.BOOKING,
                description="Half of salon enquiries convert by phone call; a missing "
                            "number is a lost booking.",
                recommendation="Put a tap-to-call number in the header and footer of every page.",
                effort=Effort.LOW, score_impact=4.0, evidence=[home.url],
            ))

        wa = home.whatsapp_link or bool(salon.whatsapp)
        b.check(d, "whatsapp", wa)
        if not wa:
            gaps.append(Gap(
                id="conv.no_whatsapp", title="No WhatsApp click-to-chat",
                severity=Severity.MAJOR, channel=Channel.BOOKING,
                description="In India most salon customers prefer WhatsApp; without "
                            "wa.me links you lose low-friction enquiries.",
                recommendation='Add a floating "Chat on WhatsApp" button linking to '
                               "wa.me/<number>?text=Hi%20I%27d%20like%20to%20book%20an%20appointment.",
                effort=Effort.LOW, score_impact=3.0, evidence=[home.url],
            ))

        cta = bool(home.booking_signals)
        b.check(d, "booking_cta", cta)
        if not cta:
            gaps.append(Gap(
                id="conv.no_cta", title="No booking call-to-action",
                severity=Severity.MAJOR, channel=Channel.BOOKING,
                description="Nothing on the page invites the visitor to book, call or reserve.",
                recommendation="Add a sticky 'Book Appointment' button above the fold "
                               "linking to your booking page or WhatsApp.",
                effort=Effort.LOW, score_impact=3.0, evidence=[home.url],
            ))
        elif salon.booking_url is None:
            # has CTA text but no configured booking URL — still worth a nudge
            b.check(d, "booking_url_configured", False)
            gaps.append(Gap(
                id="conv.no_booking_url", title="Booking CTA is not linked to a booking system",
                severity=Severity.MINOR, channel=Channel.BOOKING,
                description="CTA text exists but there's no configured online booking URL "
                            "(Google Reserve, Booksy, Fresha, Calendly, etc.).",
                recommendation="Connect an online booking tool and link every CTA to it "
                               "so customers can reserve 24/7.",
                effort=Effort.MEDIUM, score_impact=2.0,
            ))
        else:
            b.check(d, "booking_url_configured", True)

        form = home.has_form
        b.check(d, "contact_form", form or phone_ok)
        if not form and not phone_ok:
            gaps.append(Gap(
                id="conv.no_form", title="No contact form and no phone",
                severity=Severity.CRITICAL, channel=Channel.BOOKING,
                description="Visitors have literally no way to reach you.",
                recommendation="Add a simple enquiry form (name, phone, service, time).",
                effort=Effort.MEDIUM, score_impact=4.0,
            ))

        map_ok = home.has_map_embed
        b.check(d, "map", map_ok)
        if not map_ok:
            gaps.append(Gap(
                id="conv.no_map", title="No embedded map",
                severity=Severity.MINOR, channel=Channel.GEO,
                description="Walk-in customers judge reachability from a map; embeds "
                            "also reinforce location signals.",
                recommendation="Embed the Google Business Profile map on the contact area.",
                effort=Effort.LOW, score_impact=1.5, evidence=[home.url],
            ))

        hours = bool(re.search(r"\b(open|hours|timing|mon|tue|wed|thu|fri|sat|sun)\b",
                               home.text, re.I))
        b.check(d, "opening_hours", hours)
        if not hours:
            gaps.append(Gap(
                id="conv.no_hours", title="Opening hours not published",
                severity=Severity.MINOR, channel=Channel.LISTINGS,
                description="Customers who can't see hours may call or just go to a competitor.",
                recommendation="Publish opening hours on the site and on your Google "
                               "Business Profile (special hours for holidays).",
                effort=Effort.LOW, score_impact=1.5,
            ))
        return gaps

    # ------------------------------------------------- dimension: local presence
    def _check_local_presence(self, b: HealthScoreBuilder, salon: Salon,
                              home: Optional[PageSignals], nap: Dict,
                              ctx: Context) -> List[Gap]:
        gaps: List[Gap] = []
        d = "local_presence"

        has_addr = bool(salon.address or (home and home.address_hits))
        b.check(d, "address_published", has_addr)
        if not has_addr:
            gaps.append(Gap(
                id="local.no_address", title="No street address published",
                severity=Severity.CRITICAL, channel=Channel.LISTINGS,
                description="Without a consistent address Google can't place you in "
                            "hyperlocal results or on the map pack.",
                recommendation="Publish the full address (with pincode) in the site "
                               "footer and exactly the same text on your Google Business Profile.",
                effort=Effort.LOW, score_impact=4.0,
            ))

        has_phone = bool(salon.phone or (home and home.phone_hits))
        b.check(d, "phone_published", has_phone)
        if not has_phone:
            gaps.append(Gap(
                id="local.no_phone_nap", title="Phone missing from NAP signals",
                severity=Severity.MAJOR, channel=Channel.LISTINGS,
                description="NAP (Name-Address-Phone) consistency is the backbone of "
                            "local ranking.",
                recommendation="Show the same phone number everywhere: site, GBP, "
                               "JustDial, Facebook, Instagram bio.",
                effort=Effort.LOW, score_impact=3.0,
            ))

        gbp = bool(salon.google_listing)
        b.check(d, "google_listing", gbp)
        if not gbp:
            gaps.append(Gap(
                id="local.no_gbp", title="Google Business Profile not linked/claimed",
                severity=Severity.CRITICAL, channel=Channel.LISTINGS,
                description="The map pack drives the majority of 'salon near me' visits. "
                            "An unclaimed or unlinked profile is invisible demand.",
                recommendation="Claim & verify the Google Business Profile, add category "
                               "(Beauty Salon / Hair Salon), 10+ photos, services with "
                               "prices, and the booking link.",
                effort=Effort.LOW, score_impact=5.0,
            ))

        jd = bool(salon.justdial)
        b.check(d, "listing_directory", jd)
        if not jd:
            gaps.append(Gap(
                id="local.no_directory", title="Not present on local directories",
                severity=Severity.MAJOR, channel=Channel.LISTINGS,
                description="JustDial / Sulekha / Yellow Pages listings are citation "
                            "sources that reinforce local relevance.",
                recommendation="Claim listings on JustDial, Sulekha and 2-3 beauty "
                               "directories with identical NAP.",
                effort=Effort.LOW, score_impact=3.0,
            ))

        schema_ok = bool(home and home.has_local_business_schema)
        b.check(d, "localbusiness_schema", schema_ok)
        if home and not schema_ok:
            gaps.append(Gap(
                id="local.no_schema", title="No LocalBusiness structured data",
                severity=Severity.MAJOR, channel=Channel.GEO,
                description="JSON-LD LocalBusiness markup is how search and AI engines "
                            "read your name, address, hours and rating machine-readably.",
                recommendation="Add a LocalBusiness/Hairdresser JSON-LD block with "
                               "name, address, geo, telephone, openingHours, priceRange.",
                effort=Effort.MEDIUM, score_impact=3.0, evidence=[home.url],
            ))
        elif not home:
            b.check(d, "localbusiness_schema", False)

        nap_consistent = has_addr and has_phone
        b.check(d, "nap_complete", nap_consistent)
        if not nap_consistent:
            gaps.append(Gap(
                id="local.nap_incomplete", title="NAP record incomplete",
                severity=Severity.MAJOR, channel=Channel.LISTINGS,
                description="Name, address or phone missing — weakens every citation "
                            "and map-pack eligibility.",
                recommendation="Complete all three NAP fields identically everywhere.",
                effort=Effort.LOW, score_impact=2.5,
            ))
        return gaps

    # ---------------------------------------------------------- dimension: seo
    def _check_seo(self, b: HealthScoreBuilder, home: Optional[PageSignals],
                   inner: Optional[PageSignals], ctx: Context) -> List[Gap]:
        gaps: List[Gap] = []
        d = "seo"
        if not home:
            for k in ("meta_description", "canonical", "robots_txt", "sitemap",
                      "one_h1", "image_alts", "internal_links"):
                b.check(d, k, False)
            return gaps

        b.check(d, "meta_description", home.has_meta_description)
        if not home.has_meta_description:
            gaps.append(Gap(
                id="seo.no_meta_desc", title="Missing meta description",
                severity=Severity.MAJOR, channel=Channel.SEO,
                description="No snippet control — Google will auto-generate one, "
                            "usually worse than yours.",
                recommendation="Write a 140-160 char description including "
                               "'salon', the area and a booking hook.",
                effort=Effort.LOW, score_impact=2.0, evidence=[home.url],
            ))

        b.check(d, "canonical", bool(home.canonical))
        if not home.canonical:
            gaps.append(Gap(
                id="seo.no_canonical", title="No canonical URL declared",
                severity=Severity.MINOR, channel=Channel.SEO,
                description="Risk of duplicate-content signals if the site is reachable "
                            "with and without www / trailing slash.",
                recommendation="Add <link rel=canonical> pointing to the https+www "
                               "variant and set up redirects.",
                effort=Effort.LOW, score_impact=1.0,
            ))

        # robots.txt + sitemap.xml via fetcher
        origin = "/".join(home.url.split("/")[:3])
        robots = ctx.fetcher.get(origin + "/robots.txt")
        robots_ok = robots.ok and "sitemap" in robots.body.lower()
        b.check(d, "robots_txt", robots_ok)
        if not robots_ok:
            gaps.append(Gap(
                id="seo.no_robots", title="Missing robots.txt with sitemap reference",
                severity=Severity.MINOR, channel=Channel.SEO,
                description="Crawlers get no sitemap pointer; indexing coverage suffers.",
                recommendation=f"Publish /robots.txt containing: Sitemap: "
                               f"{origin}/sitemap.xml",
                effort=Effort.LOW, score_impact=1.0, evidence=[origin + "/robots.txt"],
            ))

        sitemap = ctx.fetcher.get(origin + "/sitemap.xml")
        sitemap_ok = sitemap.ok and ("<url" in sitemap.body.lower() or "<urlset" in sitemap.body.lower())
        b.check(d, "sitemap", sitemap_ok)
        if not sitemap_ok:
            gaps.append(Gap(
                id="seo.no_sitemap", title="Missing XML sitemap",
                severity=Severity.MINOR, channel=Channel.SEO,
                description="Search engines discover new pages slower without a sitemap.",
                recommendation="Generate sitemap.xml (most site builders do this "
                               "automatically) and submit it in Google Search Console.",
                effort=Effort.LOW, score_impact=1.0, evidence=[origin + "/sitemap.xml"],
            ))

        one_h1 = len(home.h1) == 1
        b.check(d, "one_h1", one_h1)
        if len(home.h1) > 1:
            gaps.append(Gap(
                id="seo.multiple_h1", title=f"{len(home.h1)} H1 headings on the homepage",
                severity=Severity.MINOR, channel=Channel.SEO,
                description="Multiple H1s dilute the page's topic signal.",
                recommendation="Keep exactly one H1; demote the rest to H2.",
                effort=Effort.LOW, score_impact=1.0,
            ))

        alts_ok = home.images_total == 0 or home.images_missing_alt <= home.images_total * 0.5
        b.check(d, "image_alts", alts_ok)
        links_ok = home.links_internal >= 3
        b.check(d, "internal_links", links_ok)
        if not links_ok:
            gaps.append(Gap(
                id="seo.no_internal_links", title="Very few internal links",
                severity=Severity.MINOR, channel=Channel.SEO,
                description=f"Only {home.links_internal} internal links — crawlers and "
                            "users can't navigate to services/pricing/gallery.",
                recommendation="Link between Home ↔ Services ↔ Prices ↔ Gallery ↔ Contact.",
                effort=Effort.LOW, score_impact=1.0,
            ))
        return gaps

    def _check_aeo(self, b: HealthScoreBuilder, home: Optional[PageSignals],
                   inner: Optional[PageSignals]) -> List[Gap]:
        gaps: List[Gap] = []
        d = "aeo"
        if not home:
            for k in ("faq_present", "faq_schema", "answer_blocks", "clear_entity"):
                b.check(d, k, False)
            return gaps

        faq_text = bool(home.faq_signals)
        b.check(d, "faq_present", faq_text)
        b.check(d, "faq_schema", home.has_faq_schema)
        if not faq_text:
            gaps.append(Gap(
                id="aeo.no_faq", title="No FAQ content",
                severity=Severity.MAJOR, channel=Channel.AEO,
                description="Answer engines (ChatGPT, Gemini, Perplexity, Google AI "
                            "Overviews) favour pages that directly answer questions "
                            "like 'Do you take walk-ins?' or 'How much is a haircut?'",
                recommendation="Add a 6-8 question FAQ covering price, walk-ins, "
                               "timing, parking, unisex/ladies-only, home service.",
                effort=Effort.LOW, score_impact=3.0, evidence=[home.url],
            ))
        elif not home.has_faq_schema:
            gaps.append(Gap(
                id="aeo.no_faq_schema", title="FAQ exists but isn't marked up",
                severity=Severity.MINOR, channel=Channel.AEO,
                description="FAQ text without FAQPage JSON-LD is harder for answer "
                            "engines to quote verbatim.",
                recommendation="Wrap the FAQ in FAQPage JSON-LD.",
                effort=Effort.LOW, score_impact=1.5, evidence=[home.url],
            ))

        entity = extract_entity_from_jsonld(home.json_ld) if home.json_ld else {}
        entity_ok = bool(entity.get("name")) and (entity.get("address") or entity.get("telephone"))
        b.check(d, "clear_entity", entity_ok or home.has_local_business_schema)
        if not (entity_ok or home.has_local_business_schema):
            gaps.append(Gap(
                id="aeo.no_entity", title="No machine-readable business entity",
                severity=Severity.MAJOR, channel=Channel.AI_VISIBILITY,
                description="AI assistants can't confidently answer 'what is "
                            f"{home.title or 'this business'} and where is it?'",
                recommendation="Publish JSON-LD with name, address, geo, telephone, "
                               "openingHours and sameAs (Instagram/Facebook).",
                effort=Effort.MEDIUM, score_impact=3.0, evidence=[home.url],
            ))

        answer_blocks = home.word_count >= 150 and bool(home.h2)
        b.check(d, "answer_blocks", answer_blocks)
        if not answer_blocks:
            gaps.append(Gap(
                id="aeo.thin_content", title="Thin content / no scannable sections",
                severity=Severity.MINOR, channel=Channel.AEO,
                description=f"{home.word_count} words with few headings — hard for both "
                            "humans and engines to extract answers.",
                recommendation="Restructure into headed sections (Services, Prices, "
                               "Why us, FAQ) with 40-80 word answers each.",
                effort=Effort.MEDIUM, score_impact=1.5,
            ))
        return gaps

    # ----------------------------------------------------- dimension: content
    def _check_content(self, b: HealthScoreBuilder, salon: Salon,
                       home: Optional[PageSignals],
                       inner: Optional[PageSignals]) -> List[Gap]:
        gaps: List[Gap] = []
        d = "content_trust"
        if not home:
            for k in ("services_listed", "pricing", "photos_alt", "testimonials", "about"):
                b.check(d, k, False)
            return gaps

        text = home.text.lower()
        svc_words = ("hair", "cut", "colour", "color", "facial", "spa", "nail",
                     "makeup", "bridal", "massage", "threading", "waxing",
                     "service", "treatment", "spa")
        services_ok = sum(1 for w in svc_words if w in text) >= 3
        b.check(d, "services_listed", services_ok)
        if not services_ok:
            gaps.append(Gap(
                id="content.no_services", title="Services not clearly listed",
                severity=Severity.MAJOR, channel=Channel.CONTENT,
                description="Visitors (and AI) can't tell what the salon actually offers.",
                recommendation="List all core services with 1-line descriptions "
                               "(hair, skin, nails, makeup, bridal, spa).",
                effort=Effort.LOW, score_impact=3.0, evidence=[home.url],
            ))

        price_ok = bool(re.search(r"(₹|rs\.?\s?\d|price|starting at|packages?)", text))
        b.check(d, "pricing", price_ok)
        if not price_ok:
            gaps.append(Gap(
                id="content.no_pricing", title="No prices or packages shown",
                severity=Severity.MAJOR, channel=Channel.CONTENT,
                description="Hidden pricing creates friction; 'price' searches are a "
                            "big share of hyperlocal intent and AI answers quote prices.",
                recommendation="Publish a starting-price list or 'from ₹X' markers "
                               "for the top 8 services.",
                effort=Effort.LOW, score_impact=3.0, evidence=[home.url],
            ))

        photos_ok = home.images_total >= 4
        alts_ok = home.images_total > 0 and home.images_missing_alt <= home.images_total * 0.5
        b.check(d, "photos", photos_ok)
        b.check(d, "photos_alt", alts_ok)
        if not photos_ok:
            gaps.append(Gap(
                id="content.no_photos", title="Too few images",
                severity=Severity.MINOR, channel=Channel.CONTENT,
                description=f"Only {home.images_total} images found — salons are visual; "
                            "proof of work drives bookings.",
                recommendation="Add 8-12 real photos: storefront, interior, team, "
                               "before/after work. Original photos beat stock.",
                effort=Effort.LOW, score_impact=2.0,
            ))
        elif not alts_ok:
            gaps.append(Gap(
                id="content.no_alt", title="Images missing alt text",
                severity=Severity.MINOR, channel=Channel.SEO,
                description=f"{home.images_missing_alt}/{home.images_total} images have "
                            "no alt text — missed image-search and accessibility signal.",
                recommendation='Add descriptive alt text, e.g. alt="Bridal makeup by '
                               f'{salon.name} in {salon.area}".',
                effort=Effort.LOW, score_impact=1.0,
            ))

        review_ok = bool(re.search(r"(review|rating|testimonial|⭐|★|\d\.\d\s*/?\s*5)", text))
        b.check(d, "testimonials", review_ok)
        if not review_ok:
            gaps.append(Gap(
                id="content.no_reviews_on_site", title="No testimonials / ratings on site",
                severity=Severity.MAJOR, channel=Channel.REPUTATION,
                description="No social proof on the page itself — reduces booking "
                            "confidence and rich-snippet eligibility.",
                recommendation="Show your 3 best Google reviews + aggregate rating "
                               "(Review JSON-LD), and link to all reviews.",
                effort=Effort.LOW, score_impact=3.0, evidence=[home.url],
            ))

        about_ok = bool(re.search(r"(about|since \d{4}|years? (of )?experience|our team|our story)",
                                  text, re.I))
        b.check(d, "about", about_ok)
        if not about_ok:
            gaps.append(Gap(
                id="content.no_about", title="No About / trust story",
                severity=Severity.MINOR, channel=Channel.CONTENT,
                description="No credibility anchor (years in business, team, hygiene "
                            "standards) on the site.",
                recommendation="Add a short About block: years in business, stylist "
                               "credentials, hygiene & product brands used.",
                effort=Effort.LOW, score_impact=1.5,
            ))
        return gaps

    # --------------------------------------------------------- dimension: social
    def _check_social(self, b: HealthScoreBuilder, salon: Salon,
                      home: Optional[PageSignals], ctx: Context) -> List[Gap]:
        gaps: List[Gap] = []
        d = "social"
        linked = set(home.social_links.keys()) if home else set()
        ig_ok = bool(salon.instagram) or "instagram" in linked
        fb_ok = bool(salon.facebook) or "facebook" in linked

        b.check(d, "instagram", ig_ok)
        b.check(d, "facebook", fb_ok)
        if not ig_ok and not fb_ok:
            gaps.append(Gap(
                id="social.none", title="No social profiles linked",
                severity=Severity.MAJOR, channel=Channel.SOCIAL,
                description="No Instagram or Facebook presence linked from the site — "
                            "salons live or die by social proof and reels.",
                recommendation="Create/claim Instagram + Facebook, link them in the "
                               "site footer, and add sameAs to your JSON-LD.",
                effort=Effort.LOW, score_impact=3.0,
            ))
        else:
            if not ig_ok:
                gaps.append(Gap(
                    id="social.no_instagram", title="Instagram not present/linked",
                    severity=Severity.MINOR, channel=Channel.SOCIAL,
                    description="Instagram is the #1 discovery channel for salon work "
                                "in India.",
                    recommendation="Open an Instagram business account and link it "
                                   "everywhere; post 3 reels/week.",
                    effort=Effort.LOW, score_impact=1.5,
                ))
            if not fb_ok:
                gaps.append(Gap(
                    id="social.no_facebook", title="Facebook page not linked",
                    severity=Severity.MINOR, channel=Channel.SOCIAL,
                    description="Facebook pages still surface in local search and "
                                "Google's knowledge panel.",
                    recommendation="Maintain a Facebook page with NAP + hours identical "
                                   "to Google.",
                    effort=Effort.LOW, score_impact=1.0,
                ))

        # linked-from-site check
        if (ig_ok or fb_ok) and home and not linked:
            gaps.append(Gap(
                id="social.not_on_site", title="Social profiles not linked from website",
                severity=Severity.MINOR, channel=Channel.SOCIAL,
                description="Profiles exist in your records but the website doesn't "
                            "link them — lost cross-channel authority.",
                recommendation="Add social icons/links in the footer and sameAs in JSON-LD.",
                effort=Effort.LOW, score_impact=1.0,
            ))
        b.check(d, "linked_on_site", bool(linked) or not (ig_ok or fb_ok))
        return gaps
