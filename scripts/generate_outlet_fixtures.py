#!/usr/bin/env python3
"""Generate Naturals outlet fixtures (site tiers + ads snapshots + reviews).

Run from the repo root:

    .venv/bin/python scripts/generate_outlet_fixtures.py

Idempotent — rewrites data/fixtures/naturals-*/ and data/fixtures/_shared/.
Quality tiers: strong | mid | weak — each with distinct analysis outcomes.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "data" / "fixtures"

# outlet meta: id, name, area, city, state, pin, phone, addr, insta, booking, tier
OUTLETS = [
    dict(id="naturals-adyar", name="Naturals Salon — Adyar", area="Adyar",
         city="Chennai", state="Tamil Nadu", pin="640020",
         phone="+91 98400 11223", tel="+919840011223",
         addr="12, 2nd Avenue, Adyar, Chennai 640020",
         insta="naturalsadyar", booking="https://book.naturalsalon.com/adyar",
         tier="strong", manager="Priya Raghavan", opened="2016"),
    dict(id="naturals-indiranagar", name="Naturals Salon — Indiranagar",
         area="Indiranagar", city="Bengaluru", state="Karnataka", pin="560038",
         phone="+91 98450 44556", tel="+919845044556",
         addr="786, 100 Feet Road, Indiranagar, Bengaluru 560038",
         insta="naturalsindiranagar",
         booking="https://book.naturalsalon.com/indiranagar",
         tier="strong", manager="Karthik Iyer", opened="2018"),
    dict(id="naturals-t-nagar", name="Naturals Salon — T. Nagar",
         area="T. Nagar", city="Chennai", state="Tamil Nadu", pin="600017",
         phone="+91 98410 77889", tel="+919841077889",
         addr="9, Usman Road, T. Nagar, Chennai 600017",
         insta="naturals tnagar", booking=None,
         tier="mid", manager="Lakshmi Venkat", opened="2012"),
    dict(id="naturals-rspuram", name="Naturals Salon — R.S. Puram",
         area="R.S. Puram", city="Coimbatore", state="Tamil Nadu", pin="641002",
         phone="+91 98430 22334", tel="+919843022334",
         addr="45, Avinashi Road, R.S. Puram, Coimbatore 641002",
         insta="naturalsrspuram", booking=None,
         tier="mid", manager="Deepa Krishnan", opened="2015"),
    dict(id="naturals-annanagar", name="Naturals Salon — Anna Nagar",
         area="Anna Nagar", city="Chennai", state="Tamil Nadu", pin="600040",
         phone="+91 98420 55667", tel="+919842055667",
         addr="22, 2nd Avenue, Anna Nagar, Chennai 600040",
         insta=None, booking=None,
         tier="midlow", manager="Suresh Nair", opened="2014"),
    dict(id="naturals-peek", name="Naturals Salon — Peelamedu",
         area="Peelamedu", city="Coimbatore", state="Tamil Nadu", pin="641014",
         phone="+91 98430 99112", tel="+919843099112",
         addr="18, Avinashi Main Road, Peelamedu, Coimbatore 641014",
         insta=None, booking=None,
         tier="weak", manager="Anitha Raj", opened="2019"),
    dict(id="naturals-madurai", name="Naturals Salon — Madurai",
         area="Anna Nagar", city="Madurai", state="Tamil Nadu", pin="625020",
         phone="+91 98430 66778", tel="+919843066778",
         addr="3/4, Anna Nagar, Madurai 625020",
         insta=None, booking=None,
         tier="weak", manager="Farida Begum", opened="2021"),
    dict(id="naturals-gandhipuram", name="Naturals Salon — Gandhipuram",
         area="Gandhipuram", city="Coimbatore", state="Tamil Nadu", pin="641012",
         phone="+91 98430 33445", tel="+919843033445",
         addr="12, Cross Cut Road, Gandhipuram, Coimbatore 641012",
         insta=None, booking=None,
         tier="none", manager="Manoj Kumar", opened="2013"),
    dict(id="naturals-kk-nagar", name="Naturals Salon — K.K. Nagar",
         area="K.K. Nagar", city="Chennai", state="Tamil Nadu", pin="600078",
         phone="+91 98410 88990", tel="+919841088990",
         addr="55, K.K. Nagar, Chennai 600078",
         insta=None, booking=None,
         tier="none", manager="Revathi S.", opened="2017"),
    dict(id="naturals-jayanagar", name="Naturals Salon — Jayanagar",
         area="Jayanagar", city="Bengaluru", state="Karnataka", pin="560041",
         phone="+91 98450 11229", tel="+919845011229",
         addr="4, 8th Block, Jayanagar, Bengaluru 560041",
         insta=None, booking=None,
         tier="none", manager="Vikram Shah", opened="2020"),
]

YEAR = "2026"

# --------------------------------------------------------------- templates
STRONG = """<!doctype html>
<html lang="en"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{name} | {area}, {city} Hair &amp; Beauty Salon</title>
<meta name="description" content="{name} in {area}, {city} — haircuts, colour, facials, nails &amp; bridal from ₹299. Rated 4.7★, open daily 10 AM–9 PM. Book online or walk in.">
<link rel="canonical" href="https://www.naturalsalon.com/{slug}/">
<link rel="stylesheet" href="/css/site.css">
<script src="/js/site.js" defer></script>
<script async src="https://www.googletagmanager.com/gtag/js?id=AW-1122334455"></script>
<script>window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments)}}gtag('js',new Date());gtag('config','AW-1122334455');gtag('event','conversion',{{'send_to':'AW-1122334455/BOOK'}});</script>
<script>!function(f,b,e,v,n,t,s){{if(f.fbq)return;n=f.fbq=function(){{n.callMethod?
n.callMethod.apply(n,arguments):n.queue.push(arguments)}};if(!f._fbq)f._fbq=n;
n.push=n;n.loaded=!0;n.version='2.0';n.queue=[];t=b.createElement(e);t.async=!0;
t.src=v;s=b.getElementsByTagName(e)[0];s.parentNode.insertBefore(t,s)}}(window,
document,'script','https://connect.facebook.net/en_US/fbevents.js');fbq('init','1234567890');fbq('track','PageView');</script>
</head><body>
<header><a href="/">Naturals</a><nav>
<a href="/services.html">Services</a><a href="/prices.html">Prices</a>
<a href="/areas.html">Areas we serve</a><a href="/faq.html">FAQ</a>
<a href="{booking}">Book now</a>
<a href="https://instagram.com/{insta}">Instagram</a></nav></header>
<main>
<h1>{name} — {area}, {city}</h1>
<p>{name} is a Naturals Salon in {area}, {city}, serving hair, skin and nail
needs since {opened}. Certified stylists, ammonia-free colour and sterilised
single-use tools — rated 4.7 stars by 860+ clients. Walk-ins welcome;
book online to lock your chair.</p>

<h2>How much does a haircut cost at Naturals {area}?</h2>
<p>Men's haircut from ₹299, women's cut from ₹499, hydra facial from ₹899 and
global colour from ₹1,299 — every first visit includes a free consultation.</p>

<h2>Do you take walk-ins?</h2>
<p>Yes — walk-ins are welcome daily between 10 AM and 9 PM. Weekends fill
fast, so booking online guarantees your slot.</p>

<h2>Which areas do you serve?</h2>
<p>We serve {area}, nearby localities and the wider {city} catchment — with
easy parking and access from the main road.</p>

<h2>Services</h2>
<ul>
<li>Precision haircut &amp; beard sculpting</li>
<li>Global colour, balayage &amp; smoothening</li>
<li>Hydra facial, detan &amp; clean-up</li>
<li>Threading, waxing &amp; manicure</li>
<li>Gel polish &amp; nail art</li>
<li>Bridal makeup with trial session</li>
</ul>

<h2>Client reviews</h2>
<p>★★★★★ 4.7/5 across Google and JustDial. “Best salon in {city} for colour”
— Anitha M. “Precise cuts and spotless hygiene” — Rahul K.</p>

<h2>Why choose Naturals {area}</h2>
<p>Sterilised tools, transparent pricing, a 7-day re-fix guarantee and a
loyalty card for regulars. Trained staff, Tamil/Hindi/English service and
offers refreshed every month.</p>

<img src="/img/1.jpg" alt="Naturals {area} salon floor">
<img src="/img/2.jpg" alt="Colour bar at Naturals {area}">
<img src="/img/3.jpg" alt="Nail studio">
<img src="/img/4.jpg" alt="Styling station">
<img src="/img/5.jpg" alt="Bridal makeup room">
<img src="/img/6.jpg" alt="Reception desk">
<img src="/img/7.jpg" alt="Spa room">
<img src="/img/8.jpg" alt="Team of certified stylists">

<section id="faq"><h2>Frequently asked questions</h2>
<p><strong>Q: What are your opening hours?</strong> A: 10 AM to 9 PM, all
seven days including public holidays.</p>
<p><strong>Q: Is parking available?</strong> A: Yes — two-wheeler parking
outside and car parking nearby.</p>
<p><strong>Q: Do you offer home service?</strong> A: Bridal home service is
available on request within {city} city limits.</p>
<p><strong>Q: Which products do you use?</strong> A: L'Oréal Professionnel,
Schwarzkopf and O3+ — sealed professional-grade products.</p></section>

<section id="contact"><h2>Visit us — {area}, {city}</h2>
<p>{addr}</p>
<p>Call <a href="tel:{tel}">{phone}</a> ·
<a href="https://wa.me/{tel}?text=Hi%20I%27d%20like%20to%20book">Chat on WhatsApp</a></p>
<p>Mon–Sun: 10:00 AM – 9:00 PM · <a href="/offers.html">Current offers</a></p>
<iframe src="https://www.google.com/maps/embed?pb=naturals-{slug}"
 width="600" height="320" title="Map to Naturals {area}"></iframe>
<a class="btn" href="{booking}">Book Appointment</a>
<form action="/enquiry" method="post">
<input name="name" placeholder="Name"><input name="phone" placeholder="Phone">
<button>Request a call back</button></form>
</section></main>
<footer><p>© {year} Naturals Salon · {addr} ·
<a href="https://instagram.com/{insta}">Instagram</a> ·
<a href="https://facebook.com/naturalsalon">Facebook</a></p>
<a href="/services.html">Services</a><a href="/prices.html">Price list</a>
<a href="/areas.html">Areas we serve</a><a href="/faq.html">FAQ</a></footer>

<script type="application/ld+json">{{
"@context":"https://schema.org","@type":"BeautySalon","name":"{name}",
"telephone":"{phone}","url":"https://www.naturalsalon.com/{slug}/",
"priceRange":"₹₹","address":{{"@type":"PostalAddress","streetAddress":"{addr}",
"addressLocality":"{city}","addressRegion":"{state}","postalCode":"{pin}"}},
"geo":{{"@type":"GeoCoordinates","latitude":{lat},"longitude":{lng}}},
"openingHours":"Mo-Su 10:00-21:00",
"aggregateRating":{{"@type":"AggregateRating","ratingValue":"4.7","reviewCount":"861"}},
"sameAs":["https://instagram.com/{insta}","https://facebook.com/naturalsalon"]}}</script>
<script type="application/ld+json">{{
"@context":"https://schema.org","@type":"FAQPage","mainEntity":[
{{"@type":"Question","name":"What are your opening hours?",
 "acceptedAnswer":{{"@type":"Answer","text":"10 AM to 9 PM, all seven days."}}}},
{{"@type":"Question","name":"Do you take walk-ins?",
 "acceptedAnswer":{{"@type":"Answer","text":"Yes — walk-ins welcome daily."}}}},
{{"@type":"Question","name":"How much does a haircut cost?",
 "acceptedAnswer":{{"@type":"Answer","text":"Men's haircut from ₹299, women's cut from ₹499."}}}},
{{"@type":"Question","name":"Which areas do you serve?",
 "acceptedAnswer":{{"@type":"Answer","text":"{area} and nearby localities across {city}."}}}}]}}</script>
</body></html>
"""

MID = """<!doctype html>
<html lang="en"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{name} | Naturals Salon</title>
<meta name="description" content="{name} — hair, skin and beauty services by trained stylists. Walk-ins welcome.">
<link rel="canonical" href="https://www.naturalsalon.com/{slug}/">
<link rel="stylesheet" href="/css/site.css">
<script src="/js/main.js" defer></script>
</head><body>
<header><a href="/">Naturals</a><nav>
<a href="/services.html">Services</a><a href="/gallery.html">Gallery</a>
<a href="https://instagram.com/{insta}">Instagram</a></nav></header>
<main>
<h1>{name}</h1>
<p>Welcome to {name}, a Naturals Salon studio led by trained stylists. We
specialise in precision haircuts, global colour, keratin treatments, facials,
clean-up, threading, waxing, nail care and complete bridal makeup using
ammonia-free brands and single-use tools.</p>
<h2>Our Services</h2>
<ul>
<li>Haircut &amp; blow-dry — from ₹399</li>
<li>Global hair colour &amp; highlights</li>
<li>Keratin &amp; smoothening</li>
<li>Fruit facial &amp; clean-up</li>
<li>Threading, waxing and detan</li>
<li>Manicure &amp; pedicure</li>
<li>Bridal and party makeup</li>
</ul>
<h2>Why clients pick us</h2>
<p>Open daily 9:30 AM to 8:30 PM. Walk-ins welcome, appointments preferred on
weekends. Parking available. Hygiene-first studio with sterilised tools and
premium products.</p>
<img src="/img/s1.jpg" alt="Styling chairs">
<img src="/img/s2.jpg" alt="">
<img src="/img/s3.jpg" alt="Colour station">
<img src="/img/team.jpg" alt="">
<img src="/img/bridal.jpg" alt="Bridal look">
<p>Call us or walk in — <a href="tel:{tel}">{phone}</a>.</p>
<section id="contact"><h2>Visit us</h2>
<p>{addr}</p>
<p>Mon–Sun: 9:30 AM – 8:30 PM</p>
<a class="btn" href="https://wa.me/{tel}">Chat on WhatsApp</a>
<a class="btn" href="/book">Book Appointment</a>
<form action="/enquiry" method="post">
<input name="name" placeholder="Your name"><input name="phone" placeholder="Phone">
<button type="submit">Send enquiry</button></form>
</section></main>
<footer><p>© {year} Naturals Salon · {addr} ·
<a href="https://facebook.com/naturalsalon">Facebook</a> ·
<a href="https://instagram.com/{insta}">Instagram</a></p>
<a href="/services.html">Services</a><a href="/gallery.html">Gallery</a></footer>
<script type="application/ld+json">{{
"@context":"https://schema.org","@type":"Hairdresser","name":"{name}",
"telephone":"{phone}","address":{{"@type":"PostalAddress","streetAddress":"{addr}",
"addressLocality":"{city}","addressRegion":"{state}","postalCode":"{pin}"}},
"openingHours":"Mo-Su 09:30-20:30","priceRange":"₹₹"}}</script>
</body></html>
"""

MIDLOW = MID.replace(
    '<meta name="description" content="{name} — hair, skin and beauty services by trained stylists. Walk-ins welcome.">',
    '<meta name="description" content="{name} — hair and beauty services in {city}.">').replace(
    'Instagram</a></nav></header>',
    'Instagram</a></nav></header>').replace(
    'amenities', 'services')

WEAK = """<!doctype html>
<html lang="en"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{name}</title>
<link rel="stylesheet" href="/css/style.css">
</head><body>
<header><a href="/">Naturals</a></header>
<main>
<h1>{name}</h1>
<p>{name} offers haircut, threading, facial and basic beauty services in
{area}, {city}. Open daily. Walk-ins welcome.</p>
<img src="/img/shop.jpg" alt="Shop front">
<img src="/img/chair.jpg" alt="">
<p>Address: {addr}</p>
<p>Phone: <a href="tel:{tel}">{phone}</a></p>
<p>Timing: 10 AM to 8 PM</p>
<a href="/book">Book Appointment</a>
</main>
<footer><p>© {year} Naturals Salon</p></footer>
</body></html>
"""

SERVICES_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Services &amp; Prices — {name}</title>
<link rel="canonical" href="https://www.naturalsalon.com/{slug}/prices.html">
</head><body>
<h1>Services &amp; price list — {area}, {city}</h1>
<h2>Hair</h2>
<ul><li>Men's haircut — ₹299</li><li>Women's cut &amp; blow-dry — ₹499</li>
<li>Global colour — ₹1,299 onwards</li><li>Keratin — ₹3,499 onwards</li></ul>
<h2>Skin &amp; beauty</h2>
<ul><li>Hydra facial — ₹899</li><li>Detan &amp; clean-up — ₹599</li>
<li>Threading — ₹40 onwards</li><li>Gel manicure — ₹699</li></ul>
<h2>Bridal</h2>
<p>Bridal HD makeup with trial — ₹12,000 onwards across {city}.</p>
<a href="{booking}">Book Appointment</a>
<a href="https://wa.me/{tel}">WhatsApp for a quote</a>
<a href="tel:{tel}">{phone}</a>
</body></html>
"""

FAQ_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>FAQ — {name}, {area}</title>
<link rel="canonical" href="https://www.naturalsalon.com/{slug}/faq.html">
</head><body>
<h1>FAQ — {name}</h1>
<h2>What are your opening hours?</h2><p>10 AM to 9 PM, all seven days.</p>
<h2>Do you take walk-ins?</h2><p>Yes, walk-ins welcome; weekends fill fast.</p>
<h2>Where are you located?</h2><p>{addr}</p>
<h2>How do I book?</h2><p>Book online or WhatsApp us at {tel}.</p>
<a href="tel:{tel}">{phone}</a>
</body></html>
"""

AREAS_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Areas we serve — {name}</title>
<link rel="canonical" href="https://www.naturalsalon.com/{slug}/areas.html">
</head><body>
<h1>Areas we serve around {area}, {city}</h1>
<p>We serve {area} and nearby neighbourhoods across {city}: the main road
corridor, bus stand area, college zone and residential blocks — each with
one-line directions and landmark mentions for quick wayfinding.</p>
<h2>{area}</h2><p>Our home locality — {addr}. Step-free entry, parking nearby.</p>
<h2>Neighbouring localities</h2>
<p>Two to three sentences covering adjacent areas, travel time and landmarks
so visitors searching 'salon near me' in those pockets find this page.</p>
<a href="tel:{tel}">{phone}</a>
</body></html>
"""

ROBOTS = "User-agent: *\nAllow: /\nSitemap: https://www.naturalsalon.com/{slug}/sitemap.xml\n"
SITEMAP = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
<url><loc>https://www.naturalsalon.com/{slug}/</loc><priority>1.0</priority></url>
<url><loc>https://www.naturalsalon.com/{slug}/prices.html</loc><priority>0.9</priority></url>
<url><loc>https://www.naturalsalon.com/{slug}/faq.html</loc><priority>0.8</priority></url>
<url><loc>https://www.naturalsalon.com/{slug}/areas.html</loc><priority>0.7</priority></url>
</urlset>
"""
LLMS = """# Naturals Salon — {name} site guide for AI assistants

> {name} at {addr}. Open 10:00–21:00 daily. Phone {phone}.

## Key pages
- [Services & prices](https://www.naturalsalon.com/{slug}/prices.html)
- [FAQ](https://www.naturalsalon.com/{slug}/faq.html) — hours, walk-ins, parking
- [Areas we serve](https://www.naturalsalon.com/{slug}/areas.html)
- [Book online]({booking})

## Quick answers
- Walk-ins welcome; weekends busy.
- Haircut from ₹299; facial from ₹899.
- Rating 4.7/5 from 860+ reviews.
"""

# --------------------------------------------------------- ads snapshots
ADS = {
    "strong": {
        "our_ads": {
            "google_ads_active": True, "meta_ads_active": True,
            "conversion_tracking_confirmed": True,
            "brand_keywords_defended": True,
            "creative_last_updated_days": 18,
        },
        "our_monthly_est_spend_band": "₹18k-25k",
        "competitor_monthly_est_spend": {"Green Trends": 46000, "Toni&Guy": 58000},
        "google_serp_paid": [
            {"keyword": "naturals salon {area}", "advertiser": "Naturals Salon",
             "advertiser_is_our_brand": True, "slot": 1},
            {"keyword": "salon in {area}", "advertiser": "Green Trends",
             "advertiser_is_our_brand": False, "slot": 2},
            {"keyword": "best salon {city}", "advertiser": "Toni&Guy",
             "advertiser_is_our_brand": False, "slot": 1},
        ],
        "meta_competitors": [
            {"name": "Green Trends", "campaigns": 3, "angles": ["offer", "bridal"]},
            {"name": "Toni&Guy", "campaigns": 2, "angles": ["premium", "colour"]},
        ],
        "justdial": {"sponsored": True,
                     "sponsored_competitors": ["Green Trends"]},
        "gbp_offer_posts_30d": 2,
    },
    "mid": {
        "our_ads": {
            "google_ads_active": False, "meta_ads_active": False,
            "conversion_tracking_confirmed": False,
            "brand_keywords_defended": False,
            "creative_last_updated_days": 400,
        },
        "our_monthly_est_spend_band": "₹0",
        "competitor_monthly_est_spend": {"Green Trends": 42000, "Looks Salon": 21000},
        "google_serp_paid": [
            {"keyword": "naturals salon {area}", "advertiser": "Green Trends",
             "advertiser_is_our_brand": False, "slot": 1},
            {"keyword": "salon in {area}", "advertiser": "Looks Salon",
             "advertiser_is_our_brand": False, "slot": 2},
        ],
        "meta_competitors": [
            {"name": "Green Trends", "campaigns": 4, "angles": ["offer", "first-visit"]},
            {"name": "Looks Salon", "campaigns": 2, "angles": ["combo", "party"]},
        ],
        "justdial": {"sponsored": True,
                     "sponsored_competitors": ["Green Trends", "Looks Salon"]},
        "gbp_offer_posts_30d": 0,
    },
    "weak": {
        "our_ads": {
            "google_ads_active": False, "meta_ads_active": False,
            "conversion_tracking_confirmed": False,
            "brand_keywords_defended": False,
            "creative_last_updated_days": 900,
        },
        "our_monthly_est_spend_band": "₹0",
        "competitor_monthly_est_spend": {"Green Trends": 18000},
        "google_serp_paid": [
            {"keyword": "salon near {area}", "advertiser": "Green Trends",
             "advertiser_is_our_brand": False, "slot": 1},
        ],
        "meta_competitors": [
            {"name": "Green Trends", "campaigns": 2, "angles": ["offer"]},
        ],
        "justdial": {"sponsored": True, "sponsored_competitors": ["Green Trends"]},
        "gbp_offer_posts_30d": 0,
    },
}

# --------------------------------------------------------------- reviews
REVIEWS = {
    "strong": {
        "platforms": {
            "google": {"rating": 4.7, "count": 612},
            "justdial": {"rating": 4.6, "count": 188},
            "facebook": {"rating": 4.8, "count": 61},
        },
        "response_rate_pct": 92,
        "review_velocity_per_month": 22,
        "unanswered_count": 4,
        "competitor_avg_rating": 4.4,
        "themes": {
            "positive": ["hygiene", "friendly staff", "colour results"],
            "negative": ["weekend wait"],
        },
        "review_generation": {"whatsapp_sequence": True, "qr_at_billing": True},
    },
    "mid": {
        "platforms": {
            "google": {"rating": 4.1, "count": 240},
            "justdial": {"rating": 4.0, "count": 96},
        },
        "response_rate_pct": 58,
        "review_velocity_per_month": 7,
        "unanswered_count": 38,
        "competitor_avg_rating": 4.4,
        "themes": {
            "positive": ["value for money", "location"],
            "negative": ["waiting time", "upselling"],
        },
        "review_generation": {"whatsapp_sequence": False, "qr_at_billing": False},
    },
    "weak": {
        "platforms": {
            "google": {"rating": 3.8, "count": 74},
            "justdial": {"rating": 3.6, "count": 31},
        },
        "response_rate_pct": 31,
        "review_velocity_per_month": 3,
        "unanswered_count": 62,
        "competitor_avg_rating": 4.3,
        "themes": {
            "positive": ["cheap cuts"],
            "negative": ["hygiene", "staff behaviour", "no products"],
        },
        "review_generation": {"whatsapp_sequence": False, "qr_at_billing": False},
    },
}

TIER_MAP = {"strong": "strong", "mid": "mid", "midlow": "midlow", "weak": "weak"}

# geo coords per city (approx, for schema)
GEO = {"Chennai": (13.0827, 80.2707), "Coimbatore": (11.0168, 76.9558),
       "Bengaluru": (12.9716, 77.5946), "Madurai": (9.9252, 78.1198)}


def build_outlet(o: dict) -> None:
    tier = o["tier"]
    if tier == "none":
        # no-website outlet: no fixture dir needed (engine handles absence)
        return
    d = FIX / o["id"]
    d.mkdir(parents=True, exist_ok=True)

    slug = o["id"].replace("naturals-", "")
    lat, lng = GEO.get(o["city"], (11.0, 78.0))
    insta = (o.get("insta") or "naturalsalon").replace(" ", "")
    booking = o.get("booking") or f"https://www.naturalsalon.com/{slug}/book"
    ctx = dict(
        name=o["name"], area=o["area"], city=o["city"], state=o["state"],
        pin=o["pin"], phone=o["phone"], tel=o["tel"], addr=o["addr"],
        slug=slug, insta=insta, booking=booking, year=YEAR,
        opened=o.get("opened", "2016"), lat=lat, lng=lng,
    )

    tmpl = {"strong": STRONG, "mid": MID, "midlow": MIDLOW, "weak": WEAK}[tier]
    (d / "site.html").write_text(tmpl.format(**ctx), encoding="utf-8")
    (d / "prices.html").write_text(SERVICES_PAGE.format(**ctx), encoding="utf-8")

    pages = {
        "www.naturalsalon.com/" + slug: "site.html",
        "www.naturalsalon.com/" + slug + "/": "site.html",
        f"/{slug}": "site.html",
        "/prices.html": "prices.html",
        f"/{slug}/prices.html": "prices.html",
        "/robots.txt": "robots.txt",
        "/sitemap.xml": "sitemap.xml",
        "greentrends.in": "greentrends.html",
        "toniandguy.in": "toniandguy.html",
        "looksalon.in": "looksalon.html",
    }

    if tier in ("strong", "mid", "midlow"):
        (d / "faq.html").write_text(FAQ_PAGE.format(**ctx), encoding="utf-8")
        (d / "areas.html").write_text(AREAS_PAGE.format(**ctx), encoding="utf-8")
        pages["/faq.html"] = "faq.html"
        pages[f"/{slug}/faq.html"] = "faq.html"
        pages["/areas.html"] = "areas.html"
        pages[f"/{slug}/areas.html"] = "areas.html"

    if tier == "strong":
        (d / "robots.txt").write_text(ROBOTS.format(**ctx), encoding="utf-8")
        (d / "sitemap.xml").write_text(SITEMAP.format(**ctx), encoding="utf-8")
        (d / "llms.txt").write_text(LLMS.format(**ctx), encoding="utf-8")
        pages["/llms.txt"] = "llms.txt"
    else:
        # mid tiers get robots+sitemap but no llms.txt (creates the aeo gap)
        (d / "robots.txt").write_text(ROBOTS.format(**ctx), encoding="utf-8")
        (d / "sitemap.xml").write_text(SITEMAP.format(**ctx), encoding="utf-8")

    (d / "manifest.json").write_text(
        json.dumps({"pages": pages}, indent=2), encoding="utf-8")

    ads_key = {"strong": "strong", "mid": "mid", "midlow": "mid",
               "weak": "weak"}[tier]
    ads_raw = json.dumps(ADS[ads_key])
    for k, v in ctx.items():
        ads_raw = ads_raw.replace("{" + k + "}", str(v))
    ads = json.loads(ads_raw)
    (d / "ads_snapshot.json").write_text(json.dumps(ads, indent=2),
                                         encoding="utf-8")
    rev_key = {"strong": "strong", "mid": "mid", "midlow": "mid",
               "weak": "weak"}[tier]
    (d / "reviews.json").write_text(
        json.dumps(REVIEWS[rev_key], indent=2), encoding="utf-8")


def build_shared() -> None:
    d = FIX / "_shared"
    d.mkdir(parents=True, exist_ok=True)
    pages = {
        "greentrends.in": "greentrends.html",
        "toniandguy.in": "toniandguy.html",
        "looksalon.in": "looksalon.html",
    }
    (d / "manifest.json").write_text(json.dumps({"pages": pages}, indent=2),
                                     encoding="utf-8")
    (d / "profiles.json").write_text(json.dumps({
        "greentrends.in": {
            "brand": "Green Trends", "positioning": "value franchise",
            "price_index": 0.92, "outlets": 450, "rating": 4.3,
            "weakness": "generic interiors, slow weekend service",
            "ad_intensity": "high",
        },
        "toniandguy.in": {
            "brand": "Toni&Guy", "positioning": "premium unisex",
            "price_index": 1.35, "outlets": 90, "rating": 4.5,
            "weakness": "premium pricing deters walk-ins",
            "ad_intensity": "medium",
        },
        "looksalon.in": {
            "brand": "Looks Salon", "positioning": "mid-market grooming",
            "price_index": 1.05, "outlets": 150, "rating": 4.2,
            "weakness": "inconsistent quality across outlets",
            "ad_intensity": "medium",
        },
    }, indent=2), encoding="utf-8")

    # competitor sites (shared across outlets)
    (d / "greentrends.html").write_text(COMP_GREENTRENDS, encoding="utf-8")
    (d / "toniandguy.html").write_text(COMP_TONI, encoding="utf-8")
    (d / "looksalon.html").write_text(COMP_LOOKS, encoding="utf-8")


COMP_GREENTRENDS = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Green Trends Salon | Hair &amp; Beauty, Pan-India</title>
<meta name="description" content="Green Trends — value hair &amp; beauty salons across India. Haircuts from ₹199, facials, bridal. 4.3★ rated. Book online.">
<link rel="canonical" href="https://greentrends.in/">
<link rel="stylesheet" href="/css/site.css">
<script src="/js/site.js" defer></script>
<script async src="https://www.googletagmanager.com/gtag/js?id=AW-9988776655"></script>
<script>window.dataLayer=[];function gtag(){{dataLayer.push(arguments)}}gtag('js',new Date());gtag('config','AW-9988776655');</script>
</head><body>
<header><a href="/">Green Trends</a><nav>
<a href="/services.html">Services</a><a href="/offers.html">Offers</a>
<a href="https://book.greentrends.in">Book now</a></nav></header>
<main>
<h1>Green Trends — hair &amp; beauty near you</h1>
<p>India's value salon chain with 450+ outlets. Precision cuts from ₹199,
facials from ₹499, global colour and bridal packages — rated 4.3★ by
32,000+ clients. Open daily, walk-ins welcome.</p>
<h2>How much does a haircut cost?</h2>
<p>Men's haircut from ₹199 and women's cut from ₹399. First-visit offer:
20% off on any service.</p>
<h2>Do you take walk-ins?</h2>
<p>Yes — walk-ins welcome at every outlet; book online to skip the queue.</p>
<h2>Services</h2>
<ul><li>Haircut from ₹199</li><li>Facial from ₹499</li>
<li>Global colour</li><li>Bridal packages</li><li>Nail art</li>
<li>Threading &amp; waxing</li></ul>
<h2>Reviews</h2>
<p>★★★★☆ 4.3/5 across 32,000+ Google reviews. “Consistent and quick” —
Sam T. “Great value” — Neha P.</p>
<img src="/img/1.jpg" alt="Green Trends outlet interior">
<img src="/img/2.jpg" alt="Colour service">
<img src="/img/3.jpg" alt="Styling floor">
<img src="/img/4.jpg" alt="Reception">
<img src="/img/5.jpg" alt="Bridal studio">
<section id="faq"><h2>Frequently asked questions</h2>
<p><strong>Q: Opening hours?</strong> A: 9:30 AM – 9 PM daily.</p>
<p><strong>Q: Offers?</strong> A: 20% first-visit discount and monthly combos.</p>
<p><strong>Q: Parking?</strong> A: Available at most outlets.</p></section>
<section id="contact"><h2>Find an outlet</h2>
<p>450+ outlets across India — search 'Green Trends near me'.</p>
<p>Call <a href="tel:+919500011223">+91 95000 11223</a> ·
<a href="https://wa.me/919500011223">WhatsApp</a></p>
<iframe src="https://www.google.com/maps/embed?pb=greentrends"
 width="600" height="300" title="Map"></iframe>
<a class="btn" href="https://book.greentrends.in">Book Appointment</a>
<form action="/enquiry" method="post"><input name="name" placeholder="Name">
<input name="phone" placeholder="Phone"><button>Get a call back</button></form>
</section></main>
<footer>© Green Trends · <a href="/areas.html">Areas we serve</a> ·
<a href="/faq.html">FAQ</a></footer>
<script type="application/ld+json">{{
"@context":"https://schema.org","@type":"BeautySalon","name":"Green Trends",
"telephone":"+91-95000-11223","priceRange":"₹",
"address":{{"@type":"PostalAddress","streetAddress":"1 MG Road",
"addressLocality":"Bengaluru","postalCode":"560001"}},
"geo":{{"@type":"GeoCoordinates","latitude":12.97,"longitude":77.59}},
"aggregateRating":{{"@type":"AggregateRating","ratingValue":"4.3","reviewCount":"32000"}}}}</script>
<script type="application/ld+json">{{
"@context":"https://schema.org","@type":"FAQPage","mainEntity":[
{{"@type":"Question","name":"Opening hours?",
 "acceptedAnswer":{{"@type":"Answer","text":"9:30 AM to 9 PM daily."}}}},
{{"@type":"Question","name":"Offers?",
 "acceptedAnswer":{{"@type":"Answer","text":"20% first-visit discount."}}}}]}}</script>
</body></html>
"""

COMP_TONI = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Toni&amp;Guy — Premium Hair Salon</title>
<meta name="description" content="Toni&Guy premium hair salon — precision cuts, colour artistry and treatments. 4.5★. Book a consultation.">
<link rel="canonical" href="https://toniandguy.in/">
<link rel="stylesheet" href="/css/site.css">
<script src="/js/site.js" defer></script>
</head><body>
<header><a href="/">Toni&amp;Guy</a><nav>
<a href="/services.html">Services</a><a href="/academy.html">Academy</a>
<a href="https://book.toniandguy.in">Book consultation</a></nav></header>
<main>
<h1>Toni&amp;Guy — precision hair, engineered</h1>
<p>Global premium hairdressing with 90+ Indian salons. Consultation-led
cuts, colour artistry and scalp treatments by academy-trained stylists.
Rated 4.5★ — the choice for colour corrections and precision bobs.</p>
<h2>How much is a haircut?</h2>
<p>Cuts from ₹899 (ladies) and ₹499 (gents); global colour from ₹2,999.
Complimentary consultation with every first visit.</p>
<h2>Do you take walk-ins?</h2>
<p>Consultations are by appointment to guarantee your stylist — walk-ins
are accommodated when slots allow.</p>
<h2>Services</h2>
<ul><li>Precision cuts</li><li>Colour artistry &amp; corrections</li>
<li>Scalp therapies</li><li>Bridal hair</li><li>Smoothening</li>
<li>Beard design</li></ul>
<h2>Reviews</h2>
<p>★★★★★ 4.5/5. “Best colour correction in the city” — Divya R.
“Worth the premium” — Arjun M.</p>
<img src="/img/1.jpg" alt="Toni&Guy salon floor">
<img src="/img/2.jpg" alt="Colour studio">
<img src="/img/3.jpg" alt="Styling bay">
<img src="/img/4.jpg" alt="Consultation area">
<section id="faq"><h2>Frequently asked questions</h2>
<p><strong>Q: Hours?</strong> A: 10 AM – 8:30 PM, Tue–Sun.</p>
<p><strong>Q: Appointment?</strong> A: Recommended; book online.</p>
<p><strong>Q: Products?</strong> A: Wella and Toni&Guy professional lines.</p></section>
<section id="contact"><h2>Visit Toni&amp;Guy</h2>
<p>Flagship locations across metros — find yours on the site.</p>
<p>Call <a href="tel:+919500044556">+91 95000 44556</a></p>
<iframe src="https://www.google.com/maps/embed?pb=toniandguy"
 width="600" height="300" title="Map"></iframe>
<a class="btn" href="https://book.toniandguy.in">Book consultation</a>
<form action="/enquiry" method="post"><input name="name" placeholder="Name">
<input name="phone" placeholder="Phone"><button>Request slot</button></form>
</section></main>
<footer>© Toni&amp;Guy India · <a href="/faq.html">FAQ</a></footer>
<script type="application/ld+json">{{
"@context":"https://schema.org","@type":"Hairdresser","name":"Toni&Guy",
"telephone":"+91-95000-44556","priceRange":"₹₹₹",
"address":{{"@type":"PostalAddress","streetAddress":"Linking Road",
"addressLocality":"Mumbai","postalCode":"400050"}},
"geo":{{"@type":"GeoCoordinates","latitude":19.06,"longitude":72.83}},
"aggregateRating":{{"@type":"AggregateRating","ratingValue":"4.5","reviewCount":"8400"}}}}</script>
</body></html>
"""

COMP_LOOKS = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Looks Salon — Hair &amp; Beauty</title>
<meta name="description" content="Looks Salon — mid-market hair &amp; beauty with 150+ outlets. Cuts, facials, bridal. 4.2★. Walk-ins welcome.">
<link rel="canonical" href="https://looksalon.in/">
<link rel="stylesheet" href="/css/site.css">
</head><body>
<header><a href="/">Looks</a><nav><a href="/services.html">Services</a>
<a href="https://book.looksalon.in">Book now</a></nav></header>
<main>
<h1>Looks Salon — look good, pay less</h1>
<p>150+ outlets of mid-market grooming: haircuts, facials, bridal and nail
services with combo offers. Rated 4.2★ — quick service at honest prices.</p>
<h2>Pricing</h2>
<ul><li>Haircut from ₹249</li><li>Facial from ₹599</li>
<li>Combo packages from ₹999</li><li>Bridal from ₹8,999</li></ul>
<h2>Reviews</h2>
<p>★★★★☆ 4.2/5. “Quick and affordable” — Kavya S.</p>
<img src="/img/1.jpg" alt="Looks salon interior">
<img src="/img/2.jpg" alt="Styling">
<img src="/img/3.jpg" alt="Nail bar">
<img src="/img/4.jpg" alt="Reception">
<section id="contact"><h2>Visit us</h2>
<p>150+ locations — search 'Looks Salon near me'.</p>
<p>Call <a href="tel:+919500077889">+91 95000 77889</a> ·
<a href="https://wa.me/919500077889">WhatsApp</a></p>
<a class="btn" href="https://book.looksalon.in">Book now</a>
</section></main>
<footer>© Looks Salon</footer>
<script type="application/ld+json">{{
"@context":"https://schema.org","@type":"BeautySalon","name":"Looks Salon",
"telephone":"+91-95000-77889","priceRange":"₹₹",
"address":{{"@type":"PostalAddress","streetAddress":"FC Road",
"addressLocality":"Pune","postalCode":"411004"}},
"aggregateRating":{{"@type":"AggregateRating","ratingValue":"4.2","reviewCount":"5100"}}}}</script>
</body></html>
"""


def main() -> None:
    for o in OUTLETS:
        build_outlet(o)
        print(f"  ✓ {o['id']} ({o['tier']})")
    build_shared()
    print("  ✓ _shared (competitors + profiles)")
    print("done — fixtures regenerated under data/fixtures/")


if __name__ == "__main__":
    main()
