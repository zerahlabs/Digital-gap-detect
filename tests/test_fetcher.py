from pathlib import Path

from salon_gap.collectors import FixtureFetcher

FIXTURES = Path(__file__).resolve().parents[1] / "data" / "fixtures"


def test_fixture_homepage_by_host():
    f = FixtureFetcher(FIXTURES / "glow-up")
    r = f.get("https://glowupsalon.in")
    assert r.ok and "Glow Up Studio" in r.body


def test_fixture_robots_txt_served():
    f = FixtureFetcher(FIXTURES / "glow-up")
    r = f.get("https://glowupsalon.in/robots.txt")
    assert r.ok and "Sitemap" in r.body


def test_missing_llms_txt_is_404_not_html():
    """A missing .txt resource must NOT fall back to site.html."""
    f = FixtureFetcher(FIXTURES / "glow-up")
    r = f.get("https://glowupsalon.in/llms.txt")
    assert not r.ok and r.status == 404


def test_llms_txt_present_for_style_craft():
    f = FixtureFetcher(FIXTURES / "style-craft")
    r = f.get("https://stylecraftsalon.in/llms.txt")
    assert r.ok and "AI assistants" in r.body


def test_competitor_url_mapped_by_suffix():
    f = FixtureFetcher(FIXTURES / "glow-up")
    r = f.get("https://stylecraftsalon.in/")
    assert r.ok and "StyleCraft" in r.body


def test_fetch_results_are_cached():
    f = FixtureFetcher(FIXTURES / "glow-up")
    a = f.get("https://glowupsalon.in")
    b = f.get("https://glowupsalon.in")
    assert a is b
