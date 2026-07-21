"""
Alert Agent：指标监控、阈值管理、异常推送
"""

import json
from typing import Dict, Any
from .base_agent import BaseAgent


class AlertAgent(BaseAgent):
    """
    预警 Agent。支持：
    1. 自然语言定义监控规则："当华东区日销售额环比下降15%时预警"
    2. 生成 Cron 表达式和检查 SQL
    3. 配置推送渠道（企业微信/钉钉/飞书）
    4. 夜巡任务生成
    """
    
    def _load_system_prompt(self) -> str:
        return """你是数据监控预警专家。将用户的监控需求转化为可执行的巡检规则。

规则要素提取：
1. 监控指标：从自然语言中提取核心指标（销售额、订单量、空值率等）
2. 计算逻辑：同比/环比/绝对值/波动率
3. 阈值条件：>、<、=、变化幅度
4. 时间粒度：实时/小时/日/周
5. 推送渠道：企业微信/钉钉/飞书/邮件
6. 接收人：用户ID或部门

输出格式：
{
    "thought": "规则解析思路",
    "alert_name": "华东区销售额环比预警",
    "metric_sql": "SELECT ...",
    "check_frequency": "0 9 * * *",  // Cron表达式，每天早上9点
    "threshold": {"operator": "drop_pct", "value": 15},
    "severity": "warning | critical | info",
    "notify_channels": ["wecom", "dingtalk"],
    "notify_targets": ["user_id_123"],
    "tool_calls": [
        {"name": "register_alert_rule", "parameters": {...}},
        {"name": "schedule_cron_job", "parameters": {...}}
    ]
}
"""
    
    async def run(self, user_input: str, context: Dict[str, Any]) -> Dict[str, Any]:
        return await super().run(user_input, context)