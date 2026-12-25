"""Report rendering — Markdown and a self-contained HTML dashboard."""

from __future__ import annotations

import html
from typing import Dict, List

from ..agents.growth import GrowthStrategyAgent
from ..models import SalonReport, Severity

SEV_ORDER = [Severity.CRITICAL, Severity.MAJOR, Severity.MINOR, Severity.INFO]
SEV_BADGE = {
    "critical": "🔴", "major": "🟠", "minor": "🟡", "info": "🔵",
}
GRADE_COLORS = {
    "A": "#16a34a", "B": "#22c55e", "C": "#eab308",
    "D": "#f97316", "E": "#ef4444", "F": "#dc2626",
}


def _all_gaps(report: SalonReport) -> List:
    merged = GrowthStrategyAgent._dedupe(
        list(report.audit.gaps) + list(report.discoverability.gaps)
    )
    return sorted(merged, key=lambda g: (-g.severity.weight, -g.score_impact, g.id))


def _bar(pct: float, width: int = 20) -> str:
    filled = round(pct / 100 * width)
    return "█" * filled + "░" * (width - filled)


# =============================================================== MARKDOWN ===
def render_markdown(report: SalonReport) -> str:
    s = report.salon
    h = report.health
    gaps = _all_gaps(report)
    growth = report.growth.findings
    seo_f = report.discoverability.findings
    L: List[str] = []

    L.append(f"# 📊 Digital Gap Report — {s.name}")
    L.append("")
    L.append(f"**{s.locality}** · generated {report.generated_at}")
    L.append("")
    L.append("## 🏥 Digital Health Score")
    L.append("")
    L.append(f"### {h.overall}/100 — Grade **{h.grade}** ({h.band})")
    L.append("")
    L.append(f"```\n{_bar(h.overall)}  {h.overall}%\n```")
    L.append("")
    L.append("| Dimension | Score | Weight | Points |")
    L.append("|---|---:|---:|---:|")
    for d in sorted(h.dimensions, key=lambda d: -d.points_awarded):
        L.append(f"| {d.label} | {d.score:.0f}/100 | {d.weight*100:.0f}% "
                 f"| {d.points_awarded}/{d.max_points} |")
    L.append("")
    L.append(f"> {report.executive_summary}")
    L.append("")

    # --- agent 1
    L.append("## 1️⃣ Digital Audit Agent")
    L.append("")
    tally = report.audit.findings.get("gaps_by_severity", {})
    L.append(f"Findings: 🔴 {tally.get('critical', 0)} critical · "
             f"🟠 {tally.get('major', 0)} major · 🟡 {tally.get('minor', 0)} minor")
    L.append("")
    strengths = report.audit.findings.get("strengths", [])
    if strengths:
        L.append("**Strengths**")
        for st in strengths:
            L.append(f"- ✅ {st}")
        L.append("")
    audit_gaps = [g for g in gaps if g.id in {x.id for x in report.audit.gaps}]
    L.extend(_gap_table_md(audit_gaps))
    shown = {g.id for g in audit_gaps} | {
        GrowthStrategyAgent.ALIASES.get(g.id, g.id) for g in audit_gaps}

    # --- agent 2
    L.append("## 2️⃣ SEO, AEO & GEO Agent")
    L.append("")
    ai = seo_f.get("ai_visibility", {})
    hyp = seo_f.get("hyperlocal", {})
    L.append(f"- **AI visibility index:** {ai.get('index', '—')}/100 ({ai.get('grade', '')})")
    L.append(f"- **Hyperlocal visibility:** {hyp.get('visibility_rate_pct', '—')}% of "
             f"{hyp.get('keywords_tracked', 0)} tracked keywords in results "
             f"(avg position {hyp.get('average_position') or '—'})")
    L.append(f"- **Ranking provider:** {hyp.get('provider', '—')} — {hyp.get('note', '')}")
    L.append("")
    rankings = hyp.get("rankings", [])
    if rankings:
        L.append("| Keyword | Position |")
        L.append("|---|---:|")
        for r in rankings[:14]:
            pos = r["position"]
            L.append(f"| {r['keyword']} | {pos if pos else 'not found'} |")
        L.append("")
    kg = seo_f.get("keyword_gap", {})
    if kg.get("losing"):
        L.append(f"**Losing keywords ({kg['losing_count']}):** "
                 + ", ".join(kg["losing"][:8]))
        L.append("")
    comp = seo_f.get("competitors", [])
    if comp:
        L.append("| Competitor | Score | Strengths | Gaps |")
        L.append("|---|---:|---|---|")
        for c in comp:
            L.append(f"| {c['name']} | {c['health_score'] if c['health_score'] is not None else '—'} "
                     f"| {', '.join(c['strengths'][:3]) or '—'} "
                     f"| {', '.join(c['weaknesses'][:3]) or '—'} |")
        L.append("")
    seo_gaps = [
        g for g in gaps
        if g.id in {x.id for x in report.discoverability.gaps}
        and GrowthStrategyAgent.ALIASES.get(g.id, g.id) not in shown
    ]
    L.extend(_gap_table_md(seo_gaps))

    # --- agent 3
    L.append("## 3️⃣ Growth Strategy Agent")
    L.append("")
    L.append(f"**Urgency index: {growth.get('urgency_index', 0)}/100** · "
             f"{growth.get('total_gaps', 0)} findings · "
             f"+{growth.get('estimated_points_recoverable', 0)} pts recoverable")
    L.append("")
    risk = growth.get("channels_at_risk", [])
    if risk:
        L.append("**Channels at risk:** " + " · ".join(
            f"{r['channel']} {r['risk']:.0f}%" for r in risk[:5]))
        L.append("")
    plan: Dict = growth.get("action_plan", {})
    for horizon, label in (("now", "🚀 Do now (this week)"),
                           ("30_days", "📅 30-day plan"),
                           ("60_days", "📆 60-day plan"),
                           ("90_days", "🗓️ 90-day plan")):
        items = plan.get(horizon, [])
        if not items:
            continue
        L.append(f"### {label}")
        L.append("")
        for i, a in enumerate(items[:10], 1):
            L.append(f"{i}. **{a['title']}** "
                     f"_(P{a['priority_score']}, {a['effort']} effort, "
                     f"{a['channel']})_")
            L.append(f"   - *Why:* {a['why']}")
            L.append(f"   - *How:* {a['how']}")
            if a.get("expected_impact"):
                L.append(f"   - *Impact:* {a['expected_impact']}")
        L.append("")

    L.append("---")
    L.append("*Generated by Digital Gap Detect · multi-agent salon analysis "
             "(Digital Audit · SEO/AEO/GEO · Growth Strategy)*")
    return "\n".join(L) + "\n"


def _gap_table_md(gaps) -> List[str]:
    if not gaps:
        return ["_No gaps found in this section. 🎉_", ""]
    L = ["| Sev | Gap | Effort | Priority | Recommendation |",
         "|---|---|---|---:|---|"]
    for g in gaps:
        rec = g.recommendation.replace("|", "\\|")
        title = g.title.replace("|", "\\|")
        L.append(f"| {SEV_BADGE[g.severity.value]} {g.severity.value} | {title} "
                 f"| {g.effort.value} | {g.priority} | {rec} |")
    L.append("")
    return L


# =================================================================== HTML ===
def render_html(report: SalonReport) -> str:
    s = report.salon
    h = report.health
    gaps = _all_gaps(report)
    growth = report.growth.findings
    seo_f = report.discoverability.findings
    ai = seo_f.get("ai_visibility", {})
    hyp = seo_f.get("hyperlocal", {})
    e = html.escape

    # dimension bars
    dim_rows = "".join(
        f"""<tr><td>{e(d.label)}</td>
        <td><div class="bar"><i style="width:{d.score}%;background:{_dim_color(d.score)}"></i></div></td>
        <td class="num">{d.score:.0f}</td><td class="num">{d.points_awarded}/{d.max_points}</td></tr>"""
        for d in sorted(h.dimensions, key=lambda d: -d.points_awarded)
    )

    # gaps grouped by severity
    gap_cards = []
    for sev in SEV_ORDER:
        for g in [x for x in gaps if x.severity == sev and x.is_actionable]:
            gap_cards.append(f"""
            <div class="gap sev-{g.severity.value}">
              <div class="gap-head">
                <span class="chip {g.severity.value}">{g.severity.value.upper()}</span>
                <span class="chip ghost">{e(g.channel.value)}</span>
                <span class="chip ghost">P{g.priority}</span>
                <span class="chip ghost">{g.effort.value} effort</span>
              </div>
              <h4>{e(g.title)}</h4>
              <p>{e(g.description)}</p>
              <p class="fix"><strong>Fix →</strong> {e(g.recommendation)}</p>
            </div>""")

    # action plan
    plan: Dict = growth.get("action_plan", {})
    plan_html = ""
    for horizon, label, cls in (
        ("now", "🚀 Do now", "h-now"),
        ("30_days", "📅 30 days", "h-30"),
        ("60_days", "📆 60 days", "h-60"),
        ("90_days", "🗓️ 90 days", "h-90"),
    ):
        items = plan.get(horizon, [])
        if not items:
            continue
        lis = "".join(
            f"<li><strong>{e(a['title'])}</strong> "
            f"<span class='meta'>P{a['priority_score']} · {a['effort']} · {e(a['channel'])}</span>"
            f"<div class='how'>{e(a['how'])}</div></li>"
            for a in items[:8]
        )
        plan_html += f"""<div class="plan-col {cls}"><h4>{label}</h4><ol>{lis}</ol></div>"""

    # rankings
    rankings = hyp.get("rankings", [])
    rank_rows = "".join(
        f"<tr><td>{e(r['keyword'])}</td>"
        f"<td class='num'>{'<b class=good>▲ '+str(r['position'])+'</b>' if r['position'] and r['position']<=10 else (str(r['position']) if r['position'] else '<span class=muted>—</span>')}</td></tr>"
        for r in rankings[:14]
    )

    # competitors
    comp_rows = "".join(
        f"<tr><td>{e(c['name'])}</td>"
        f"<td class='num'>{c['health_score'] if c['health_score'] is not None else '—'}</td>"
        f"<td>{e(', '.join(c['strengths'][:3]) or '—')}</td>"
        f"<td>{e(', '.join(c['weaknesses'][:3]) or '—')}</td></tr>"
        for c in seo_f.get("competitors", [])
    )

    grade_color = GRADE_COLORS.get(h.grade, "#64748b")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(s.name)} — Digital Gap Report</title>
<style>
  :root {{ --bg:#0b1220; --card:#121a2b; --ink:#e6edf7; --mut:#94a3b8;
           --line:#1e2a42; --accent:#38bdf8; }}
  * {{ box-sizing:border-box; margin:0; padding:0; }}
  body {{ background:var(--bg); color:var(--ink);
         font:15px/1.55 ui-sans-serif,system-ui,"Segoe UI",Roboto,sans-serif;
         padding:32px 18px; }}
  .wrap {{ max-width:1080px; margin:0 auto; }}
  h1 {{ font-size:26px; letter-spacing:-.3px; }}
  h2 {{ font-size:19px; margin:34px 0 12px; padding-bottom:8px;
        border-bottom:1px solid var(--line); }}
  h3 {{ font-size:15px; margin:16px 0 8px; color:#cbd5e1; }}
  .sub {{ color:var(--mut); font-size:13px; margin-top:4px; }}
  .card {{ background:var(--card); border:1px solid var(--line);
           border-radius:14px; padding:18px 20px; margin-top:16px; }}
  .hero {{ display:flex; gap:26px; align-items:center; flex-wrap:wrap; }}
  .gauge {{ width:150px; height:150px; border-radius:50%;
    background:conic-gradient({grade_color} calc(var(--v)*1%), #1e293b 0);
    display:grid; place-items:center; flex:none; }}
  .gauge .inner {{ width:118px; height:118px; border-radius:50%; background:var(--card);
    display:grid; place-items:center; text-align:center; }}
  .gauge .big {{ font-size:34px; font-weight:800; }}
  .gauge .lbl {{ font-size:12px; color:var(--mut); }}
  .summary {{ flex:1; min-width:260px; color:#cbd5e1; }}
  .kpis {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr));
           gap:12px; margin-top:16px; }}
  .kpi {{ background:var(--card); border:1px solid var(--line); border-radius:12px;
          padding:14px 16px; }}
  .kpi b {{ font-size:22px; display:block; }}
  .kpi span {{ font-size:12px; color:var(--mut); text-transform:uppercase;
               letter-spacing:.6px; }}
  table {{ width:100%; border-collapse:collapse; font-size:13.5px; }}
  th, td {{ text-align:left; padding:9px 10px; border-bottom:1px solid var(--line); }}
  th {{ color:var(--mut); font-weight:600; font-size:12px; text-transform:uppercase; }}
  .num {{ text-align:right; }}
  .bar {{ background:#1e293b; height:9px; border-radius:6px; overflow:hidden;
          min-width:120px; }}
  .bar i {{ display:block; height:100%; border-radius:6px; }}
  .gaps {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(320px,1fr));
           gap:12px; margin-top:14px; }}
  .gap {{ background:var(--card); border:1px solid var(--line); border-radius:12px;
          padding:14px 16px; border-left:4px solid #475569; }}
  .gap.sev-critical {{ border-left-color:#ef4444; }}
  .gap.sev-major {{ border-left-color:#f97316; }}
  .gap.sev-minor {{ border-left-color:#eab308; }}
  .gap h4 {{ font-size:14.5px; margin:8px 0 6px; }}
  .gap p {{ font-size:13px; color:#b6c2d4; }}
  .gap .fix {{ margin-top:6px; }}
  .chip {{ font-size:11px; padding:2px 9px; border-radius:99px; font-weight:700;
           letter-spacing:.4px; }}
  .chip.critical {{ background:#7f1d1d; color:#fecaca; }}
  .chip.major {{ background:#7c2d12; color:#fed7aa; }}
  .chip.minor {{ background:#713f12; color:#fef08a; }}
  .chip.ghost {{ background:#1e293b; color:#94a3b8; font-weight:600; }}
  .gap-head {{ display:flex; gap:6px; flex-wrap:wrap; }}
  .plan {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(240px,1fr));
           gap:12px; margin-top:14px; }}
  .plan-col {{ background:var(--card); border:1px solid var(--line);
               border-radius:12px; padding:14px 16px; }}
  .plan-col h4 {{ font-size:14px; margin-bottom:8px; }}
  .plan-col li {{ font-size:13px; margin:0 0 10px 18px; color:#cbd5e1; }}
  .plan-col .meta {{ color:var(--mut); font-size:11.5px; }}
  .plan-col .how {{ color:#9fb0c7; font-size:12.5px; margin-top:2px; }}
  .good {{ color:#4ade80; }} .muted {{ color:#64748b; }}
  footer {{ margin-top:36px; color:#64748b; font-size:12px; text-align:center; }}
  .note {{ font-size:12.5px; color:var(--mut); margin-top:8px; font-style:italic; }}
</style></head><body><div class="wrap">

<h1>📊 Digital Gap Report — {e(s.name)}</h1>
<div class="sub">{e(s.locality)} · {e(report.generated_at)} ·
  generated by <b>Digital Gap Detect</b> (3 sub-agents)</div>

<div class="card hero">
  <div class="gauge" style="--v:{h.overall}">
    <div class="inner"><div><div class="big">{h.overall}</div>
    <div class="lbl">GRADE {h.grade} · {h.band}</div></div></div>
  </div>
  <div class="summary">
    <h3 style="margin-top:0">Executive summary</h3>
    <p>{e(report.executive_summary)}</p>
  </div>
</div>

<div class="kpis">
  <div class="kpi"><b>{growth.get('urgency_index', 0)}</b><span>Urgency index</span></div>
  <div class="kpi"><b>{growth.get('total_gaps', 0)}</b><span>Total findings</span></div>
  <div class="kpi"><b>{ai.get('index', '—')}</b><span>AI visibility /100</span></div>
  <div class="kpi"><b>{hyp.get('visibility_rate_pct', '—')}%</b><span>Hyperlocal visibility</span></div>
  <div class="kpi"><b>+{growth.get('estimated_points_recoverable', 0)}</b><span>Points recoverable</span></div>
</div>

<h2>1️⃣ Digital Audit — health score breakdown</h2>
<div class="card">
  <table><tr><th>Dimension</th><th>Score</th><th class="num">/100</th><th class="num">Points</th></tr>
  {dim_rows}</table>
  <div class="note">Weights tuned for salons: getting found and getting booked
  outweigh technical polish.</div>
</div>

<h2>1️⃣ Detected gaps</h2>
<div class="gaps">{''.join(gap_cards) if gap_cards else '<div class="card">No gaps 🎉</div>'}</div>

<h2>2️⃣ SEO · AEO · GEO — discoverability</h2>
<div class="kpis">
  <div class="kpi"><b>{ai.get('index', '—')}<span style="font-size:13px"> ({ai.get('grade','')})</span></b><span>AI visibility index</span></div>
  <div class="kpi"><b>{hyp.get('top10_count', 0)}/{hyp.get('keywords_tracked', 0)}</b><span>Keywords in top 10</span></div>
  <div class="kpi"><b>{hyp.get('average_position') or '—'}</b><span>Avg position</span></div>
</div>
<div class="card">
  <h3 style="margin-top:0">Hyperlocal rankings — {hyp.get('keywords_tracked', 0)} keywords
    <span class="chip ghost">{e(hyp.get('provider', ''))}</span></h3>
  <table><tr><th>Keyword</th><th class="num">Pos</th></tr>{rank_rows}</table>
  <div class="note">{e(hyp.get('note', ''))}</div>
</div>
{f'''<div class="card"><h3 style="margin-top:0">Competitor benchmark</h3>
<table><tr><th>Rival</th><th class="num">Score</th><th>Strengths</th><th>Gaps</th></tr>{comp_rows}</table></div>''' if comp_rows else ''}

<h2>3️⃣ Growth Strategy — action plan</h2>
<div class="plan">{plan_html}</div>

<footer>Digital Gap Detect · Sub-agents: Digital Audit · SEO/AEO/GEO · Growth Strategy
 — salon-focused multi-agent analysis</footer>
</div></body></html>"""


def _dim_color(score: float) -> str:
    if score >= 80:
        return "#22c55e"
    if score >= 60:
        return "#eab308"
    if score >= 40:
        return "#f97316"
    return "#ef4444"
