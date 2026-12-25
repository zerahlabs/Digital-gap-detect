"""Command-line interface.

Usage::

    python -m salon_gap run                 # all salons in data/salons.json
    python -m salon_gap run --salon glow-up-studio
    python -m salon_gap run --live          # real HTTP instead of fixtures
    python -m salon_gap run --out reports/
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List, Optional

from .engine import SalonGapEngine, load_salons
from .models import SalonReport


def _print_summary(reports: List[SalonReport]) -> None:
    if not reports:
        print("No salons to analyse.")
        return
    print()
    print("=" * 78)
    print("  DIGITAL GAP DETECT — 3-agent salon analysis")
    print("=" * 78)
    for r in reports:
        h = r.health
        g = r.growth.findings
        ai = r.discoverability.findings.get("ai_visibility", {}).get("index", "—")
        vis = r.discoverability.findings.get("hyperlocal", {}).get(
            "visibility_rate_pct", "—")
        print(f"\n  {r.salon.name}  ({r.salon.locality})")
        print(f"  {'─' * 70}")
        print(f"  Health score : {h.overall:>5}/100  grade {h.grade} ({h.band})")
        print(f"  Urgency      : {g.get('urgency_index', 0):>5}/100   "
              f"{g.get('total_gaps', 0)} findings, "
              f"+{g.get('estimated_points_recoverable', 0)} pts recoverable")
        print(f"  AI visibility: {ai:>5}/100    hyperlocal visibility {vis}%")
        crit = g.get("gaps_by_severity", {}).get("critical", 0)
        maj = g.get("gaps_by_severity", {}).get("major", 0)
        print(f"  Gaps         : {crit} critical · {maj} major")
        top = g.get("quick_wins", [])[:3]
        if top:
            print("  Top moves:")
            for i, a in enumerate(top, 1):
                print(f"    {i}. {a['title']}  [{a['effort']} effort]")
    print()
    print("=" * 78)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="salon_gap",
        description="Multi-agent digital gap detection for salons "
                    "(Digital Audit · SEO/AEO/GEO · Growth Strategy).",
    )
    sub = parser.add_subparsers(dest="cmd")

    run = sub.add_parser("run", help="analyse salons and write reports")
    run.add_argument("--salons", default="data/salons.json",
                     help="path to salons JSON (default: data/salons.json)")
    run.add_argument("--salon", default=None,
                     help="analyse a single salon by id")
    run.add_argument("--out", default="output", help="output directory")
    run.add_argument("--fixture-root", default="data/fixtures",
                     help="fixtures root for offline mode")
    run.add_argument("--live", action="store_true",
                     help="use real HTTP fetches instead of fixtures")

    args = parser.parse_args(argv)
    if args.cmd != "run":
        parser.print_help()
        return 0

    salons_path = Path(args.salons)
    if not salons_path.exists():
        print(f"error: salons file not found: {salons_path}", file=sys.stderr)
        return 2

    salons = load_salons(salons_path)
    if args.salon:
        salons = [s for s in salons if s.id == args.salon]
        if not salons:
            print(f"error: salon id '{args.salon}' not in {salons_path}",
                  file=sys.stderr)
            return 2

    engine = SalonGapEngine(
        fixture_root=args.fixture_root,
        live=args.live,
        output_dir=args.out,
    )

    reports: List[SalonReport] = []
    for salon in salons:
        print(f"▸ running 3 agents on {salon.name} ...")
        report = engine.analyse(salon)
        paths = engine.save(report)
        print(f"  saved: {paths['html']}")
        reports.append(report)

    _print_summary(reports)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
