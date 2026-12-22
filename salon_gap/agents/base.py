"""Sub-agent framework.

Every sub-agent:

  * has a stable ``name`` / ``version``
  * receives shared ``Context`` (salon + fetcher + prior results)
  * returns an ``AgentResult`` envelope (findings + gaps + optional score)
"""

from __future__ import annotations

import abc
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, Optional

from ..collectors.fetcher import Fetcher
from ..models import AgentResult, Salon

# emit(agent, status, detail) — streamed to the operations layer (Temporal
# activities / local runner / MCP / dashboard SSE)
EmitFn = Callable[[str, str, str], None]


def _noop_emit(agent: str, status: str, detail: str) -> None:  # pragma: no cover
    pass


@dataclass
class Context:
    """Shared state threaded through the agent pipeline."""

    salon: Salon
    fetcher: Fetcher
    prior: Dict[str, AgentResult] = field(default_factory=dict)
    offline: bool = True
    fixture_path: Optional[Path] = None
    shared_fixture_path: Optional[Path] = None
    emit: EmitFn = _noop_emit

    def remember(self, result: AgentResult) -> None:
        self.prior[result.agent] = result

    def prior_findings(self, agent: str) -> dict:
        res = self.prior.get(agent)
        return res.findings if res else {}

    def event(self, agent: str, status: str, detail: str = "") -> None:
        try:
            self.emit(agent, status, detail)
        except Exception:
            pass


class SubAgent(abc.ABC):
    name: str = "base"
    version: str = "1.0.0"

    @abc.abstractmethod
    def run(self, ctx: Context) -> AgentResult:
        """Execute the agent and return its result envelope."""

    def _result(self, **kwargs) -> AgentResult:
        return AgentResult(agent=self.name, version=self.version, **kwargs)
