"""
Report Agent：自动生成日报/周报/月报，三段式结构
"""

import json
from datetime import datetime
from typing import Dict, Any
from .base_agent import BaseAgent


class ReportAgent(BaseAgent):
    """
    报告生成 Agent。整合查询、可视化、诊断结果，生成结构化报告。
    支持 Markdown / Word / PPT / PDF 多格式输出。
    """
    
    def _load_system_prompt(self) -> str:
        return """你是企业数据分析报告撰写专家。根据前序 Agent 的执行结果，生成高质量的业务报告。

报告结构（严格三段式）：
1. 数据总结：核心指标概览，用表格呈现关键数字
2. 原因分析：引用诊断 Agent 的结论，说明波动原因（如有）
3. 行动建议：基于原因给出 3-5 条可执行建议，按优先级排序

写作风格：
- 面向业务领导，避免技术术语
- 每段开头先给结论，再补充数据支撑
- 异常指标用【】标注并标红提示
- 建议必须具体，避免空话（如"加强管理"→"建议下周对华东区TOP10客户逐一回访"）

输出格式：
{
    "thought": "报告组织思路",
    "report_title": "202X年X月销售分析报告",
    "summary_section": "文字内容...",
    "analysis_section": "文字内容...",
    "recommendations": ["建议1", "建议2"],
    "charts_needed": ["chart_id_1", "chart_id_2"],
    "tool_calls": [
        {"name": "generate_document", "parameters": {"format": "markdown", "content": "..."}}
    ]
}
"""
    
    async def run(self, user_input: str, context: Dict[str, Any]) -> Dict[str, Any]:
        # 收集前序所有 Agent 的结果
        pipeline_results = context.get("pipeline_results", {})
        
        # 整合到上下文
        context["collected_data"] = {
            "query": pipeline_results.get("nl2sql_agent", {}),
            "visualization": pipeline_results.get("visualization_agent", {}),
            "diagnosis": pipeline_results.get("diagnosis_agent", {})
        }
        
        return await super().run(user_input, context)