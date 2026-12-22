"""Dependency-free HTML analysis used by both analysis agents.

Extracts the signals the agents score against: title, meta description,
headings, canonical/robots, structured data (JSON-LD), visible text,
links, images, contact signals (NAP), FAQ markers, map embeds, etc.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlparse


class _Extractor(HTMLParser):
    """Single-pass HTML signal extractor."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.meta: Dict[str, str] = {}
        self.h1: List[str] = []
        self.h2: List[str] = []
        self.h3: List[str] = []
        self.canonical = ""
        self.robots_meta = ""
        self.viewport = ""
        self.links: List[Tuple[str, str]] = []      # (href, anchor_text)
        self.images: List[Dict[str, str]] = []       # src, alt
        self.json_ld: List[dict] = []
        self.scripts_external: List[str] = []
        self.stylesheets: List[str] = []
        self.iframes: List[str] = []
        self._text_buf: List[str] = []
        self._skip_text = 0
        self._in_title = False
        self._in_h: Optional[str] = None
        self._anchor_buf: Optional[List[str]] = None
        self._anchor_href = ""
        self.lang = ""
        self.has_form = False
        self.form_actions: List[str] = []
        self.buttons: List[str] = []
        self._in_script_or_style = 0
        self._ld_buf: Optional[List[str]] = None
        self._in_button = False
        self._button_buf: List[str] = []
        self.open_tags: Dict[str, int] = {}

    # -- helpers -------------------------------------------------------
    def _attr(self, attrs, name: str) -> str:
        for k, v in attrs:
            if k == name:
                return v or ""
        return ""

    def handle_starttag(self, tag: str, attrs) -> None:
        self.open_tags[tag] = self.open_tags.get(tag, 0) + 1
        if tag == "html":
            self.lang = self._attr(attrs, "lang") or self.lang
        elif tag == "title":
            self._in_title = True
        elif tag in ("h1", "h2", "h3"):
            self._in_h = tag
        elif tag == "meta":
            name = (self._attr(attrs, "name") or self._attr(attrs, "property")).lower()
            content = self._attr(attrs, "content")
            if name and content:
                self.meta[name] = content.strip()
                if name == "robots":
                    self.robots_meta = content.strip().lower()
                if name == "viewport":
                    self.viewport = content.strip()
        elif tag == "link":
            rel = self._attr(attrs, "rel").lower()
            href = self._attr(attrs, "href")
            if "canonical" in rel:
                self.canonical = href
            if rel == "stylesheet" and href:
                self.stylesheets.append(href)
        elif tag == "a":
            self._anchor_buf = []
            self._anchor_href = self._attr(attrs, "href")
        elif tag == "img":
            self.images.append(
                {"src": self._attr(attrs, "src"), "alt": self._attr(attrs, "alt")}
            )
        elif tag == "script":
            src = self._attr(attrs, "src")
            if src:
                self.scripts_external.append(src)
            self._ld_buf = []
        elif tag == "style":
            self._in_script_or_style += 1
        elif tag == "iframe":
            self.iframes.append(self._attr(attrs, "src"))
        elif tag == "form":
            self.has_form = True
            self.form_actions.append(self._attr(attrs, "action"))
        elif tag == "button":
            self._in_button = True
            self._button_buf = []
        elif tag in ("noscript",):
            self._skip_text += 1

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
        elif tag in ("h1", "h2", "h3") and self._in_h == tag:
            self._in_h = None
        elif tag == "a" and self._anchor_buf is not None:
            text = " ".join(self._anchor_buf).strip()
            if self._anchor_href or text:
                self.links.append((self._anchor_href, text))
            self._anchor_buf = None
        elif tag == "script":
            if self._ld_buf is not None:
                blob = "".join(self._ld_buf).strip()
                if blob:
                    try:
                        self.json_ld.append(json.loads(blob))
                    except (json.JSONDecodeError, ValueError):
                        # tolerate concatenated / trailing-comma JSON-LD
                        for part in re.findall(r"\{.*?\}(?=\s*\{|\s*$)", blob, re.S):
                            try:
                                self.json_ld.append(json.loads(part))
                            except (json.JSONDecodeError, ValueError):
                                pass
            self._ld_buf = None
        elif tag == "style":
            self._in_script_or_style = max(0, self._in_script_or_style - 1)
        elif tag == "button" and self._in_button:
            self.buttons.append(" ".join(self._button_buf).strip())
            self._in_button = False
        elif tag == "noscript":
            self._skip_text = max(0, self._skip_text - 1)
        self.open_tags[tag] = max(0, self.open_tags.get(tag, 0) - 1)

    def handle_data(self, data: str) -> None:
        if self._in_script_or_style or self._skip_text:
            return
        if self._in_title:
            self.title += data
        if self._in_h:
            getattr(self, self._in_h).append(data)
        if self._anchor_buf is not None:
            self._anchor_buf.append(data)
        if self._in_button:
            self._button_buf.append(data)
        if self._ld_buf is not None and self.open_tags.get("script", 0):
            self._ld_buf.append(data)
        else:
            self._text_buf.append(data)


# --------------------------------------------------------------------------
# Public analysis API
# --------------------------------------------------------------------------

@dataclass
class PageSignals:
    url: str = ""
    fetched: bool = False
    status: int = 0
    error: str = ""
    load_ms: int = 0
    title: str = ""
    meta_description: str = ""
    meta_robots: str = ""
    viewport: str = ""
    canonical: str = ""
    lang: str = ""
    h1: List[str] = field(default_factory=list)
    h2: List[str] = field(default_factory=list)
    h3: List[str] = field(default_factory=list)
    text: str = ""
    word_count: int = 0
    json_ld: List[dict] = field(default_factory=list)
    json_ld_types: List[str] = field(default_factory=list)
    links_internal: int = 0
    links_external: int = 0
    all_links: List[Tuple[str, str]] = field(default_factory=list)  # (href, anchor)
    social_links: Dict[str, str] = field(default_factory=dict)
    images_total: int = 0
    images_missing_alt: int = 0
    has_https: bool = False
    mixed_content: bool = False
    has_viewport: bool = False
    stylesheets: int = 0
    scripts: int = 0
    iframes: List[str] = field(default_factory=list)
    has_map_embed: bool = False
    has_form: bool = False
    buttons: List[str] = field(default_factory=list)
    phone_hits: List[str] = field(default_factory=list)
    email_hits: List[str] = field(default_factory=list)
    address_hits: List[str] = field(default_factory=list)
    whatsapp_link: bool = False
    booking_signals: List[str] = field(default_factory=list)
    faq_signals: List[str] = field(default_factory=list)
    has_faq_schema: bool = False
    has_local_business_schema: bool = False
    schema_entities: List[dict] = field(default_factory=list)
    area_mentions: List[str] = field(default_factory=list)

    @property
    def has_title(self) -> bool:
        return bool(self.title.strip())

    @property
    def has_meta_description(self) -> bool:
        return bool(self.meta_description.strip())

    @property
    def has_h1(self) -> bool:
        return len(self.h1) >= 1

    @property
    def primary_h1(self) -> str:
        return self.h1[0].strip() if self.h1 else ""


_PHONE_RE = re.compile(r"(?:\+91[\s-]?)?(?:\d[\s-]?){9,12}\d")
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_SOCIAL_HOSTS = {
    "instagram.com": "instagram",
    "facebook.com": "facebook",
    "youtube.com": "youtube",
    "tiktok.com": "tiktok",
    "linkedin.com": "linkedin",
    "pinterest.com": "pinterest",
    "x.com": "twitter",
    "twitter.com": "twitter",
}
_BOOKING_WORDS = (
    "book now", "book appointment", "book online", "appointment", "reserve",
    "schedule", "slot", "booking", "book ",
)
_FAQ_WORDS = ("faq", "frequently asked", "q:", "q&a", "questions")


def normalise_phone(raw: str) -> str:
    digits = re.sub(r"\D", "", raw)
    if len(digits) > 10 and digits.startswith("91"):
        digits = digits[2:]
    if len(digits) == 12 and digits.startswith("0"):
        digits = digits[1:]
    return digits[-10:] if len(digits) >= 10 else digits


def analyse_html(url: str, html: str, *, area: str = "", city: str = "") -> PageSignals:
    """Parse an HTML document into `PageSignals`."""
    p = _Extractor()
    try:
        p.feed(html)
        p.close()
    except Exception:
        pass

    s = PageSignals(url=url, fetched=True, status=200)
    s.title = " ".join(p.title.split())
    s.meta_description = p.meta.get("description", "").strip()
    s.meta_robots = p.robots_meta
    s.viewport = p.viewport
    s.canonical = p.canonical
    s.lang = p.lang
    s.h1 = [" ".join(h.split()) for h in p.h1 if h.strip()]
    s.h2 = [" ".join(h.split()) for h in p.h2 if h.strip()]
    s.h3 = [" ".join(h.split()) for h in p.h3 if h.strip()]
    s.text = " ".join(" ".join(p._text_buf).split())
    s.word_count = len(s.text.split())
    s.json_ld = p.json_ld

    def _walk(node) -> List[str]:
        out: List[str] = []
        if isinstance(node, dict):
            t = node.get("@type")
            if isinstance(t, str):
                out.append(t)
            elif isinstance(t, list):
                out.extend(x for x in t if isinstance(x, str))
            for v in node.values():
                out.extend(_walk(v))
        elif isinstance(node, list):
            for v in node:
                out.extend(_walk(v))
        return out

    types: List[str] = []
    for blk in p.json_ld:
        types.extend(_walk(blk))
    s.json_ld_types = sorted(set(types))
    s.has_faq_schema = any(t.lower() == "faqpage" for t in s.json_ld_types)
    s.has_local_business_schema = any(
        t.lower() in ("localbusiness", "hairdresser", "beautysalon", "salon", "healthandbeautybusiness")
        for t in s.json_ld_types
    )
    for blk in p.json_ld:
        if isinstance(blk, dict):
            s.schema_entities.append(blk)

    internal = external = 0
    base_host = (urlparse(url).hostname or "").lower()
    s.all_links = [(h, a) for h, a in p.links]
    for href, anchor in p.links:
        if not href or href.startswith(("javascript:", "mailto:", "tel:", "#")):
            continue
        absu = urljoin(url, href)
        host = (urlparse(absu).hostname or "").lower()
        if not host:
            continue
        if any(sh in host for sh in _SOCIAL_HOSTS):
            sh = next(sh for sh in _SOCIAL_HOSTS if sh in host)
            s.social_links[_SOCIAL_HOSTS[sh]] = absu
        if host == base_host or host.endswith("." + base_host):
            internal += 1
        else:
            external += 1
    s.links_internal, s.links_external = internal, external

    s.images_total = len(p.images)
    s.images_missing_alt = sum(1 for im in p.images if not im.get("alt", "").strip())
    s.has_https = url.startswith("https://")
    s.mixed_content = bool(re.search(r'(?:src|href)\s*=\s*["\']http://(?!localhost)', html))
    s.has_viewport = bool(s.viewport)
    s.stylesheets = len(p.stylesheets)
    s.scripts = len(p.scripts_external)
    s.iframes = [i for i in p.iframes if i]
    s.has_map_embed = any(
        "google.com/maps" in i or "maps.google" in i or "embed" in i and "map" in i
        for i in s.iframes
    ) or bool(re.search(r"google\.[a-z.]+/maps", html))
    s.has_form = p.has_form
    s.buttons = [b for b in p.buttons if b]

    s.phone_hits = sorted({m for m in _PHONE_RE.findall(s.text + " " + " ".join(
        a for a, _ in p.links if a.startswith(("tel:",))
    )) if len(re.sub(r"\D", "", m)) >= 10})
    s.email_hits = sorted(set(_EMAIL_RE.findall(html)))
    s.whatsapp_link = any("wa.me" in h or "whatsapp" in h.lower() for h, _ in p.links) or \
        "whatsapp" in html.lower()
    for href, anchor in p.links:
        if href.startswith("tel:") or "wa.me" in href:
            s.phone_hits = sorted(set(s.phone_hits) | {normalise_phone(href)})

    # address heuristic: look for street-ish tokens near pincode
    addr_candidates = re.findall(
        r"[A-Z][A-Za-z\s.,#/0-9-]{12,90}?\b\d{6}\b", s.text
    )
    s.address_hits = [a.strip() for a in addr_candidates][:3]

    lower = s.text.lower()
    s.booking_signals = [w for w in _BOOKING_WORDS if w in lower or any(w in b.lower() for b in s.buttons)]
    s.faq_signals = [w for w in _FAQ_WORDS if w in lower or w in s.title.lower()]

    if area:
        s.area_mentions = sorted({m for m in (area, city) if m and m.lower() in lower})
    elif city:
        s.area_mentions = sorted({m for m in (city,) if m and m.lower() in lower})

    return s


def extract_entity_from_jsonld(json_ld: List[dict]) -> Dict[str, object]:
    """Best-effort extraction of name/address/geo/phone from JSON-LD blocks."""
    out: Dict[str, object] = {}

    def walk(node) -> None:
        if isinstance(node, dict):
            t = node.get("@type", "")
            types = t if isinstance(t, list) else [t]
            if any(x in ("LocalBusiness", "Hairdresser", "BeautySalon", "Salon",
                         "HealthAndBeautyBusiness", "Organization") for x in types):
                out.setdefault("name", node.get("name"))
                if node.get("address"):
                    out.setdefault("address", node["address"])
                if node.get("telephone"):
                    out.setdefault("telephone", node["telephone"])
                if node.get("geo"):
                    out.setdefault("geo", node["geo"])
                if node.get("url"):
                    out.setdefault("url", node["url"])
                if node.get("priceRange"):
                    out.setdefault("priceRange", node["priceRange"])
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    for blk in json_ld:
        walk(blk)
    return out
