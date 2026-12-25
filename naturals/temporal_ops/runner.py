"""Operations runner CLI — Temporal-first with local fallback.

    python -m naturals.temporal_ops.runner                       # auto-detect
    python -m naturals.temporal_ops.runner --backend temporal    # require server
    python -m naturals.temporal_ops.runner --backend local       # in-process
    python -m naturals.temporal_ops.runner --only glow-outlet-1  # subset

Backend selection (auto):
  1. try to connect to TEMPORAL_ADDRESS (default 127.0.0.1:7233) within 2s
  2. if reachable  → run the real Temporal workflows (worker + client)
  3. if not        → LocalOperationRunner executing the identical graph
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import time
from typing import Optional

from salon_gap.engine import SalonGapEngine

from ..accounts import Network
from ..ops.local_runner import LocalOperationRunner
from ..ops.taskstore import TaskStore

BANNER = """
╔══════════════════════════════════════════════════════════════╗
║   NATURALS · DIGITAL GOVERNANCE OPS — network run           ║
╚══════════════════════════════════════════════════════════════╝"""


async def _probe(address: str, timeout: float = 2.0):
    """Return a connected Client or None (single event-loop safe)."""
    try:
        from temporalio.client import Client
        host, _, port = address.partition(":")
        return await asyncio.wait_for(
            Client.connect(host, int(port or 7233)), timeout=timeout)
    except Exception:
        return None


async def _temporal_run_async(address: str, network: Network,
                              engine: SalonGapEngine, store: TaskStore,
                              concurrency: int, only: Optional[list]) -> dict:
    """Connect, run worker + workflow in one loop, stream progress."""
    from temporalio.client import Client
    from temporalio.worker import Worker

    from .activities import ActivityHarness
    from .workflows import (
        NetworkGovernanceWorkflow,
        OutletPipelineWorkflow,
        SpecialistWorkflow,
    )
    from .worker import TASK_QUEUE

    host, _, port = address.partition(":")
    client = await Client.connect(host, int(port or 7233))
    harness = ActivityHarness(engine, store)
    worker = Worker(
        client,
        task_queue=TASK_QUEUE,
        workflows=[NetworkGovernanceWorkflow, OutletPipelineWorkflow,
                   SpecialistWorkflow],
        activities=[harness.load_network, harness.start_run, harness.finish_run,
                    harness.emit_task, harness.core_phase,
                    harness.supervisor_phase, harness.specialist_phase,
                    harness.synthesis_phase, harness.persist_report,
                    harness.aggregate_network],
    )
    async with worker:
        handle = await client.start_workflow(
            NetworkGovernanceWorkflow.run,
            args=[str(network.source_path), concurrency, only],
            id=f"naturals-gov-{int(time.time())}",
            task_queue=TASK_QUEUE,
        )
        print(f"  ⧉ workflow started: {handle.id}")
        last = -1
        while True:
            try:
                snap = await handle.query("progress")
                done = snap.get("done", 0)
                if done != last:
                    last = done
                    print(f"  … {done}/{snap.get('total', '?')} outlets complete")
            except Exception:
                pass
            try:
                from temporalio.client import WorkflowExecutionStatus
                desc = await handle.describe()
                if desc.status == WorkflowExecutionStatus.COMPLETED:
                    break
                if desc.status in (WorkflowExecutionStatus.FAILED,
                                   WorkflowExecutionStatus.TERMINATED,
                                   WorkflowExecutionStatus.CANCELED):
                    raise RuntimeError(f"workflow {desc.status.name}")
            except RuntimeError:
                raise
            except Exception:
                pass
            await asyncio.sleep(1.0)
        return await handle.result()


def run_temporal(address: str, network: Network, engine: SalonGapEngine,
                 store: TaskStore, concurrency: int,
                 only: Optional[list]) -> dict:
    """Submit the NetworkGovernanceWorkflow and stream progress."""
    return asyncio.run(_temporal_run_async(address, network, engine, store,
                                           concurrency, only))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(
        prog="naturals-ops",
        description="Run the Naturals network governance pipeline "
                    "(Temporal-first, local fallback).")
    p.add_argument("--network", default="data/naturals_network.json")
    p.add_argument("--backend", choices=["auto", "temporal", "local"],
                   default="auto")
    p.add_argument("--address", default="127.0.0.1:7233",
                   help="Temporal address (env: TEMPORAL_ADDRESS)")
    p.add_argument("--concurrency", type=int, default=4)
    p.add_argument("--only", nargs="*", default=None,
                   help="restrict to specific outlet ids")
    p.add_argument("--fixture-root", default="data/fixtures")
    p.add_argument("--out", default="output")
    p.add_argument("--db", default="output/state.db")
    p.add_argument("--live", action="store_true")
    args = p.parse_args(argv)

    import os
    address = os.environ.get("TEMPORAL_ADDRESS", args.address)

    network = Network.load(args.network)
    engine = SalonGapEngine(fixture_root=args.fixture_root, live=args.live,
                            output_dir=args.out)
    store = TaskStore(args.db)

    print(BANNER)
    print(f"  mother     : {network.mother.name} "
          f"({network.mother.total_outlets}+ outlets, {len(network.outlets)} onboarded)")
    print(f"  outlets    : {', '.join(o.id for o in network.outlets[:6])}"
          f"{' …' if len(network.outlets) > 6 else ''}")

    backend = args.backend
    probed = False
    if backend in ("auto", "temporal"):
        probed = asyncio.run(_probe(address)) is not None
        if probed:
            backend = "temporal"
        elif backend == "temporal":
            print(f"  ✗ cannot reach Temporal at {address}.", file=sys.stderr)
            print("    start one with:  temporal server start-dev", file=sys.stderr)
            return 2
        else:
            backend = "local"

    print(f"  backend    : {backend}"
          + ("  (Temporal)" if backend == "temporal"
             else "  (LocalOperationRunner — identical activity graph; "
                  "start `temporal server start-dev` for durable execution)"))
    print()

    started = time.time()
    if backend == "temporal":
        result = run_temporal(address, network, engine, store,
                              args.concurrency, args.only)
        gov = result.get("governance", {})
        run_id = result.get("run_id", "?")
    else:
        runner = LocalOperationRunner(engine, store, concurrency=args.concurrency)
        result = runner.run_network(network, only=args.only)
        gov = result["governance"]
        run_id = result["run_id"]

    elapsed = round(time.time() - started, 1)
    h = gov.get("health", {})
    k = gov.get("kpis", {})
    print("=" * 62)
    print(f"  run {run_id}  ·  backend {backend}  ·  {elapsed}s")
    print(f"  outlets analysed : {gov.get('outlets_analysed')}")
    print(f"  network health   : {h.get('average')}/100 "
          f"(median {h.get('median')}, best {h.get('best')}, worst {h.get('worst')})")
    print(f"  distribution     : {h.get('distribution')}")
    print(f"  critical gaps    : {k.get('critical_gaps')}   "
          f"at-risk outlets: {k.get('at_risk_outlets')}")
    print(f"  systemic issues  : {k.get('systemic_issues')} network-wide")
    print(f"  governance file  : {result.get('governance_path')}")
    if gov.get("errors"):
        print(f"  ⚠ errors: {len(gov['errors'])}")
        for e in gov["errors"][:5]:
            print(f"    - {e['salon_id']}: {e.get('error')}")
    print("=" * 62)
    print("  dashboard: python -m naturals.dashboard.server  → http://localhost:8080")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
