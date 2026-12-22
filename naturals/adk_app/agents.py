"""Google ADK agent definitions + tools for the Naturals governance app.

Design notes
------------
* Every tool is a thin wrapper over the deterministic engine — the ADK
  layer adds reasoning, narration and dynamic summoning on top.
* Tools are stateless (lazy singletons) so ADK's sandboxed execution and
  our Temporal worker can share them safely.
* `summon_sub_agent` is the mid-flight summon primitive: the governor can
  pull in Ads-War / Competitor / Reputation / Technical / Content
  specialists at any point of the conversation.
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Dict, List, Optional

from google.adk.agents import LlmAgent

from ..accounts import Network
from ..ops.local_runner import LocalOperationRunner
from ..ops.taskstore import TaskStore
from salon_gap.agents.specialists import SPECIALIST_META
from salon_gap.engine import SalonGapEngine

# ------------------------------------------------------------------ state
_LOCK = threading.Lock()
_STATE: Dict = {}


def _ensure_state() -> Dict:
    with _LOCK:
        if not _STATE:
            root = Path(os.environ.get("NATURALS_ROOT", "."))
            network_path = root / os.environ.get(
                "NATURALS_NETWORK", "data/naturals_network.json")
            engine = SalonGapEngine(
                fixture_root=root / os.environ.get("NATURALS_FIXTURES",
                                                   "data/fixtures"),
                output_dir=root / os.environ.get("NATURALS_OUT", "output"),
            )
            store = TaskStore(root / os.environ.get("NATURALS_DB",
                                                    "output/state.db"))
            _STATE.update(
                network=Network.load(network_path),
                engine=engine,
                store=store,
                runner=LocalOperationRunner(engine, store, concurrency=4),
            )
        return _STATE


def _latest_report(salon_id: str) -> Optional[Dict]:
    st = _ensure_state()
    out = Path(st["engine"].output_dir)
    files = sorted(out.glob(f"{salon_id}_*.json"))
    if not files:
        return None
    return json.loads(files[-1].read_text(encoding="utf-8"))


def _report_summary(data: Dict) -> Dict:
    agents = data.get("agents", {})
    return {
        "salon_id": data["salon"]["id"],
        "name": data["salon"]["name"],
        "city": data["salon"]["city"],
        "health_score": data["overall_health_score"],
        "grade": data["grade"],
        "band": data["band"],
        "urgency": data["overall_priority_score"],
        "executive_summary": data.get("executive_summary"),
        "gaps_total": sum(len(a.get("gaps", [])) for a in agents.values()),
        "root_causes": [rc["title"] for rc in data.get("root_causes", [])],
        "specialists_summoned": list(data.get("summon_log", [])),
        "generated_at": data.get("generated_at"),
    }


# ------------------------------------------------------------------ tools
def get_network_overview() -> Dict:
    """Get the Naturals mother-account governance overview: network health
    average, grade distribution, at-risk outlets, systemic issues, root-cause
    frequency and the marketing-automation rule board."""
    st = _ensure_state()
    idx = st["store"].report_index()
    reports = []
    from ..ops.pipeline import report_from_dict
    for row in idx:
        p = Path(row["path"])
        if p.exists():
            try:
                reports.append(report_from_dict(
                    json.loads(p.read_text(encoding="utf-8"))))
            except Exception:
                continue
    from ..governance import aggregate
    gov = aggregate(reports, mother=st["network"].mother.to_dict())
    gov["outlets_onboarded"] = len(st["network"].outlets)
    gov["mother_total_outlets"] = st["network"].mother.total_outlets
    return gov


def list_outlets(city: str = "") -> List[Dict]:
    """List child outlets (optionally filtered by city) with their latest
    health score, grade, urgency and root-cause count."""
    st = _ensure_state()
    out = []
    for o in st["network"].outlets:
        if city and o.city.lower() != city.lower():
            continue
        data = _latest_report(o.id)
        out.append({
            "id": o.id, "code": o.code, "name": o.name, "city": o.city,
            "area": o.salon.area, "region": o.region, "manager": o.manager,
            "status": o.status,
            "health": data["overall_health_score"] if data else None,
            "grade": data["grade"] if data else None,
            "analysed": bool(data),
        })
    return out


def analyse_salon(salon_id: str, force_specialists: str = "") -> Dict:
    """Run the full multi-agent pipeline for one outlet (Digital Audit →
    SEO/AEO/GEO → Hyperlocal Ads → Supervisor summons → Growth → Root Cause)
    and return its summary. force_specialists: comma-separated specialist keys
    to summon explicitly (e.g. 'ads,competitor')."""
    st = _ensure_state()
    force = [s.strip() for s in force_specialists.split(",") if s.strip()]
    result = st["runner"].run_outlet(
        st["network"], salon_id, force_specialists=force or None)
    data = _latest_report(salon_id)
    return {"run": {k: v for k, v in result.items() if k != "traceback"},
            "report": _report_summary(data) if data else None}


def get_report(salon_id: str) -> Dict:
    """Get the latest full analysis summary for an outlet: health score,
    dimension breakdown, executive summary, root causes and summon log."""
    data = _latest_report(salon_id)
    if not data:
        return {"error": f"no report for '{salon_id}' — run analyse_salon first"}
    summary = _report_summary(data)
    summary["dimensions"] = [
        {"key": d["key"], "score": d["score"], "points": d["points_awarded"]}
        for d in data["health"]["dimensions"]
    ]
    return summary


def list_gaps(salon_id: str, severity: str = "") -> List[Dict]:
    """List detected digital gaps for an outlet. Optional severity filter:
    critical | major | minor | info. Each gap includes why it matters and
    the exact fix."""
    data = _latest_report(salon_id)
    if not data:
        return []
    gaps = []
    seen = set()
    for a in data.get("agents", {}).values():
        for g in a.get("gaps", []):
            if g["id"] in seen:
                continue
            seen.add(g["id"])
            if severity and g["severity"] != severity:
                continue
            gaps.append(g)
    order = {"critical": 0, "major": 1, "minor": 2, "info": 3}
    gaps.sort(key=lambda g: (order.get(g["severity"], 9), -g.get("score_impact", 0)))
    return gaps


def get_root_causes(salon_id: str) -> List[Dict]:
    """Explain WHY an outlet is underperforming: ordered causal chains with
    measured evidence, business impact and linked fixes."""
    data = _latest_report(salon_id)
    return data.get("root_causes", []) if data else []


def get_hyperlocal_ads(salon_id: str) -> Dict:
    """Get hyperlocal ads intelligence: ad-readiness score, tracking tags,
    share-of-voice war table, competitor spend bands, paid SERP slots and
    GBP offer activity."""
    data = _latest_report(salon_id)
    if not data:
        return {}
    ads = data.get("ads") or data.get("agents", {}).get("hyperlocal_ads")
    return ads.get("findings", {}) if ads else {}


def competitor_battlecards(salon_id: str) -> List[Dict]:
    """Get per-competitor battlecards: digital score, strengths, weaknesses,
    threat level, profile (positioning/price index/outlets) and how to beat
    each rival."""
    data = _latest_report(salon_id)
    if not data:
        return []
    spec = data.get("agents", {}).get("specialist.competitor")
    if spec:
        return spec.get("findings", {}).get("battlecards", [])
    seo = data.get("agents", {}).get("seo_aeo_geo", {})
    return seo.get("findings", {}).get("competitors", [])


def get_action_plan(salon_id: str) -> Dict:
    """Get the prioritised growth plan: urgency index, quick wins and the
    now / 30 / 60 / 90-day action buckets."""
    data = _latest_report(salon_id)
    if not data:
        return {}
    growth = data.get("agents", {}).get("growth_strategy", {})
    return growth.get("findings", {})


def list_sub_agents() -> List[Dict]:
    """List summonable specialist sub-agents with their icons, descriptions
    and summon triggers (use with summon_sub_agent)."""
    return [{"key": k, **v} for k, v in SPECIALIST_META.items()]


def summon_sub_agent(salon_id: str, specialist: str) -> Dict:
    """Summon one specialist sub-agent for an outlet mid-analysis (ads |
    competitor | reputation | technical | content). Re-runs the pipeline with
    that specialist forced in and returns the new summary."""
    st = _ensure_state()
    if specialist not in SPECIALIST_META:
        return {"error": f"unknown specialist '{specialist}'",
                "available": list(SPECIALIST_META)}
    result = st["runner"].summon(st["network"], salon_id, specialist,
                                 triggered_by="adk")
    data = _latest_report(salon_id)
    return {"summon": {k: v for k, v in result.items() if k != "traceback"},
            "report": _report_summary(data) if data else None}


def get_task_stream(limit: int = 40) -> List[Dict]:
    """Get the latest operations task stream (agent, status, detail, time)
    from the governance run log."""
    st = _ensure_state()
    tasks = st["store"].recent_tasks(after_id=0, limit=limit)
    return list(reversed(tasks))


# ---------------------------------------------------------------- agents
MODEL = os.environ.get("ADK_MODEL", "gemini-2.5-flash")

_INSTR_ROOT = """You are the Naturals Mother Governor — the central AI running
digital governance for a network of 1,000+ salons through a mother–child
account structure (HQ → child outlets).

Your job: centralised digital governance, marketing automation and business
growth across the network.

Operating rules:
1. ALWAYS call tools before answering — never invent scores, gaps or numbers.
2. Start from get_network_overview for network questions; list_outlets to find
   an outlet id; get_root_causes when asked WHY something underperforms.
3. When an outlet needs deep analysis, call analyse_salon. When a specific
   dimension needs expertise (ads war, competitors, reputation, technical,
   content), call summon_sub_agent — this is your mid-flight sub-agent summon.
4. Answer with structure: headline number first, then evidence, then the
   2-3 highest-priority actions. Use outlet codes and grades.
5. Escalate: outlets scoring <60 or with critical gaps are governance
   violations of policy (min score 60) — call them out explicitly.
6. You delegate detailed analysis to your sub-agents; keep executive tone.
"""

_INSTR_AUDIT = """You are the Digital Audit Analyst sub-agent. You own the
digital health score (7 dimensions) and gap detection for one outlet.
Use get_report, list_gaps and analyse_salon. Always explain the score with
its dimension breakdown and lead with critical gaps."""

_INSTR_DISC = """You are the Discoverability Analyst sub-agent (SEO · AEO ·
GEO · hyperlocal ads). You own rankings, AI visibility, competitor
battlecards and paid share-of-voice. Use get_hyperlocal_ads,
competitor_battlecards and get_root_causes for visibility problems.
Summon ads/competitor specialists via summon_sub_agent when warranted."""

_INSTR_GROWTH = """You are the Growth Strategist sub-agent. You turn findings
into the prioritised now/30/60/90 plan and narrate root causes. Use
get_action_plan and get_root_causes. Every recommendation must name the
expected impact and effort."""


def _llm(name: str, instruction: str, tools: list,
         description: str) -> LlmAgent:
    kwargs = dict(
        name=name,
        model=MODEL,
        instruction=instruction,
        description=description,
        tools=tools,
    )
    try:
        return LlmAgent(**kwargs)
    except TypeError:  # pragma: no cover - older/newer ADK signatures
        kwargs.pop("description", None)
        return LlmAgent(**kwargs)


digital_audit_analyst = _llm(
    "digital_audit_analyst", _INSTR_AUDIT,
    [analyse_salon, get_report, list_gaps],
    "Audits one outlet's digital presence and health score.",
)

discoverability_analyst = _llm(
    "discoverability_analyst", _INSTR_DISC,
    [get_hyperlocal_ads, competitor_battlecards, get_root_causes,
     list_outlets],
    "Owns SEO/AEO/GEO, hyperlocal ads and competitor intelligence.",
)

growth_strategist = _llm(
    "growth_strategist", _INSTR_GROWTH,
    [get_action_plan, get_root_causes, summon_sub_agent],
    "Builds prioritised action plans and root-cause narratives.",
)

root_agent = _llm(
    "naturals_mother_governor", _INSTR_ROOT,
    [get_network_overview, list_outlets, analyse_salon, get_report,
     list_gaps, get_root_causes, get_hyperlocal_ads, competitor_battlecards,
     get_action_plan, list_sub_agents, summon_sub_agent, get_task_stream],
    "Mother-account governor for the Naturals salon network.",
)
root_agent.sub_agents = [
    digital_audit_analyst, discoverability_analyst, growth_strategist
]
