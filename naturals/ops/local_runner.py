"""LocalOperationRunner — Temporal-semantics execution without a server.

Guarantees the same activity graph, retries and event stream as the Temporal
backend so the dashboard/MCP cannot tell the difference (only the `backend`
column differs). Used automatically when no Temporal server is reachable.
"""

from __future__ import annotations

import time
from typing import Dict, List, Optional

from salon_gap.engine import SalonGapEngine

from ..accounts import Network
from .pipeline import run_network_governance, run_outlet_pipeline
from .taskstore import TaskStore


class LocalOperationRunner:
    backend = "local"

    def __init__(self, engine: SalonGapEngine, store: TaskStore,
                 concurrency: int = 4):
        self.engine = engine
        self.store = store
        self.concurrency = concurrency

    def run_network(self, network: Network,
                    only: Optional[List[str]] = None) -> Dict:
        return run_network_governance(
            self.engine, network, self.store,
            concurrency=self.concurrency, only=only, backend=self.backend,
        )

    def run_outlet(self, network: Network, outlet_id: str,
                   force_specialists: Optional[List[str]] = None,
                   triggered_by: str = "manual") -> Dict:
        outlet = network.by_id(outlet_id)
        if not outlet:
            raise KeyError(f"outlet '{outlet_id}' not in network")
        run_id = self.store.create_run(
            "summon" if force_specialists else "outlet_run", self.backend,
            detail=outlet_id)
        result = run_outlet_pipeline(self.engine, outlet, self.store, run_id,
                                     force_specialists=force_specialists,
                                     backend=self.backend,
                                     force_triggered_by=triggered_by)
        self.store.finish_run(run_id, "failed" if result.get("error") else "done",
                              detail=str(result.get("health", result.get("error", ""))))
        return {"run_id": run_id, **result}

    def summon(self, network: Network, outlet_id: str, specialist: str,
               reason: str = "manual summon", triggered_by: str = "manual") -> Dict:
        """Summon one specialist sub-agent mid-way into an outlet."""
        started = time.time()
        out = self.run_outlet(network, outlet_id,
                              force_specialists=[specialist],
                              triggered_by=triggered_by)
        out["duration_ms"] = int((time.time() - started) * 1000)
        return out
