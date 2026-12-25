import json
from pathlib import Path

from salon_gap.engine import SalonGapEngine, load_salons

ROOT = Path(__file__).resolve().parents[1]


def test_load_salons():
    salons = load_salons(ROOT / "data" / "salons.json")
    assert len(salons) == 3
    ids = {s.id for s in salons}
    assert ids == {"glow-up-studio", "style-craft-unisex", "diva-beauty-parlour"}


def test_full_pipeline_ranking_of_three_salons(tmp_path):
    engine = SalonGapEngine(fixture_root=ROOT / "data" / "fixtures",
                            output_dir=tmp_path)
    salons = load_salons(ROOT / "data" / "salons.json")
    reports = engine.analyse_many(salons)
    by_id = {r.salon.id: r for r in reports}

    strong = by_id["style-craft-unisex"].health.overall
    mid = by_id["glow-up-studio"].health.overall
    weak = by_id["diva-beauty-parlour"].health.overall

    assert strong > mid > weak, (strong, mid, weak)
    assert strong >= 75, strong
    assert weak < 45, weak

    # all three agents present in every report
    for r in reports:
        assert r.audit.agent == "digital_audit"
        assert r.discoverability.agent == "seo_aeo_geo"
        assert r.growth.agent == "growth_strategy"
        assert r.executive_summary
        assert r.overall_priority_score >= 0


def test_report_files_written(tmp_path):
    engine = SalonGapEngine(fixture_root=ROOT / "data" / "fixtures",
                            output_dir=tmp_path)
    salons = {s.id: s for s in load_salons(ROOT / "data" / "salons.json")}
    report = engine.analyse(salons["glow-up-studio"])
    paths = engine.save(report)

    for p in paths.values():
        assert p.exists() and p.stat().st_size > 500

    data = json.loads(paths["json"].read_text())
    assert data["overall_health_score"] == report.health.overall
    assert "agents" in data and len(data["agents"]) >= 3
    assert "digital_audit" in data["agents"] and "growth_strategy" in data["agents"]
    assert "root_causes" in data
    md = paths["markdown"].read_text()
    assert "Digital Health Score" in md and "Growth Strategy" in md
    html = paths["html"].read_text()
    assert "<html" in html and "executive summary" in html.lower()


def test_cli_run(tmp_path, capsys):
    from salon_gap.cli import main

    code = main(["run", "--salons", str(ROOT / "data" / "salons.json"),
                 "--fixture-root", str(ROOT / "data" / "fixtures"),
                 "--out", str(tmp_path)])
    assert code == 0
    out = capsys.readouterr().out
    assert "DIGITAL GAP DETECT" in out
    assert "Glow Up Studio" in out
    assert len(list(tmp_path.glob("*.html"))) == 3
