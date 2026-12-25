"""Temporal activities — thin durable wrappers over the domain pipeline.

Arguments/results are plain JSON (Temporal default codec); agents cross the
boundary via their `to_dict`/`from_dict` methods.

The activity harness is constructed once per worker and registered as
bound methods (supported by temporalio).
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from temporalio import activity

from salon_gap.engine import SalonGapEngine
from salon_gap.models import AgentResult, RootCause, Salon

from ..accounts import Network
from ..governance import aggregate
from ..ops.pipeline import report_from_dict
from ..ops.taskstore import TaskStore


class ActivityHarness:
    """Holds engine + task store for all activities of one worker."""

    def __init__(self, engine: SalonGapEngine, store: TaskStore,
                 output_dir: Optional[Path] = None):
        self.engine = engine
        self.store = store
        self.output_dir = Path(output_dir or engine.output_dir)

    # -------------------------------------------------------------- utils
    @staticmethod
    def _salon(d: Dict) -> Salon:
        return Salon.from_dict(d)

    def _emit(self, run_id: str, salon_id: str):
        return self.store.emit_fn(run_id, salon_id)

    # ---------------------------------------------------------- network
    @activity.defn(name="load_network")
    def load_network(self, network_path: str) -> Dict:
        net = Network.load(network_path)
        return {
            "mother": net.mother.to_dict(),
            "outlets": [o.to_dict() for o in net.outlets],
        }

    @activity.defn(name="start_run")
    def start_run(self, kind: str, detail: str) -> str:
        return self.store.create_run(kind, backend="temporal", detail=detail)

    @activity.defn(name="finish_run")
    def finish_run(self, run_id: str, status: str, detail: str) -> None:
        self.store.finish_run(run_id, status, detail)

    @activity.defn(name="emit_task")
    def emit_task(self, run_id: str, salon_id: str, agent: str,
                  status: str, detail: str) -> None:
        self.store.add_task(run_id, salon_id, agent, status, detail)

    # ------------------------------------------------------ outlet phases
    @activity.defn(name="core_phase")
    def core_phase(self, salon_dict: Dict, run_id: str) -> Dict:
        """Phase A: audit + discoverability + ads. Returns serialised priors."""
        salon = self._salon(salon_dict)
        ctx = self.engine.build_context(salon, emit=self._emit(run_id, salon.id))
        self.engine.phase_core(ctx)
        return {k: v.to_dict() for k, v in ctx.prior.items()}

    @activity.defn(name="supervisor_phase")
    def supervisor_phase(self, salon_dict: Dict, prior: Dict,
                         force: List[str], run_id: str) -> Dict:
        """Phase B: decide + summon specialists mid-pipeline."""
        salon = self._salon(salon_dict)
        ctx = self.engine.restore_context(
            salon, {k: AgentResult.from_dict(v) for k, v in prior.items()},
            emit=self._emit(run_id, salon.id))
        results, decisions = self.engine.phase_supervisor(ctx, force=force or None)
        for res in results:
            self.store.add_summon(
                run_id, salon.id, res.agent,
                reason=next((d.reason for d in decisions
                             if d.specialist == res.agent.split(".", 1)[-1]), ""),
                triggered_by=next((d.triggered_by for d in decisions
                                   if d.specialist == res.agent.split(".", 1)[-1]),
                                  "supervisor"))
        return {
            "specialists": [r.to_dict() for r in results],
            "decisions": [
                {"specialist": d.specialist, "reason": d.reason,
                 "triggered_by": d.triggered_by, "priority": d.priority}
                for d in decisions
            ],
        }

    @activity.defn(name="specialist_phase")
    def specialist_phase(self, salon_dict: Dict, prior: Dict,
                         specialist: str, run_id: str) -> Dict:
        """One dynamically-summoned specialist (child workflow unit)."""
        from salon_gap.supervisor import summon_by_name
        salon = self._salon(salon_dict)
        ctx = self.engine.restore_context(
            salon, {k: AgentResult.from_dict(v) for k, v in prior.items()},
            emit=self._emit(run_id, salon.id))
        res = summon_by_name(ctx, specialist,
                             reason="temporal child workflow",
                             triggered_by="supervisor")
        self.store.add_summon(run_id, salon.id, res.agent,
                              reason="temporal child workflow",
                              triggered_by="supervisor")
        return res.to_dict()

    @activity.defn(name="synthesis_phase")
    def synthesis_phase(self, salon_dict: Dict, prior: Dict) -> Dict:
        """Phase C: growth plan + root causes."""
        salon = self._salon(salon_dict)
        ctx = self.engine.restore_context(
            salon, {k: AgentResult.from_dict(v) for k, v in prior.items()})
        growth, causes = self.engine.phase_synthesis(ctx)
        return {
            "growth": growth.to_dict(),
            "root_causes": [c.to_dict() for c in causes],
        }

    @activity.defn(name="persist_report")
    def persist_report(self, salon_dict: Dict, prior: Dict, specialists: List[Dict],
                       decisions: List[Dict], root_causes: List[Dict],
                       run_id: str) -> Dict:
        salon = self._salon(salon_dict)
        merged = {k: AgentResult.from_dict(v) for k, v in prior.items()}
        for s in specialists:
            ar = AgentResult.from_dict(s)
            merged[ar.agent] = ar
        ctx = self.engine.restore_context(salon, merged,
                                          emit=self._emit(run_id, salon.id))
        report = self.engine.assemble_report(
            ctx,
            [AgentResult.from_dict(s) for s in specialists],
            decisions,
            [RootCause.from_dict(c) for c in root_causes],
            run_id=run_id,
        )
        paths = self.engine.save(report)
        self.store.index_report(salon.id, run_id, str(paths["json"]),
                                report.health.overall, report.health.grade,
                                report.overall_priority_score)
        return {
            "salon_id": salon.id,
            "health": report.health.overall,
            "grade": report.health.grade,
            "urgency": report.overall_priority_score,
            "gaps": len(report.all_gaps()),
            "root_causes": len(report.root_causes),
            "paths": {k: str(v) for k, v in paths.items()},
        }

    # -------------------------------------------------------- governance
    @activity.defn(name="aggregate_network")
    def aggregate_network(self, network_dict: Dict, run_id: str) -> Dict:
        """Aggregate governance view from stored report JSONs."""
        reports = []
        out_dir = self.output_dir
        outlet_ids = [o["id"] for o in network_dict.get("outlets", [])]
        for oid in outlet_ids:
            idx = next((r for r in self.store.report_index()
                        if r["salon_id"] == oid), None)
            path = Path(idx["path"]) if idx and Path(idx["path"]).exists() else None
            if path is None:
                candidates = sorted(out_dir.glob(f"{oid}_*.json"))
                path = candidates[-1] if candidates else None
            if path:
                try:
                    reports.append(report_from_dict(
                        json.loads(path.read_text(encoding="utf-8"))))
                except (json.JSONDecodeError, OSError, KeyError):
                    continue
        gov = aggregate(reports, mother=network_dict.get("mother", {}))
        gov["run_id"] = run_id
        gov["backend"] = "temporal"
        gov_path = out_dir / \
            f"network_governance_{datetime.now(timezone.utc):%Y-%m-%d}.json"
        out_dir.mkdir(parents=True, exist_ok=True)
        gov_path.write_text(json.dumps(gov, indent=2, ensure_ascii=False),
                            encoding="utf-8")
        self.store.add_task(run_id, "", "governance", "done",
                            f"network avg {gov['health']['average']} · "
                            f"{gov['kpis']['at_risk_outlets']} at risk")
        return {"governance": gov, "governance_path": str(gov_path)}
