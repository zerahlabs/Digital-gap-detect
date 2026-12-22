"""Network governance — aggregation, outliers and marketing-automation rules.

Turns per-outlet reports into the mother-account view:

  * network health aggregate + distribution
  * systemic (network-wide) issues → HQ-level plays
  * outlier detection (z-score) — which outlets break the pack
  * automation rule board (schedules / thresholds / events) with live state
"""

from __future__ import annotations

import statistics
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from salon_gap.models import SalonReport, Severity

# ---------------------------------------------------------------- rules
AUTOMATION_RULES = [
    {
        "id": "R1",
        "name": "Weekly network re-audit",
        "type": "schedule",
        "cadence": "every Monday 06:00",
        "action": "Re-run the 3-agent pipeline for every active outlet and "
                  "diff against the previous score.",
        "enabled": True,
    },
    {
        "id": "R2",
        "name": "Score < 60 → manager ticket",
        "type": "threshold",
        "condition": "health_score < 60",
        "action": "Auto-create a remediation ticket for the outlet manager with "
                  "the top-3 prioritised fixes.",
        "enabled": True,
    },
    {
        "id": "R3",
        "name": "Critical gap watchdog",
        "type": "event",
        "condition": "critical_gap_open > 7 days",
        "action": "Escalate to regional head; block local ad spend until fixed.",
        "enabled": True,
    },
    {
        "id": "R4",
        "name": "Ad-vacuum response",
        "type": "event",
        "condition": "gap ads.ad_vacuum OR ads.brand_theft",
        "action": "Summon the Ads War Specialist and open the hyperlocal "
                  "counter-campaign playbook for that outlet.",
        "enabled": True,
    },
    {
        "id": "R5",
        "name": "Reputation recovery play",
        "type": "threshold",
        "condition": "avg_rating < 4.2 OR response_rate < 70%",
        "action": "Summon Reputation Specialist; start the 48h review-response "
                  "SLA and review-generation WhatsApp sequence.",
        "enabled": True,
    },
    {
        "id": "R6",
        "name": "AI-blindspot HQ playbook",
        "type": "event",
        "condition": "network root-cause rc.ai_blindspot fires on >25% of outlets",
        "action": "HQ publishes shared FAQ/llms.txt/LocalBusiness schema "
                  "template and pushes it to all child sites.",
        "enabled": True,
    },
    {
        "id": "R7",
        "name": "Monthly competitor re-battlecard",
        "type": "schedule",
        "cadence": "1st of every month",
        "action": "Re-summon Competitor Battlecard Specialist across flagship "
                  "outlets; refresh threat levels.",
        "enabled": True,
    },
]


def _grade(score: float) -> str:
    from salon_gap.models import HealthScore
    return HealthScore.grade_for(score)


def aggregate(reports: List[SalonReport], mother: Optional[Dict] = None) -> Dict:
    """Mother-account governance overview from outlet reports."""
    scored = [r for r in reports if r.health is not None]
    scores = [r.health.overall for r in scored]
    now = datetime.now(timezone.utc)

    avg = round(statistics.mean(scores), 1) if scores else 0.0
    median = round(statistics.median(scores), 1) if scores else 0.0
    stdev = round(statistics.pstdev(scores), 1) if len(scores) > 1 else 0.0

    distribution = {"A": 0, "B": 0, "C": 0, "D": 0, "E": 0, "F": 0}
    for s in scores:
        distribution[_grade(s)] += 1

    at_risk = [
        {"salon_id": r.salon.id, "name": r.salon.name, "city": r.salon.city,
         "score": r.health.overall, "grade": r.health.grade,
         "urgency": r.overall_priority_score}
        for r in scored if r.health.overall < 60
    ]

    # outliers: |z| >= 1.5 (only when we have spread)
    outliers = []
    if stdev > 0:
        for r in scored:
            z = (r.health.overall - (statistics.mean(scores))) / stdev
            if abs(z) >= 1.5:
                outliers.append({
                    "salon_id": r.salon.id, "name": r.salon.name,
                    "score": r.health.overall, "z": round(z, 2),
                    "direction": "above" if z > 0 else "below",
                })

    # systemic issues: gaps appearing in >= 40% of outlets
    gap_counts: Dict[str, int] = {}
    gap_titles: Dict[str, str] = {}
    for r in reports:
        seen = set()
        for g in r.all_gaps():
            if g.id in seen:
                continue
            seen.add(g.id)
            gap_counts[g.id] = gap_counts.get(g.id, 0) + 1
            gap_titles[g.id] = g.title
    n = max(1, len(reports))
    systemic = sorted(
        ({"gap_id": gid, "title": gap_titles[gid], "affected": cnt,
          "pct": round(100 * cnt / n, 1)}
         for gid, cnt in gap_counts.items() if cnt / n >= 0.4),
        key=lambda d: -d["affected"],
    )

    # root-cause frequency
    rc_counts: Dict[str, int] = {}
    rc_titles: Dict[str, str] = {}
    for r in reports:
        for rc in r.root_causes:
            rc_counts[rc.id] = rc_counts.get(rc.id, 0) + 1
            rc_titles[rc.id] = rc.title
    root_causes_network = sorted(
        ({"cause_id": cid, "title": rc_titles[cid], "outlets": cnt,
          "pct": round(100 * cnt / n, 1)}
         for cid, cnt in rc_counts.items()),
        key=lambda d: -d["outlets"],
    )

    # dimension averages
    dim_scores: Dict[str, List[float]] = {}
    for r in scored:
        for d in r.health.dimensions:
            dim_scores.setdefault(d.key, []).append(d.score)
    dim_avg = {k: round(statistics.mean(v), 1) for k, v in dim_scores.items()}

    ai_scores = [r.discoverability.findings.get("ai_visibility", {}).get("index")
                 for r in reports if r.discoverability]
    ai_scores = [x for x in ai_scores if x is not None]
    sov_scores = [r.ads.findings.get("share_of_voice_pct")
                  for r in reports if r.ads]
    sov_scores = [x for x in sov_scores if x is not None]

    critical_total = sum(
        1 for r in reports for g in r.all_gaps() if g.severity == Severity.CRITICAL
    )
    recoverable = sum(
        r.growth.findings.get("estimated_points_recoverable", 0) for r in reports
    )

    # automation rules evaluated against live state
    rules = []
    for rule in AUTOMATION_RULES:
        matches: List[str] = []
        firing = False
        rid = rule["id"]
        if rid == "R2":
            matches = [a["salon_id"] for a in at_risk]
            firing = bool(matches)
        elif rid == "R3":
            matches = [r.salon.id for r in reports
                       if any(g.severity == Severity.CRITICAL for g in r.all_gaps())]
            firing = bool(matches)
        elif rid == "R4":
            matches = [r.salon.id for r in reports
                       if any(g.id in ("ads.ad_vacuum", "ads.brand_theft",
                                       "spec.ads.launch_counter", "spec.ads.defend_brand")
                              for g in r.all_gaps())]
            firing = bool(matches)
        elif rid == "R5":
            for r in reports:
                rep = next((s for s in r.specialists
                            if s.agent == "specialist.reputation"), None)
                if not rep:
                    continue
                avg_r = rep.findings.get("avg_rating")
                resp = rep.findings.get("response_rate_pct")
                if (avg_r is not None and avg_r < 4.2) or \
                        (resp is not None and resp < 70):
                    matches.append(r.salon.id)
            firing = bool(matches)
        elif rid == "R6":
            rc_ids = {rc.id for r in reports for rc in r.root_causes}
            firing = "rc.ai_blindspot" in rc_ids and \
                (rc_counts.get("rc.ai_blindspot", 0) / n) > 0.25
            matches = [r.salon.id for r in reports
                       if any(rc.id == "rc.ai_blindspot" for rc in r.root_causes)]
        elif rid == "R7":
            firing = True  # scheduled, armed
        elif rid == "R1":
            firing = True

        if rule["type"] == "schedule":
            next_run = (now + timedelta(days=7)).strftime("%Y-%m-%d") \
                if rid == "R1" else \
                (now.replace(day=1) + timedelta(days=32)).replace(day=1).strftime("%Y-%m-%d")
            status = "armed"
        else:
            next_run = now.strftime("%Y-%m-%d")
            status = "firing" if firing else "idle"
        rules.append({**rule, "status": status, "matches": len(matches),
                      "matched_outlets": matches[:12], "next_run": next_run})

    return {
        "generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "mother": mother or {},
        "outlets_analysed": len(reports),
        "health": {
            "average": avg, "median": median, "stdev": stdev,
            "best": max(scores) if scores else None,
            "worst": min(scores) if scores else None,
            "distribution": distribution,
        },
        "kpis": {
            "critical_gaps": critical_total,
            "at_risk_outlets": len(at_risk),
            "recoverable_points": round(recoverable, 1),
            "avg_ai_visibility": round(statistics.mean(ai_scores), 1) if ai_scores else None,
            "avg_share_of_voice": round(statistics.mean(sov_scores), 1) if sov_scores else None,
            "systemic_issues": len(systemic),
        },
        "dimension_averages": dim_avg,
        "at_risk": sorted(at_risk, key=lambda d: d["score"]),
        "outliers": outliers,
        "systemic_issues": systemic[:10],
        "root_causes_network": root_causes_network[:10],
        "automation_rules": rules,
        "outlet_scores": [
            {"salon_id": r.salon.id, "name": r.salon.name, "city": r.salon.city,
             "score": r.health.overall, "grade": r.health.grade,
             "band": r.health.band, "urgency": r.overall_priority_score,
             "root_causes": len(r.root_causes),
             "specialists": len(r.specialists)}
            for r in scored
        ],
    }
