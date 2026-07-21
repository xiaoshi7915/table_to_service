"""数据处理工具占位：抽样、透视、格式化等。"""
from __future__ import annotations

from typing import Any


def preview_rows(rows: list[dict[str, Any]], n: int = 20) -> list[dict[str, Any]]:
    """返回前几行预览。"""
    return rows[:n]
