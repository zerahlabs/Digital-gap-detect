"""SEO, AEO & GEO Agent — hyperlocal discoverability, search rankings,
AI visibility and competitor performance.

Three lenses on "can this salon be found?":

  SEO   — classic on-page + local technical fundamentals
  AEO   — answer-engine readiness (can ChatGPT/Gemini/Perplexity quote you?)
  GEO   — geographic grounding (NAP, map, schema, area pages, citations)

Plus:
  * hyperlocal keyword ranking (modelled or provider-backed)
  * AI visibility index
  * competitor benchmarking against the salon's declared rival set
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

from ..collectors.html_signals import (
    PageSignals,
    analyse_html,
    extract_entity_from_jsonld,
)
from ..collectors.providers import ModelledRankingProvider, RankingProvider
from ..models import (
    AgentResult,
    Channel,
    CompetitorSnapshot,
    Effort,
    Gap,
    RankingCheck,
    Salon,
    Severity,
)
from ..scoring import HealthScoreBuilder
from .base import Context, SubAgent

AGENT_NAME = "seo_aeo_geo"

# weights for the discoverability score (sum = 1.0)
DISCOVERABILITY_WEIGHTS = {
    "seo": 0.25,
    "aeo": 0.20,
    "geo": 0.20,
    "ai_visibility": 0.15,
    "hyperlocal": 0.10,
    "competitive": 0.10,
}

# signals feeding the AI visibility index (0-100)
AI_SIGNALS = {
    "localbusiness_schema": (0.22, "LocalBusiness JSON-LD published"),
    "geo_coordinates": (0.14, "Geo coordinates in structured data"),
    "nap_on_page": (0.14, "Name+Address+Phone present in page text"),
    "faq_schema": (0.14, "FAQPage markup for direct answers"),
    "faq_content": (0.10, "Question/answer content on page"),
    "clear_entity": (0.10, "Unambiguous business entity statements"),
    "sameas_links": (0.08, "sameAs links to social profiles"),
    "llms_txt": (0.08, "llms.txt agent-friendly site guide"),
}


class SEOAEOGEOAgent(SubAgent):
    name = AGENT_NAME
    version = "1.0.0"

    def __init__(self, ranking_provider: Optional[RankingProvider] = None):
        self.ranking_provider = ranking_provider or ModelledRankingProvider()

    # ------------------------------------------------------------------ run
    def run(self, ctx: Context) -> AgentResult:
        salon = ctx.salon
        errors: List[str] = []
        gaps: List[Gap] = []

        home = self._fetch_home(ctx, salon, errors)
        text_l = (home.text if home else "").lower()

        # ---- SEO -------------------------------------------------------
        seo_checks, seo_gaps = self._seo_checks(salon, home, ctx)
        gaps += seo_gaps

        # ---- AEO -------------------------------------------------------
        aeo_checks, aeo_gaps = self._aeo_checks(salon, home, ctx, text_l)
        gaps += aeo_gaps

        # ---- GEO -------------------------------------------------------
        geo_checks, geo_gaps = self._geo_checks(salon, home, text_l)
        gaps += geo_gaps

        # ---- AI visibility index ---------------------------------------
        ai_index, ai_factors, ai_gaps = self._ai_visibility(salon, home, text_l, ctx)
        gaps += ai_gaps

        # ---- hyperlocal rankings ---------------------------------------
        keywords = salon.hyperlocal_keywords
        on_page = {
            "title_geo": bool(home) and (salon.area.lower() in home.title.lower()
                                         or salon.city.lower() in home.title.lower()),
            "h1_geo": bool(home) and any(
                salon.area.lower() in h.lower() or salon.city.lower() in h.lower()
                for h in home.h1
            ),
            "description_geo": bool(home) and (
                salon.area.lower() in home.meta_description.lower()
                or salon.city.lower() in home.meta_description.lower()
            ),
            "local_schema": bool(home and home.has_local_business_schema),
            "google_listing": bool(salon.google_listing),
            "directory": bool(salon.justdial),
        }
        provider = self.ranking_provider
        if isinstance(provider, ModelledRankingProvider):
            # calibrate the offline model with observed on-page strength
            base = 0.30 if home else 0.08   # no site ≈ invisible
            strength = base + 0.08 * sum(on_page[k] for k in
                                         ("title_geo", "h1_geo", "description_geo"))
            strength += 0.12 if on_page["local_schema"] else 0.0
            strength += 0.15 if on_page["google_listing"] else 0.0
            strength += 0.05 if on_page["directory"] else 0.0
            provider = ModelledRankingProvider(salon_strength=strength)
        rankings = provider.positions(salon, keywords, on_page)

        # ---- competitors ------------------------------------------------
        snapshots, comp_gaps = self._benchmark_competitors(ctx, salon, home, on_page)
        gaps += comp_gaps

        # ---- discoverability score --------------------------------------
        builder = HealthScoreBuilder(weights=dict(DISCOVERABILITY_WEIGHTS))
        for k, v in seo_checks.items():
            builder.check("seo", k, v)
        for k, v in aeo_checks.items():
            builder.check("aeo", k, v)
        for k, v in geo_checks.items():
            builder.check("geo", k, v)
        # ai_visibility as a continuous factor: encode via weighted booleans
        for key, (w, _label) in AI_SIGNALS.items():
            builder.check("ai_visibility", key, ai_factors.get(key, False))
        # hyperlocal: presence of rankings in top 10 / top 20
        top10 = sum(1 for r in rankings if r.position and r.position <= 10)
        top20 = sum(1 for r in rankings if r.position and r.position <= 20)
        builder.check("hyperlocal", "any_top10", top10 > 0)
        builder.check("hyperlocal", "top10_rate_30pct", top10 >= max(1, len(rankings) * 0.3))
        builder.check("hyperlocal", "top20_rate_60pct", top20 >= len(rankings) * 0.6)
        builder.check("hyperlocal", "onpage_geo_match", on_page["title_geo"] and on_page["h1_geo"])
        # competitive: beating/near median competitor
        if snapshots:
            own_proxy = self._quick_score(home, on_page)
            comp_scores = [s.health_score for s in snapshots if s.health_score is not None]
            if comp_scores:
                median = sorted(comp_scores)[len(comp_scores) // 2]
                builder.check("competitive", "at_or_above_median", own_proxy >= median)
                builder.check("competitive", "within_10_of_best",
                              own_proxy >= max(comp_scores) - 10)
            else:
                builder.check("competitive", "at_or_above_median", True)
                builder.check("competitive", "within_10_of_best", True)
        else:
            builder.check("competitive", "no_competitors_listed", True)

        score = builder.build()

        # ---- findings -----------------------------------------------------
        vis_rate = round(100.0 * sum(1 for r in rankings if r.position) / max(1, len(rankings)), 1)
        avg_pos = self._avg_position(rankings)
        findings: Dict = {
            "seo": seo_checks,
            "aeo": aeo_checks,
            "geo": geo_checks,
            "ai_visibility": {
                "index": ai_index,
                "factors": {k: {"passed": v, "weight": AI_SIGNALS[k][0],
                                "label": AI_SIGNALS[k][1]}
                            for k, v in ai_factors.items()},
                "grade": self._ai_grade(ai_index),
            },
            "hyperlocal": {
                "keywords_tracked": len(keywords),
                "keywords": keywords,
                "rankings": [r.to_dict() for r in rankings],
                "visibility_rate_pct": vis_rate,
                "average_position": avg_pos,
                "top10_count": top10,
                "provider": provider.name,
                "note": ("Modelled positions (offline). Connect a SERP provider "
                         "for live rankings." if provider.name == "modelled"
                         else f"Live positions via {provider.name}"),
            },
            "competitors": [s.to_dict() for s in snapshots],
            "competitor_summary": self._competitor_summary(salon, snapshots),
            "keyword_gap": self._keyword_gap(rankings),
        }

        return self._result(findings=findings, gaps=gaps, score=score, errors=errors)

    # ------------------------------------------------------------------ SEO
    def _seo_checks(self, salon: Salon, home: Optional[PageSignals],
                    ctx: Context) -> Tuple[Dict[str, bool], List[Gap]]:
        checks: Dict[str, bool] = {}
        gaps: List[Gap] = []
        if not home:
            return {k: False for k in
                    ("title", "meta_description", "h1", "canonical", "robots",
                     "sitemap", "geo_in_title", "https", "mobile")}, [
                Gap(id="seo.no_site", title="No site to optimise",
                    severity=Severity.CRITICAL, channel=Channel.SEO,
                    description="SEO cannot run without a website.",
                    recommendation="Build the site first — see Digital Audit Agent.",
                    effort=Effort.HIGH, score_impact=8.0)
            ]

        checks["title"] = home.has_title and len(home.title) <= 65
        checks["meta_description"] = home.has_meta_description and \
            len(home.meta_description) <= 170
        checks["h1"] = home.has_h1
        checks["canonical"] = bool(home.canonical)
        origin = "/".join(home.url.split("/")[:3])
        robots = ctx.fetcher.get(origin + "/robots.txt")
        checks["robots"] = robots.ok and "sitemap" in robots.body.lower()
        sm = ctx.fetcher.get(origin + "/sitemap.xml")
        checks["sitemap"] = sm.ok and "<url" in sm.body.lower()

        geo_terms = (salon.area.lower(), salon.city.lower())
        checks["geo_in_title"] = any(t in home.title.lower() for t in geo_terms)
        checks["geo_in_description"] = any(t in home.meta_description.lower() for t in geo_terms)
        checks["geo_in_h1"] = any(t in h.lower() for t in geo_terms for h in home.h1)
        checks["https"] = home.has_https
        checks["mobile"] = home.has_viewport

        if not checks["geo_in_title"]:
            gaps.append(Gap(
                id="seo.geo_not_in_title", title="Location missing from title tag",
                severity=Severity.MAJOR, channel=Channel.SEO,
                description="Hyperlocal queries like 'salon in "
                            f"{salon.area}' need the place word in the title to match.",
                recommendation=f"Title pattern: '{salon.name} | {salon.area}, "
                               f"{salon.city} Hair & Beauty Salon'.",
                effort=Effort.LOW, score_impact=3.0, evidence=[home.title],
            ))
        if not checks["geo_in_description"] and home.has_meta_description:
            gaps.append(Gap(
                id="seo.geo_not_in_desc", title="Location missing from meta description",
                severity=Severity.MINOR, channel=Channel.SEO,
                description="Snippet loses the local relevance boost.",
                recommendation=f"Mention '{salon.area}' and '{salon.city}' in the "
                               "meta description.",
                effort=Effort.LOW, score_impact=1.0, evidence=[home.meta_description[:90]],
            ))
        if not checks["sitemap"]:
            gaps.append(Gap(
                id="seo.sitemap_missing", title="Sitemap missing or unreachable",
                severity=Severity.MINOR, channel=Channel.SEO,
                description="Indexation coverage risk.",
                recommendation="Publish and submit sitemap.xml to Search Console.",
                effort=Effort.LOW, score_impact=1.5,
            ))
        # content should mention the locality (local relevance)
        checks["geo_in_content"] = any(
            t in home.text.lower() for t in geo_terms
        )
        if not checks["geo_in_content"]:
            gaps.append(Gap(
                id="seo.geo_not_in_content", title="Page copy never mentions the locality",
                severity=Severity.MAJOR, channel=Channel.GEO,
                description="Without place names in body copy, the page is ambiguous "
                            "about which neighbourhood it serves.",
                recommendation=f"Weave '{salon.area}' and nearby landmark names into "
                               "2-3 natural sentences (and a 'Serving "
                               f"{salon.city}' line).",
                effort=Effort.LOW, score_impact=2.5, evidence=[home.url],
            ))
        return checks, gaps

    # ------------------------------------------------------------------ AEO
    def _aeo_checks(self, salon: Salon, home: Optional[PageSignals], ctx: Context,
                    text_l: str) -> Tuple[Dict[str, bool], List[Gap]]:
        checks: Dict[str, bool] = {}
        gaps: List[Gap] = []
        if not home:
            return {k: False for k in ("faq", "faq_schema", "question_headings",
                                       "llms_txt", "answer_first")}, []

        question_headings = any(
            re.match(r"^(how|what|where|when|why|which|is|are|do|does|can)\b", h, re.I)
            or h.strip().endswith("?")
            for h in home.h1 + home.h2 + home.h3
        )
        checks["faq_content"] = bool(home.faq_signals)
        checks["faq_schema"] = home.has_faq_schema
        checks["question_headings"] = question_headings

        # llms.txt — the emerging agent-friendly site guide
        origin = "/".join(home.url.split("/")[:3])
        llms = ctx.fetcher.get(origin + "/llms.txt")
        checks["llms_txt"] = llms.ok and len(llms.body.strip()) > 40

        # answer-first: does the opening paragraph state what/where/price?
        first_block = text_l[:600]
        checks["answer_first"] = any(
            w in first_block for w in ("salon", "hair", "beauty", "parlour")
        ) and any(w in first_block for w in (salon.area.lower(), salon.city.lower()))

        checks["services_machine_readable"] = home.has_local_business_schema

        if not checks["faq_content"]:
            gaps.append(Gap(
                id="aeo.missing_faq", title="No FAQ for answer engines",
                severity=Severity.MAJOR, channel=Channel.AEO,
                description="AI assistants answering 'best salon in "
                            f"{salon.city}' can't quote you without Q&A content.",
                recommendation="Add 6-8 real customer questions with 2-3 sentence "
                               "answers (prices, walk-ins, parking, timings, "
                               "ladies/unisex, home service).",
                effort=Effort.LOW, score_impact=3.0, evidence=[home.url],
            ))
        if not checks["faq_schema"]:
            gaps.append(Gap(
                id="aeo.missing_faq_schema", title="FAQPage structured data missing",
                severity=Severity.MINOR, channel=Channel.AEO,
                description="Without FAQPage JSON-LD, answers are less likely to be "
                            "surfaced as direct quotes.",
                recommendation="Emit FAQPage JSON-LD mirroring the visible FAQ.",
                effort=Effort.LOW, score_impact=1.5,
            ))
        if not checks["question_headings"]:
            gaps.append(Gap(
                id="aeo.no_question_headings", title="No question-style headings",
                severity=Severity.MINOR, channel=Channel.AEO,
                description="Question headings are the anchors answer engines match "
                            "against conversational queries.",
                recommendation='Add H2s like "How much does a haircut cost at '
                               f'{salon.name}?" and "Do you take walk-ins?"',
                effort=Effort.LOW, score_impact=1.5,
            ))
        if not checks["llms_txt"]:
            gaps.append(Gap(
                id="aeo.no_llms_txt", title="No llms.txt on the site",
                severity=Severity.MINOR, channel=Channel.AI_VISIBILITY,
                description="llms.txt is the emerging standard for telling AI agents "
                            "what your site contains.",
                recommendation="Publish /llms.txt: a short markdown map of key pages "
                               "(services, prices, booking, FAQ) + NAP.",
                effort=Effort.LOW, score_impact=1.5,
            ))
        if not checks["answer_first"]:
            gaps.append(Gap(
                id="aeo.no_answer_first", title="Opening copy doesn't answer who/where",
                severity=Severity.MINOR, channel=Channel.AEO,
                description="First ~60 words should directly state what the business "
                            "is and where it is — this is what gets quoted.",
                recommendation='Lead with: "' + salon.name + ' is a ' + salon.area
                               + ', ' + salon.city + ' salon for hair, skin and beauty'
                               ' — walk-ins welcome, open daily."',
                effort=Effort.LOW, score_impact=1.5, evidence=[home.url[:120]],
            ))
        return checks, gaps

    # ------------------------------------------------------------------ GEO
    def _geo_checks(self, salon: Salon, home: Optional[PageSignals],
                    text_l: str) -> Tuple[Dict[str, bool], List[Gap]]:
        checks: Dict[str, bool] = {}
        gaps: List[Gap] = []
        if not home:
            return {k: False for k in ("address_on_page", "map_embed", "geo_schema",
                                       "pincode", "area_pages", "nap_consistent")}, []

        addr_ok = bool(home.address_hits) or bool(salon.address)
        checks["address_on_page"] = addr_ok
        checks["map_embed"] = home.has_map_embed
        checks["geo_schema"] = home.has_local_business_schema and bool(
            extract_entity_from_jsonld(home.json_ld).get("geo")
            or re.search(r'"geo"|"latitude"|"longitude"', str(home.json_ld))
        )
        pin_ok = bool(re.search(r"\b\d{6}\b", home.text)) or bool(
            salon.address and re.search(r"\b\d{6}\b", salon.address)
        )
        checks["pincode"] = pin_ok

        # area / neighbourhood pages (or at least a service-area statement)
        area_page = any(
            salon.area.lower() in (h + " " + a).lower()
            and any(w in h.lower() for w in ("service", "area", "cover", "near", "in "))
            for h, a in [(x, y) for x, y in home.all_links]
        ) or bool(re.search(r"(serving|covering|areas? we serve|nearby)", text_l))
        checks["area_coverage"] = area_page

        # NAP consistency between page text and the salon record
        nap_match = True
        if salon.phone and home.phone_hits:
            nap_match = salon.phone.replace(" ", "")[-10:] in [
                h.replace(" ", "") for h in home.phone_hits
            ] or any(h in salon.phone for h in home.phone_hits)
        checks["nap_consistent"] = nap_match and addr_ok
        checks["near_me_ready"] = checks["address_on_page"] and checks["map_embed"] and \
            home.has_local_business_schema

        if not checks["map_embed"]:
            gaps.append(Gap(
                id="geo.no_map_embed", title="Google Map not embedded",
                severity=Severity.MAJOR, channel=Channel.GEO,
                description="Map embeds are a strong proximity signal and reduce "
                            "friction for walk-ins judging distance.",
                recommendation="Embed the Google Business Profile map iframe in the "
                               "contact section.",
                effort=Effort.LOW, score_impact=2.5, evidence=[home.url],
            ))
        if not checks["geo_schema"]:
            gaps.append(Gap(
                id="geo.no_geo_schema", title="Structured data lacks geo coordinates",
                severity=Severity.MAJOR, channel=Channel.GEO,
                description="No lat/long in JSON-LD — map-pack and AI location "
                            "answers get a weaker fix on the salon.",
                recommendation="Add geo: {latitude, longitude} to your LocalBusiness "
                               "JSON-LD (copy from Google Maps > Share > embed).",
                effort=Effort.LOW, score_impact=2.5,
            ))
        if not checks["pincode"]:
            gaps.append(Gap(
                id="geo.no_pincode", title="Pincode not visible",
                severity=Severity.MINOR, channel=Channel.GEO,
                description="Pincode anchors locality and matches 'salon in "
                            "<postal code>' style queries.",
                recommendation="Show the 6-digit pincode in the address block.",
                effort=Effort.LOW, score_impact=1.0,
            ))
        if not checks["area_coverage"]:
            gaps.append(Gap(
                id="geo.no_area_coverage", title="No service-area / neighbourhood coverage",
                severity=Severity.MAJOR, channel=Channel.GEO,
                description="No statement of which localities you serve — you lose "
                            "long-tail 'salon near <locality>' queries.",
                recommendation=f'Add a "Areas we serve" line or small section listing '
                               f"neighbourhoods around {salon.area} with one sentence each.",
                effort=Effort.LOW, score_impact=2.5,
            ))
        if not checks["nap_consistent"]:
            gaps.append(Gap(
                id="geo.nap_mismatch", title="NAP mismatch between record and website",
                severity=Severity.MAJOR, channel=Channel.GEO,
                description="Phone/address on site differs from your profile data — "
                            "citation trust breaks.",
                recommendation="Align every field character-for-character with your "
                               "Google Business Profile.",
                effort=Effort.LOW, score_impact=2.0,
                evidence=[f"record phone={salon.phone}", f"page phones={home.phone_hits}"],
            ))
        return checks, gaps

    # -------------------------------------------------------- AI visibility
    def _ai_visibility(self, salon: Salon, home: Optional[PageSignals],
                       text_l: str, ctx: Context) -> Tuple[float, Dict[str, bool], List[Gap]]:
        factors: Dict[str, bool] = {
            "localbusiness_schema": bool(home and home.has_local_business_schema),
            "geo_coordinates": bool(
                home and home.json_ld and re.search(
                    r'"(latitude|longitude|geo)"', str(home.json_ld), re.I
                )
            ),
            "nap_on_page": bool(
                home and home.address_hits and home.phone_hits
            ) or bool(salon.address and salon.phone),
            "faq_schema": bool(home and home.has_faq_schema),
            "faq_content": bool(home and home.faq_signals),
            "clear_entity": bool(
                home and home.title and home.h1 and salon.name.lower() in text_l
            ),
            "sameas_links": bool(home and home.json_ld and "sameAs" in str(home.json_ld))
                or bool(home and home.social_links),
            "llms_txt": False,
        }
        if home:
            origin = "/".join(home.url.split("/")[:3])
            factors["llms_txt"] = ctx.fetcher.get(origin + "/llms.txt").ok

        index = round(100.0 * sum(
            w for k, (w, _) in AI_SIGNALS.items() if factors.get(k)
        ), 1)
        # missing factors below threshold -> gap
        gaps: List[Gap] = []
        missing = [AI_SIGNALS[k][1] for k, v in factors.items()
                   if not v and AI_SIGNALS[k][0] >= 0.10]
        if index < 60:
            gaps.append(Gap(
                id="ai.low_visibility", title=f"AI visibility index only {index}/100",
                severity=Severity.MAJOR, channel=Channel.AI_VISIBILITY,
                description="When customers ask an AI assistant about salons in "
                            f"{salon.city}, this salon is unlikely to be described "
                            "accurately. Missing: " + "; ".join(missing[:4]),
                recommendation="Priority order: LocalBusiness JSON-LD with geo+hours, "
                               "FAQ content, llms.txt, sameAs social links — "
                               "these close most of the gap.",
                effort=Effort.MEDIUM, score_impact=5.0,
                evidence=[f"missing: {m}" for m in missing],
            ))
        return index, factors, gaps

    # ------------------------------------------------------------ competitors
    def _benchmark_competitors(self, ctx: Context, salon: Salon,
                               home: Optional[PageSignals],
                               on_page: Dict[str, bool]
                               ) -> Tuple[List[CompetitorSnapshot], List[Gap]]:
        snapshots: List[CompetitorSnapshot] = []
        gaps: List[Gap] = []
        for site in salon.competitors:
            if not site:
                continue
            url = site if site.startswith("http") else "https://" + site
            res = ctx.fetcher.get(url)
            if not (res.ok and res.html):
                snapshots.append(CompetitorSnapshot(
                    name=self._pretty_host(url), website=url,
                    notes=f"unreachable ({res.error or res.status})"
                ))
                continue
            sig = analyse_html(url, res.html, area=salon.area, city=salon.city)
            checks = {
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
            score = round(100.0 * sum(checks.values()) / len(checks), 1)
            interesting = ["booking", "faq", "map", "reviews", "local_schema",
                           "content_depth", "photos", "mobile", "meta_description",
                           "title", "h1", "https"]
            strengths = sorted(
                (k for k, v in checks.items() if v),
                key=lambda k: interesting.index(k) if k in interesting else 99,
            )
            weaknesses = sorted(
                (k for k, v in checks.items() if not v),
                key=lambda k: interesting.index(k) if k in interesting else 99,
            )
            pretty = {k.replace("_", " ") for k in weaknesses}
            snapshots.append(CompetitorSnapshot(
                name=self._pretty_host(url), website=url, health_score=score,
                strengths=[s.replace("_", " ") for s in strengths],
                weaknesses=sorted(pretty)[:6],
                notes=f"{sig.word_count} words, {sig.images_total} images",
            ))

        # competitive gaps: what rivals do that we don't
        if snapshots and home:
            own = self._quick_score(home, on_page)
            best = max((s.health_score or 0) for s in snapshots)
            if best - own >= 10:
                top = max(snapshots, key=lambda s: s.health_score or 0)
                gaps.append(Gap(
                    id="comp.behind_leader", title=f"Trailing {top.name} by "
                                                   f"{round(best - own)} pts",
                    severity=Severity.MAJOR, channel=Channel.COMPETITIVE,
                    description=f"Closest benchmark {top.name} scores {best}/100 vs "
                                f"{own}/100 here. Their edge: "
                                f"{', '.join(top.strengths[:3]) or 'n/a'}.",
                    recommendation="Close the top 2 gaps the leader has that you don't "
                                   "(usually booking + structured data).",
                    effort=Effort.MEDIUM, score_impact=4.0,
                    evidence=[f"{s.name}: {s.health_score}" for s in snapshots],
                ))
            # shared strengths we lack
            leader_strengths = set()
            for s in snapshots:
                leader_strengths.update(s.strengths)
            own_missing = [
                s.replace("_", " ") for s in self._quick_checks(home, on_page)
                if not self._quick_checks(home, on_page)[s]
            ]
            common = sorted(leader_strengths & set(own_missing))[:4]
            if common and snapshots:
                gaps.append(Gap(
                    id="comp.missing_table_stakes", title="Missing table-stakes features "
                                                          "competitors have",
                    severity=Severity.MAJOR, channel=Channel.COMPETITIVE,
                    description="Competitors provide: " + ", ".join(common) +
                                " — this salon does not.",
                    recommendation=f"Implement: {', '.join(common)}.",
                    effort=Effort.MEDIUM, score_impact=3.0,
                    evidence=common,
                ))
        return snapshots, gaps

    @staticmethod
    def _quick_checks(home: Optional[PageSignals], on_page: Dict[str, bool]) -> Dict[str, bool]:
        if not home:
            return {}
        return {
            "https": home.has_https,
            "title": home.has_title,
            "meta_description": home.has_meta_description,
            "h1": home.has_h1,
            "mobile": home.has_viewport,
            "local_schema": home.has_local_business_schema,
            "faq": home.has_faq_schema or bool(home.faq_signals),
            "map": home.has_map_embed,
            "photos": home.images_total >= 4,
            "reviews": bool(re.search(r"(review|rating|testimonial|★|⭐)", home.text, re.I)),
            "booking": bool(home.booking_signals),
            "content_depth": home.word_count >= 250,
        }

    @classmethod
    def _quick_score(cls, home: Optional[PageSignals], on_page: Dict[str, bool]) -> float:
        checks = cls._quick_checks(home, on_page)
        if not checks:
            return 0.0
        return round(100.0 * sum(checks.values()) / len(checks), 1)

    # -------------------------------------------------------------- summaries
    @staticmethod
    def _fetch_home(ctx: Context, salon: Salon, errors: List[str]) -> Optional[PageSignals]:
        if not salon.website:
            errors.append("no website configured")
            return None
        url = salon.website if salon.website.startswith("http") else "https://" + salon.website
        res = ctx.fetcher.get(url)
        if not (res.ok and res.html):
            errors.append(f"website fetch failed: {res.error or res.status}")
            return None
        return analyse_html(url, res.html, area=salon.area, city=salon.city)

    @staticmethod
    def _avg_position(rankings: List[RankingCheck]) -> Optional[float]:
        found = [r.position for r in rankings if r.position]
        return round(sum(found) / len(found), 1) if found else None

    @staticmethod
    def _ai_grade(idx: float) -> str:
        if idx >= 85:
            return "Excellent"
        if idx >= 70:
            return "Good"
        if idx >= 50:
            return "Fair"
        if idx >= 30:
            return "Weak"
        return "Invisible"

    @staticmethod
    def _keyword_gap(rankings: List[RankingCheck]) -> Dict:
        missed = [r.keyword for r in rankings if not r.position or r.position > 10]
        won = [r.keyword for r in rankings if r.position and r.position <= 10]
        return {"winning": won, "losing": missed, "losing_count": len(missed)}

    @staticmethod
    def _competitor_summary(salon: Salon, snaps: List[CompetitorSnapshot]) -> Dict:
        if not snaps:
            return {"count": 0, "message": "No competitors declared — add rival "
                                           "websites to benchmark against."}
        scored = [s for s in snaps if s.health_score is not None]
        return {
            "count": len(snaps),
            "scored": len(scored),
            "best": max((s.name for s in scored),
                        key=lambda _: max((x.health_score or 0 for x in scored), default=0),
                        default=None) if scored else None,
            "leader_score": max((s.health_score or 0 for s in scored), default=None),
            "names": [s.name for s in snaps],
        }

    @staticmethod
    def _pretty_host(url: str) -> str:
        host = re.sub(r"^https?://(www\.)?", "", url).split("/")[0]
        stem = host.split(".")[0]
        for suffix in ("salon", "salons", "parlour", "beauty", "studio"):
            if stem.lower().endswith(suffix) and len(stem) > len(suffix):
                stem = stem[: -len(suffix)]
                break
        return stem.capitalize() or host.capitalize()
