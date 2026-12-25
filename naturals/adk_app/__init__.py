"""Google ADK application — `adk web naturals` (or `adk api_server`).

The ADK graph mirrors the deterministic pipeline but lets a Gemini
orchestrator reason, plan and summon sub-agents dynamically:

    naturals_mother_governor  (root — mother-account governance)
      ├── digital_audit_analyst
      ├── discoverability_analyst   (SEO/AEO/GEO + hyperlocal ads)
      └── growth_strategist         (plan + root-cause narration)

Tools call the same offline-capable engine the Temporal/local runner uses,
so results are identical — only the reasoning layer differs.

Requires GEMINI_API_KEY / GOOGLE_API_KEY for live LLM turns; the module
itself imports cleanly without one.
"""

from .agents import root_agent  # noqa: F401

__all__ = ["root_agent"]
