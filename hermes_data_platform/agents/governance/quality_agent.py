"""质量规则 Agent。"""
from __future__ import annotations

from typing import Any

from ..base_agent import BaseAgent


class QualityAgent(BaseAgent):
    name = "governance.quality"

    async def execute(self, payload: dict[str, Any]) -> dict[str, Any]:
        return {"agent": self.name, "rules": []}
