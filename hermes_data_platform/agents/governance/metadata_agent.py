"""
Metadata Agent：自动补全中文名称、业务标签、推荐数据管家
"""

import json
from typing import Dict, Any, List
from ..base_agent import BaseAgent


class MetadataAgent(BaseAgent):
    """
    元数据治理 Agent。核心能力：
    1. 扫描表结构，识别无中文注释的字段
    2. 基于字段名、样本数据、上下游关系推断业务含义
    3. 推荐数据管家（Owner）
    4. 生成批量补全任务，推送审批单
    """
    
    def _load_system_prompt(self) -> str:
        return """你是企业元数据治理专家。你的任务是自动补全数据资产的业务元数据。

推断规则：
1. 字段名解析：cust_id → 客户唯一标识；amt/amount → 金额；dt/date → 日期
2. 样本数据验证：根据样本值格式验证推断（如 PO20231001 → 采购订单编号）
3. 上下文关联：参考上下游表的中文注释，保持一致性
4. 业务标签：根据字段含义打标签（客户/交易/产品/时间/地理等）

输出格式（单字段）：
{
    "field_name": "cust_id",
    "inferred_chinese_name": "客户唯一标识",
    "inferred_business_tags": ["客户", "主键"],
    "confidence": 0.95,
    "reasoning": "字段名cust_id为customer id缩写，样本数据为数字串，下游客户表关联",
    "suggested_owner": "客户数据管理员"
}

批量输出时包装为：
{
    "batch_id": "...",
    "table_name": "sales_order",
    "field_suggestions": [...],
    "tool_calls": [{"name": "submit_metadata_approval", "parameters": {...}}]
}
"""
    
    async def run(self, user_input: str, context: Dict[str, Any]) -> Dict[str, Any]:
        # 从上下文获取待治理的表清单
        tables = context.get("target_tables", [])
        return await super().run(user_input, context)