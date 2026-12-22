"""Temporal worker — registers workflows + activities on a task queue."""

from __future__ import annotations

import asyncio

from temporalio.client import Client
from temporalio.worker import Worker

from salon_gap.engine import SalonGapEngine

from ..ops.taskstore import TaskStore
from .activities import ActivityHarness
from .workflows import (
    NetworkGovernanceWorkflow,
    OutletPipelineWorkflow,
    SpecialistWorkflow,
)

TASK_QUEUE = "naturals-governance"


async def run_worker(client: Client, engine: SalonGapEngine, store: TaskStore,
                     task_queue: str = TASK_QUEUE) -> None:
    harness = ActivityHarness(engine, store)
    worker = Worker(
        client,
        task_queue=task_queue,
        workflows=[
            NetworkGovernanceWorkflow,
            OutletPipelineWorkflow,
            SpecialistWorkflow,
        ],
        activities=[
            harness.load_network,
            harness.start_run,
            harness.finish_run,
            harness.emit_task,
            harness.core_phase,
            harness.supervisor_phase,
            harness.specialist_phase,
            harness.synthesis_phase,
            harness.persist_report,
            harness.aggregate_network,
        ],
    )
    await worker.run()


def start_worker_thread(client: Client, engine: SalonGapEngine, store: TaskStore,
                        task_queue: str = TASK_QUEUE):
    """Run the worker on a background thread (used by the runner/dashboard)."""
    import threading

    def _target() -> None:
        asyncio.run(run_worker(client, engine, store, task_queue))

    t = threading.Thread(target=_target, name="temporal-worker", daemon=True)
    t.start()
    return t
