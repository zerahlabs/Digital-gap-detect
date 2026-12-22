"""Domain pipeline — the single source of truth for execution.

Both execution backends call these functions:

  * LocalOperationRunner  (in-process, retries + thread-pool fan-out)
  * Temporal activities   (durable, retries + child-workflow fan-out)

Each step streams task events into the `TaskStore`, which is what the
dashboard renders.
"""

from __future__ import annotations

import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from salon_gap.engine import SalonGapEngine
from salon_gap.models import SalonReport

from ..accounts import Network, Outlet
from ..governance import aggregate
from .taskstore import TaskStore


def _retry(fn, attempts: int = 2, store: Optional[TaskStore] = None,
           run_id: str = "", salon_id: str = "", label: str = ""):
    """Temporal-style retry semantics for the local backend."""
    last_exc: Optional[Exception] = None
    for attempt in range(1, attempts + 1):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            if store and run_id:
                store.add_task(run_id, salon_id, label, "failed",
                               f"attempt {attempt}/{attempts}: {exc}")
            if attempt == attempts:
                raise
    raise last_exc  # pragma: no cover


def run_outlet_pipeline(engine: SalonGapEngine, outlet: Outlet,
                        store: TaskStore, run_id: str,
                        force_specialists: Optional[List[str]] = None,
                        backend: str = "local",
                        force_triggered_by: str = "manual") -> Dict:
    """Full outlet pipeline: core agents → supervisor summons → synthesis."""
    salon = outlet.salon
    emit = store.emit_fn(run_id, salon.id)
    try:
        report: SalonReport = _retry(
            lambda: engine.analyse(salon, emit=emit,
                                   force_specialists=force_specialists,
                                   run_id=run_id,
                                   force_triggered_by=force_triggered_by),
            attempts=2, store=store, run_id=run_id, salon_id=salon.id,
            label="pipeline",
        )
        paths = engine.save(report)
        store.index_report(salon.id, run_id, str(paths["json"]),
                           report.health.overall, report.health.grade,
                           report.overall_priority_score)
        for s in report.summon_log:
            store.add_summon(run_id, salon.id, s.agent, s.reason, s.triggered_by)
        return {
            "salon_id": salon.id,
            "health": report.health.overall,
            "grade": report.health.grade,
            "urgency": report.overall_priority_score,
            "gaps": len(report.all_gaps()),
            "root_causes": len(report.root_causes),
            "specialists": [s.agent for s in report.summon_log],
            "paths": {k: str(v) for k, v in paths.items()},
        }
    except Exception as exc:  # noqa: BLE001
        store.add_task(run_id, salon.id, "pipeline", "failed",
                       f"{type(exc).__name__}: {exc}")
        return {"salon_id": salon.id, "error": f"{type(exc).__name__}: {exc}",
                "traceback": traceback.format_exc()[-1200:]}


def run_network_governance(engine: SalonGapEngine, network: Network,
                           store: TaskStore, *,
                           concurrency: int = 4,
                           only: Optional[List[str]] = None,
                           backend: str = "local",
                           kind: str = "network_run") -> Dict:
    """Fan-out the outlet pipelines, then aggregate the governance view."""
    outlets = [o for o in network.outlets
               if (only is None or o.id in only) and o.status != "archived"]
    run_id = store.create_run(
        kind, backend,
        detail=f"{len(outlets)} outlets · concurrency {concurrency}")
    store.add_task(run_id, "", "governance", "running",
                   f"network run started for {len(outlets)} outlets")

    results: List[Dict] = []
    with ThreadPoolExecutor(max_workers=max(1, concurrency)) as pool:
        futures = {
            pool.submit(run_outlet_pipeline, engine, o, store, run_id,
                        None, backend): o
            for o in outlets
        }
        for fut in as_completed(futures):
            results.append(fut.result())

    # aggregate over whatever reports exist (fresh + previous runs)
    reports = _load_reports(engine, store, outlets)
    gov = aggregate(reports, mother=network.mother.to_dict())
    gov["run_id"] = run_id
    gov["backend"] = backend
    gov["errors"] = [r for r in results if r.get("error")]

    out_dir = Path(engine.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    gov_path = out_dir / f"network_governance_{datetime.now(timezone.utc):%Y-%m-%d}.json"
    import json
    gov_path.write_text(json.dumps(gov, indent=2, ensure_ascii=False),
                        encoding="utf-8")

    ok = len([r for r in results if not r.get("error")])
    store.add_task(run_id, "", "governance", "done",
                   f"{ok}/{len(outlets)} outlets analysed · "
                   f"network avg {gov['health']['average']} · report {gov_path.name}")
    store.finish_run(run_id, "done",
                     detail=f"avg {gov['health']['average']} · "
                            f"{gov['kpis']['at_risk_outlets']} at risk")
    return {"run_id": run_id, "governance": gov,
            "governance_path": str(gov_path), "results": results}


def _load_reports(engine: SalonGapEngine, store: TaskStore,
                  outlets: List[Outlet]) -> List[SalonReport]:
    """Load the freshest report JSON per outlet (this run or previous)."""
    import json
    reports: List[SalonReport] = []
    out_dir = Path(engine.output_dir)
    for o in outlets:
        # prefer store index, fall back to newest file on disk
        path: Optional[Path] = None
        idx = next((r for r in store.report_index() if r["salon_id"] == o.id), None)
        if idx and Path(idx["path"]).exists():
            path = Path(idx["path"])
        else:
            candidates = sorted(out_dir.glob(f"{o.id}_*.json"))
            if candidates:
                path = candidates[-1]
        if not path:
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            reports.append(report_from_dict(data))
        except (json.JSONDecodeError, OSError, KeyError):
            continue
    return reports


# ------------------------------------------------------------- reconstru
def report_from_dict(data: Dict) -> SalonReport:
    """Rebuild a SalonReport from its JSON form (for aggregation)."""
    from salon_gap.models import (
        AgentResult, DimensionScore, Gap, HealthScore, RootCause,
        Salon, Severity, Channel, Effort, SummonRecord,
    )

    def gap_from(d: Dict) -> Gap:
        return Gap(
            id=d["id"], title=d["title"], severity=Severity(d["severity"]),
            channel=Channel(d["channel"]), description=d.get("description", ""),
            recommendation=d.get("recommendation", ""),
            effort=Effort(d.get("effort", "low")),
            score_impact=float(d.get("score_impact", 0)),
            evidence=d.get("evidence", []),
        )

    def agent_from(name: str, d: Dict) -> AgentResult:
        return AgentResult(
            agent=d.get("agent", name), version=d.get("version", "1.0.0"),
            findings=d.get("findings", {}),
            gaps=[gap_from(g) for g in d.get("gaps", [])],
            errors=d.get("errors", []),
        )

    h = data["health"]
    health = HealthScore(
        overall=h["overall"], grade=h["grade"], band=h["band"],
        score_history_note=h.get("score_history_note", ""),
        dimensions=[
            DimensionScore(
                key=d["key"], label=d["label"], score=d["score"],
                weight=d["weight"], max_points=d["max_points"],
                points_awarded=d["points_awarded"], checks=d.get("checks", {}),
            ) for d in h.get("dimensions", [])
        ],
    )

    agents = data.get("agents", {})
    audit = agent_from("digital_audit", agents.get("digital_audit", {}))
    seo = agent_from("seo_aeo_geo", agents.get("seo_aeo_geo", {}))
    growth = agent_from("growth_strategy", agents.get("growth_strategy", {}))
    ads = (agent_from("hyperlocal_ads", agents["hyperlocal_ads"])
           if "hyperlocal_ads" in agents else None)
    specialists = [
        agent_from(k, v) for k, v in agents.items() if k.startswith("specialist.")
    ]
    root_causes = [
        RootCause(
            id=r["id"], title=r["title"], category=r["category"],
            severity=Severity(r["severity"]), chain=r.get("chain", []),
            evidence=r.get("evidence", []),
            business_impact=r.get("business_impact", ""),
            confidence=r.get("confidence", 0.8), fixes=r.get("fixes", []),
        ) for r in data.get("root_causes", [])
    ]
    summons = [
        SummonRecord(
            agent=s["agent"], reason=s.get("reason", ""),
            triggered_by=s.get("triggered_by", "supervisor"),
            duration_ms=s.get("duration_ms", 0), summary=s.get("summary", ""),
            findings_count=s.get("findings_count", 0),
        ) for s in data.get("summon_log", [])
    ]

    return SalonReport(
        salon=Salon.from_dict(data["salon"]),
        generated_at=data.get("generated_at", ""),
        health=health, audit=audit, discoverability=seo, growth=growth,
        executive_summary=data.get("executive_summary", ""),
        overall_priority_score=data.get("overall_priority_score", 0.0),
        ads=ads, specialists=specialists, root_causes=root_causes,
        summon_log=summons, run_id=data.get("run_id", ""),
    )
