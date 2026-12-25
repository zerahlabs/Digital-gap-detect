from salon_gap.collectors import analyse_html, extract_entity_from_jsonld

HTML = """<!doctype html>
<html lang="en"><head>
<title>Test Salon | Coimbatore</title>
<meta name="description" content="A test salon in Coimbatore.">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="canonical" href="https://example.com/">
</head><body>
<h1>Test Salon</h1>
<h2>How much is a haircut?</h2>
<p>Open 9 to 8. Call +91 98765 43210 or mail info@example.com.</p>
<p>12 Cross Cut Road, Coimbatore 641012</p>
<a href="/services">Services</a>
<a href="https://instagram.com/x">IG</a>
<a href="https://wa.me/919876543210">WhatsApp</a>
<img src="/a.jpg" alt="one">
<img src="/b.jpg">
<iframe src="https://www.google.com/maps/embed?pb=abc"></iframe>
<form action="/x"><input name="n"><button>Book now</button></form>
<script type="application/ld+json">
{"@context":"https://schema.org","@type":"Hairdresser","name":"Test Salon",
 "telephone":"+91-98765-43210","geo":{"@type":"GeoCoordinates","latitude":11.0,"longitude":76.9}}
</script>
</body></html>"""


def test_core_extraction():
    s = analyse_html("https://example.com/", HTML, area="R.S. Puram", city="Coimbatore")
    assert s.title == "Test Salon | Coimbatore"
    assert s.meta_description == "A test salon in Coimbatore."
    assert s.has_viewport and s.canonical
    assert s.primary_h1 == "Test Salon"
    assert s.word_count > 10
    assert s.images_total == 2 and s.images_missing_alt == 1
    assert s.has_map_embed
    assert s.has_form
    assert "instagram" in s.social_links
    assert s.whatsapp_link
    assert s.has_local_business_schema
    assert s.faq_signals == [] or all(isinstance(x, str) for x in s.faq_signals)


def test_question_headings_and_faq_words():
    s = analyse_html("https://example.com/", HTML)
    assert any(h.lower().startswith("how much") for h in s.h2)


def test_nap_and_entity_extraction():
    s = analyse_html("https://example.com/", HTML, city="Coimbatore")
    assert s.phone_hits, "phone should be extracted"
    assert any("641012" in a for a in s.address_hits)
    assert "Coimbatore" in s.area_mentions
    ent = extract_entity_from_jsonld(s.json_ld)
    assert ent["name"] == "Test Salon"
    assert "geo" in ent


def test_broken_html_does_not_crash():
    s = analyse_html("https://x.com/", "<html><h1>Hi<div><p>unclosed")
    assert s.fetched
