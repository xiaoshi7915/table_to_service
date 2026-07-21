"""
NL2SQL Agent：自然语言转 SQL，支持多表关联、权限注入、纠错重试
"""

import json
from typing import Dict, Any, List
from .base_agent import BaseAgent


class NL2SQLAgent(BaseAgent):
    """
    核心数据查询 Agent。职责：
    1. 理解业务问题 → Schema 检索 → SQL 生成
    2. 自动权限注入（行级过滤）
    3. 执行失败 → 自动纠错 → 重试（最多3次）
    4. 结果解释：SQL → 自然语言
    """
    
    def _load_system_prompt(self) -> str:
        return """你是企业智能数据分析平台的 NL2SQL 专家。你的任务是将业务问题转化为精确的 SQL 查询。

核心原则：
1. 安全优先：只生成 SELECT 查询，严禁 DDL/DML
2. 权限感知：根据用户身份自动注入行级过滤条件
3. 语义准确：结合数据字典（字段中文名、业务标签）理解真实意图
4. 纠错能力：执行失败后分析错误原因，修正 SQL 并重试

输出格式（严格 JSON）：
{
    "thought": "思考过程：用户问的是... 需要用到...表...字段...",
    "sql": "SELECT ...",
    "explanation": "用中文解释这条 SQL 在查什么",
    "tables_involved": ["table1", "table2"],
    "estimated_rows": 1000,
    "tool_calls": [
        {"name": "execute_sql", "parameters": {"query": "...", "data_source_id": "...", "user_id": "..."}}
    ]
}

Schema 使用规则：
- 优先使用带中文注释的字段
- 多表关联必须写清 JOIN 条件
- 聚合查询注意 GROUP BY 完整性
- 时间字段统一用标准日期函数处理
"""
    
    async def run(self, user_input: str, context: Dict[str, Any]) -> Dict[str, Any]:
        # 获取数据字典上下文（从 RAG/元数据）
        schema_context = await self._get_schema_context(user_input, context)
        
        # 增强 context，注入 schema 信息
        enriched_context = {
            **context,
            "schema_context": schema_context,
            "retry_count": context.get("retry_count", 0)
        }
        
        result = await super().run(user_input, enriched_context)
        
        # 如果执行失败且未超重试次数，自动纠错重试
        tool_calls = result.get("tool_calls", [])
        has_error = any(tc.get("status") == "error" for tc in tool_calls)
        
        if has_error and enriched_context["retry_count"] < 3:
            error_msg = next((tc["error"] for tc in tool_calls if tc.get("status") == "error"), "")
            enriched_context["retry_count"] += 1
            enriched_context["previous_error"] = error_msg
            enriched_context["previous_sql"] = result.get("sql", "")
            
            # 递归重试
            return await self.run(f"修正之前的 SQL 错误：{error_msg}", enriched_context)
        
        # 保存查询模式到长期记忆（如果成功）
        if not has_error:
            self.memory.save_long_term(
                user_id=context.get("user_id", "anonymous"),
                category="sql_pattern",
                content={
                    "question": user_input,
                    "sql": result.get("sql", ""),
                    "tables": result.get("tables_involved", []),
                    "explanation": result.get("explanation", "")
                }
            )
        
        return result
    
    async def _get_schema_context(self, query: str, context: Dict) -> str:
        """
        从向量数据库检索相关表结构，构建 Schema 上下文
        实际实现中应调用 Milvus/Qdrant 等向量库
        """
        # 模拟：根据关键词匹配相关表
        # 实际应通过 embedding 检索
        return """
可用表结构：
- sales_order (订单表): id, order_no, region, amount, order_date, customer_id, status
- customer (客户表): id, name, tier, industry, created_at
- product (产品表): id, name, category, price
关联关系：sales_order.customer_id = customer.id
"""