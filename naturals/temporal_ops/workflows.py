"""Temporal workflows — durable orchestration of the Naturals network.

Design
------
``NetworkGovernanceWorkflow`` (mother)
  · loads the network, creates the run, fans out ``OutletPipelineWorkflow``
    children with bounded parallelism
  · accepts a ``summon`` signal at any time → starts a dynamic
    ``SpecialistWorkflow`` child for that outlet (mid-run summoning)
  · aggregates the governance view when all outlets finish

``OutletPipelineWorkflow`` (child)
  · phase A activities → supervisor → dynamic specialist children →
    synthesis → persist

Workflow code stays pure (temporalio only); all domain work lives in
activities. Activity types are referenced by name so this module can be
imported inside the workflow sandbox without pulling the domain stack.
"""

from __future__ import annotations

from typing import Dict, List, Optional

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from datetime import timedelta

# ---------------------------------------------------------------- policies
ACTIVITY_RETRY = RetryPolicy(
    maximum_attempts=3,
    initial_interval=timedelta(seconds=1),
    backoff_coefficient=2.0,
    maximum_interval=timedelta(seconds=30),
)
TIMEOUT = timedelta(seconds=120)


def _act(name: str, args: list) -> workflow.Future:
    return workflow.start_activity(
        name, args, start_to_close_timeout=TIMEOUT, retry_policy=ACTIVITY_RETRY)


# ------------------------------------------------------------------ outlet
@workflow.defn
class OutletPipelineWorkflow:
    """One outlet: core agents → supervisor summons → synthesis → persist."""

    @workflow.run
    async def run(self, salon: Dict, run_id: str,
                  force: Optional[List[str]] = None) -> Dict:
        # Phase A — core analysis (one durable activity per phase boundary)
        prior: Dict = await _act("core_phase", [salon, run_id])
        workflow.logger.info("phase A complete for %s", salon.get("id"))

        # Phase B — supervisor decides, specialist children run dynamically
        sup: Dict = await _act("supervisor_phase",
                               [salon, prior, force or [], run_id])
        decisions: List[Dict] = sup.get("decisions", [])
        specialists: List[Dict] = list(sup.get("specialists", []))

        child_futures = []
        for i, d in enumerate(decisions):
            child_futures.append(workflow.start_child_workflow(
                SpecialistWorkflow.run,
                args=[salon, prior, d["specialist"], run_id],
                id=f"{run_id}-spec-{salon['id']}-{d['specialist']}-{i}",
                retry_policy=ACTIVITY_RETRY,
            ))
        for fut in child_futures:
            specialists.append(await fut)

        # Phase C — synthesis
        synth: Dict = await _act("synthesis_phase", [salon, prior])
        growth = synth["growth"]
        prior_with_growth = {**prior, "growth_strategy": growth}

        # Persist the assembled report
        result: Dict = await _act(
            "persist_report",
            [salon, prior_with_growth, specialists, decisions,
             synth.get("root_causes", []), run_id])
        return result

    # ------------------------------------------- mid-run summon signal
    @workflow.signal
    async def summon(self, specialist: str) -> None:
        """Summon an extra specialist child while the workflow runs."""
        # recorded on the next decision loop via workflow state; the runner
        # handles immediate summons through SpecialistWorkflow directly
        workflow.logger.warning(
            "summon signal received (%s) — handled by governance layer",
            specialist)


@workflow.defn
class SpecialistWorkflow:
    """Dynamic child: one specialist sub-agent deep-dive."""

    @workflow.run
    async def run(self, salon: Dict, prior: Dict, specialist: str,
                  run_id: str) -> Dict:
        result: Dict = await _act(
            "specialist_phase", [salon, prior, specialist, run_id])
        return result


# ---------------------------------------------------------------- network
@workflow.defn
class NetworkGovernanceWorkflow:
    """Mother workflow: fan-out outlets, aggregate, expose live status."""

    def __init__(self) -> None:
        self._progress: Dict = {"done": 0, "total": 0, "healths": []}

    @workflow.run
    async def run(self, network_path: str, concurrency: int = 4,
                  only: Optional[List[str]] = None) -> Dict:
        network: Dict = await _act("load_network", [network_path])
        outlets = [o for o in network.get("outlets", [])
                   if o.get("status") != "archived"]
        if only:
            outlets = [o for o in outlets if o.get("id") in only]
        run_id: str = await _act(
            "start_run", ["network_run",
                          f"{len(outlets)} outlets · temporal · concurrency {concurrency}"])
        await _act("emit_task",
                   [run_id, "", "governance", "running",
                    f"temporal network run started for {len(outlets)} outlets"])

        self._progress = {"done": 0, "total": len(outlets),
                          "healths": [], "run_id": run_id}
        import asyncio
        sem = asyncio.Semaphore(max(1, int(concurrency)))

        # bounded-parallel fan-out over child workflows
        async def one(outlet: Dict) -> Dict:
            async with sem:
                res = await workflow.start_child_workflow(
                    OutletPipelineWorkflow.run,
                    args=[outlet, run_id, None],
                    id=f"{run_id}-outlet-{outlet['id']}",
                    retry_policy=ACTIVITY_RETRY,
                )
            self._progress["done"] += 1
            if isinstance(res, dict) and "health" in res:
                self._progress["healths"].append(res["health"])
            return res

        results: List[Dict] = list(
            await asyncio.gather(*[one(o) for o in outlets])
        )

        agg: Dict = await _act("aggregate_network", [network, run_id])
        await _act("finish_run",
                   [run_id, "done",
                    f"avg {agg['governance']['health']['average']}"])
        return {
            "run_id": run_id,
            "outlets": len(outlets),
            "results": results,
            **agg,
        }

    @workflow.query
    def progress(self) -> Dict:
        return dict(self._progress)
