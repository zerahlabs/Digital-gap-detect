"""Temporal operations layer.

Durable execution of the Naturals governance pipeline:

    NetworkGovernanceWorkflow (mother)
      └── OutletPipelineWorkflow × N (children, bounded parallelism)
            ├── phase A activities (audit · discoverability · ads)
            ├── supervisor_decide activity
            ├── SpecialistWorkflow × M (dynamic child workflows — mid-run summons)
            └── synthesis activities (growth · root cause · persist)

    Signals : NetworkGovernanceWorkflow.summon(outlet_id, specialist)
    Queries : workflow status / progress

Run with any Temporal server (`temporal server start-dev`, Temporal Cloud);
if none is reachable the runner falls back to LocalOperationRunner which
executes the identical activity graph in-process.
"""

from .workflows import NetworkGovernanceWorkflow, OutletPipelineWorkflow, SpecialistWorkflow  # noqa: F401

__all__ = ["NetworkGovernanceWorkflow", "OutletPipelineWorkflow", "SpecialistWorkflow"]
