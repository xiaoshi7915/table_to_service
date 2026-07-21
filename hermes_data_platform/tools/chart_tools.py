"""图表生成工具占位：输出 ECharts 等 specs。"""
from __future__ import annotations

from typing import Any


def build_chart_spec(chart_type: str, data: list[dict[str, Any]]) -> dict[str, Any]:
    """根据类型与tabular数据拼装图表描述。"""
    return {"type": chart_type, "dataset": data}
