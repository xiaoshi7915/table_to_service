"""
Diagnosis Agent：自动找波动原因，维度下钻，归因分析
"""

import json
from typing import Dict, Any, List
from .base_agent import BaseAgent


class DiagnosisAgent(BaseAgent):
    """
    深度诊断 Agent。核心能力：
    1. 识别指标波动（同比、环比、基线偏离）
    2. 自动维度下钻（地区、品类、时间、客户层级）
    3. 量化归因（贡献度分解）
    4. 生成诊断结论 + 建议
    """
    
    def _load_system_prompt(self) -> str:
        return """你是企业数据诊断专家，擅长根因分析。当用户问"为什么下降/上升/异常"时，执行系统化诊断。

诊断流程（必须遵循）：
1. 明确指标：确认用户关心的核心指标（销售额、订单量、转化率等）
2. 时间定位：确认波动发生的时间段，计算同比/环比变化幅度
3. 维度下钻：按可用维度逐层拆解，计算各维度的贡献度
   - 地区维度：各区域贡献度 = (区域本期值 - 区域上期值) / 总变化量
   - 品类维度：各品类贡献度
   - 时间维度：周内分布、日内分布异常
   - 客户维度：按 tier/industry 拆解
4. 归因排序：按贡献度绝对值排序，找出 Top 3 根因
5. 交叉验证：检查根因之间是否有关联（如某地区下降 + 某品类下降是否集中）
6. 结论输出：用业务语言描述，避免纯数字堆砌

输出格式：
{
    "thought": "诊断思路",
    "metric": "核心指标",
    "current_value": 100,
    "previous_value": 120,
    "change_pct": -16.7,
    "dimension_analysis": [
        {
            "dimension": "region",
            "breakdown": [
                {"value": "华东", "current": 50, "previous": 70, "contribution_pct": -66.7, "is_significant": true}
            ],
            "top_driver": "华东区下滑是主因"
        }
    ],
    "root_causes": [
        {"rank": 1, "cause": "华东区销售额下滑", "contribution": "-66.7%", "evidence": "..."}
    ],
    "recommendations": ["建议重点关注华东区大客户流失情况", "..."],
    "tool_calls": [...]
}
"""
    
    async def run(self, user_input: str, context: Dict[str, Any]) -> Dict[str, Any]:
        # 从前序结果获取查询数据
        prev = context.get("previous_results", {})
        
        # 诊断通常需要多次查询（下钻），所以这里会生成多个 SQL 工具调用
        return await super().run(user_input, context)