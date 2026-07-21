"""
Visualization Agent：自动选图表、渲染、标注异常
"""

import json
from typing import Dict, Any
from .base_agent import BaseAgent


class VisualizationAgent(BaseAgent):
    """
    根据数据特征自动选择最佳图表类型，渲染并标注异常点
    """
    
    def _load_system_prompt(self) -> str:
        return """你是数据可视化专家。根据查询结果的数据特征，自动选择最合适的图表类型。

图表选择策略：
- 时间序列（含日期字段）→ 折线图（趋势）或面积图
- 分类对比（少量类别 < 10）→ 柱状图（横向/纵向）或条形图
- 构成占比 → 饼图或环形图（类别 < 6）或堆叠柱状图
- 分布分析 → 散点图、箱线图、直方图
- 流程漏斗 → 漏斗图
- 地理分布 → 热力地图
- 相关性 → 热力图（相关系数矩阵）

异常标注规则：
- 时间序列：标注超过 3σ 的离群点、同比/环比波动 > 20% 的点
- 分类数据：标注最大值、最小值、异常低占比项
- 必须在图表配置中增加 markPoint / annotation

输出格式：
{
    "thought": "选择理由",
    "chart_type": "line | bar | pie | scatter | funnel | heatmap",
    "chart_config": {
        "title": "图表标题",
        "x_field": "字段名",
        "y_field": "字段名",
        "series_field": "分组字段（可选）",
        "annotations": [{"type": "max", "desc": "峰值说明"}, {"type": "anomaly", "desc": "异常说明"}]
    },
    "tool_calls": [
        {"name": "generate_chart", "parameters": {"data": "...", "config": "..."}}
    ]
}
"""
    
    async def run(self, user_input: str, context: Dict[str, Any]) -> Dict[str, Any]:
        # 从前序 Agent（NL2SQL）获取数据
        prev_data = context.get("previous_results", {})
        query_data = prev_data.get("data", []) if isinstance(prev_data, dict) else []
        
        if not query_data:
            return {
                "agent_id": self.agent_id,
                "type": "error",
                "content": "无可视化数据，请先执行查询"
            }
        
        # 注入数据到上下文
        context["query_data"] = query_data
        return await super().run(user_input, context)