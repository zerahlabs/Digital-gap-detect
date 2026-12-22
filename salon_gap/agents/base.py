"""Sub-agent framework.

Every sub-agent:

  * has a stable ``name`` / ``version``
  * receives shared ``Context`` (salon + fetcher + prior results)
  * returns an ``AgentResult`` envelope (findings + gaps + optional score)
"""

from __future__ import annotations

import abc
from dataclasses import dataclass, field
from typing import Dict

from ..collectors.fetcher import Fetcher
from ..models import AgentResult, Salon


@dataclass
class Context:
    """Shared state threaded through the agent pipeline."""

    salon: Salon
    fetcher: Fetcher
    prior: Dict[str, AgentResult] = field(default_factory=dict)
    offline: bool = True

    def remember(self, result: AgentResult) -> None:
        self.prior[result.agent] = result

    def prior_findings(self, agent: str) -> dict:
        res = self.prior.get(agent)
        return res.findings if res else {}


class SubAgent(abc.ABC):
    name: str = "base"
    version: str = "1.0.0"

    @abc.abstractmethod
    def run(self, ctx: Context) -> AgentResult:
        """Execute the agent and return its result envelope."""

    def _result(self, **kwargs) -> AgentResult:
        return AgentResult(agent=self.name, version=self.version, **kwargs)
