"""
动态意图路由：根据用户问题 + 当前状态 + 记忆，决定调用哪个 Agent
支持 Hermes 的 Dynamic Router 模式
"""

import json
from typing import Dict, List, Optional, Any
from enum import Enum


class AgentType(Enum):
    NL2SQL = "nl2sql_agent"
    VISUALIZATION = "visualization_agent"
    DIAGNOSIS = "diagnosis_agent"
    REPORT = "report_agent"
    ALERT = "alert_agent"
    METADATA = "metadata_agent"
    QUALITY = "quality_agent"
    CLASSIFY = "classify_agent"
    LINEAGE = "lineage_agent"
    UNKNOWN = "unknown"


class IntentRouter:
    """
    双层路由：
    1. 技能匹配层：先查 SkillMemory，命中直接走预设 Workflow
    2. 语义路由层：LLM 动态判断意图，选择单 Agent 或多 Agent Pipeline
    """
    
    # 关键词快速映射（兜底）
    KEYWORD_MAP = {
        "查询": AgentType.NL2SQL,
        "多少": AgentType.NL2SQL,
        "统计": AgentType.NL2SQL,
        "SQL": AgentType.NL2SQL,
        "图表": AgentType.VISUALIZATION,
        "画图": AgentType.VISUALIZATION,
        "可视化": AgentType.VISUALIZATION,
        "为什么": AgentType.DIAGNOSIS,
        "原因": AgentType.DIAGNOSIS,
        "归因": AgentType.DIAGNOSIS,
        "分析": AgentType.DIAGNOSIS,
        "报告": AgentType.REPORT,
        "日报": AgentType.REPORT,
        "周报": AgentType.REPORT,
        "月报": AgentType.REPORT,
        "预警": AgentType.ALERT,
        "监控": AgentType.ALERT,
        "报警": AgentType.ALERT,
        "阈值": AgentType.ALERT,
        "元数据": AgentType.METADATA,
        "补全": AgentType.METADATA,
        "打标": AgentType.METADATA,
        "质量": AgentType.QUALITY,
        "规则": AgentType.QUALITY,
        "分级": AgentType.CLASSIFY,
        "分类": AgentType.CLASSIFY,
        "敏感": AgentType.CLASSIFY,
        "脱敏": AgentType.CLASSIFY,
        "血缘": AgentType.LINEAGE,
        "影响": AgentType.LINEAGE,
        "变更": AgentType.LINEAGE,
    }
    
    def __init__(self, llm_client, memory_store):
        self.llm = llm_client
        self.memory = memory_store
    
    async def route(self, query: str, user_id: str, session_id: str,
                   current_state: Optional[Dict] = None) -> Dict[str, Any]:
        """
        主路由入口，返回执行计划
        """
        # 第一层：技能记忆匹配
        skill = self.memory.match_skill(query)
        if skill and skill["success_rate"] > 0.6:
            return {
                "mode": "skill",
                "skill": skill,
                "plan": skill["workflow"],
                "reasoning": f"命中技能记忆 [{skill['skill_name']}]，成功率 {skill['success_rate']:.1%}"
            }
        
        # 第二层：检索用户长期记忆（偏好、常用指标）
        user_memories = self.memory.recall_long_term(user_id, query, top_k=3)
        memory_context = ""
        if user_memories:
            memory_context = "\n用户历史偏好：\n" + "\n".join([
                f"- {m['content']}" for m in user_memories
            ])
        
        # 第三层：LLM 语义路由
        prompt = f"""你是一个企业数据分析平台的意图路由专家。请根据用户问题，判断需要调用哪些 Agent 来完成任务。

可用 Agent 及其能力：
1. nl2sql_agent: 自然语言转 SQL，执行数据查询
2. visualization_agent: 根据数据自动生成图表
3. diagnosis_agent: 深度归因分析，找波动原因，维度下钻
4. report_agent: 生成结构化分析报告（日报/周报/月报）
5. alert_agent: 配置监控预警规则
6. metadata_agent: 自动补全元数据、打业务标签
7. quality_agent: 生成数据质量规则、执行质量检查
8. classify_agent: 数据分级分类、敏感识别
9. lineage_agent: 数据血缘分析、变更影响评估

用户问题：{query}
{memory_context}
当前会话状态：{json.dumps(current_state, ensure_ascii=False) if current_state else '无'}

请输出 JSON 格式：
{{
    "primary_agent": "主 Agent ID",
    "secondary_agents": ["辅助 Agent ID 列表"],
    "execution_mode": "sequential | parallel | conditional",
    "reasoning": "路由理由",
    "estimated_steps": 3
}}

规则：
- 如果问题涉及"为什么下降/上升" → 必须先查询(nl2sql)再诊断(diagnosis)
- 如果问题要求"出图/可视化" → 查询后必须接 visualization
- 如果问题要求"报告" → 查询+可视化+诊断 → 汇总到 report
- 如果问题是治理相关（元数据/质量/分级/血缘）→ 直接走 governance 集群
- 如果用户说"监控这个指标" → 走 alert_agent
"""
        
        response = await self.llm.acomplete(prompt)
        try:
            plan = json.loads(response)
        except:
            # 兜底：关键词匹配
            plan = self._fallback_route(query)
        
        return {
            "mode": "dynamic",
            "plan": plan,
            "user_memories": user_memories,
            "reasoning": plan.get("reasoning", "LLM 语义路由")
        }
    
    def _fallback_route(self, query: str) -> Dict:
        """关键词兜底路由"""
        for keyword, agent_type in self.KEYWORD_MAP.items():
            if keyword in query:
                return {
                    "primary_agent": agent_type.value,
                    "secondary_agents": [],
                    "execution_mode": "sequential",
                    "reasoning": f"关键词匹配: {keyword}",
                    "estimated_steps": 1
                }
        return {
            "primary_agent": AgentType.NL2SQL.value,
            "secondary_agents": [],
            "execution_mode": "sequential",
            "reasoning": "默认走查询",
            "estimated_steps": 1
        }
    
    def build_pipeline(self, plan: Dict, agents_registry: Dict) -> List[Any]:
        """
        根据路由计划构建执行流水线
        """
        pipeline = []
        primary = agents_registry.get(plan["plan"]["primary_agent"])
        if primary:
            pipeline.append(primary)
        
        for sec_id in plan["plan"].get("secondary_agents", []):
            agent = agents_registry.get(sec_id)
            if agent and agent not in pipeline:
                pipeline.append(agent)
        
        return pipeline