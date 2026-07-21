"""血缘影响 Agent。"""
from __future__ import annotations

from typing import Any

from ..base_agent import BaseAgent


class LineageAgent(BaseAgent):
    name = "governance.lineage"

    async def execute(self, payload: dict[str, Any]) -> dict[str, Any]:
        return {"agent": self.name, "impact": {}}
