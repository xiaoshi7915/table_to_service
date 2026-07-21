"""分级分类 Agent。"""
from __future__ import annotations

from typing import Any

from ..base_agent import BaseAgent


class ClassifyAgent(BaseAgent):
    name = "governance.classify"

    async def execute(self, payload: dict[str, Any]) -> dict[str, Any]:
        return {"agent": self.name, "labels": []}
