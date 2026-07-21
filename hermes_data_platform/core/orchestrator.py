"""
主编排器：协调多 Agent 执行，管理状态机，处理人机协同审批
"""

import json
import asyncio
from typing import Dict, Any, List, Optional
from datetime import datetime

from core.memory import TripleMemoryStore
from core.router import IntentRouter
from agents.nl2sql_agent import NL2SQLAgent
from agents.visualization_agent import VisualizationAgent
from agents.diagnosis_agent import DiagnosisAgent
from agents.report_agent import ReportAgent
from agents.alert_agent import AlertAgent
from agents.governance.metadata_agent import MetadataAgent


class DataPlatformOrchestrator:
    """
    平台核心编排器。职责：
    1. 接收用户请求，路由到正确 Agent 或 Agent Pipeline
    2. 管理多 Agent 执行顺序（串行/并行/条件分支）
    3. 处理人机协同审批节点（如治理任务确认）
    4. 收集执行结果，统一输出
    5. 触发自进化（技能沉淀）
    """
    
    def __init__(self, llm_client):
        self.llm = llm_client
        self.memory = TripleMemoryStore(db_path="platform_memory.db")
        self.router = IntentRouter(llm_client, self.memory)
        
        # Agent 注册表
        self.agents = {
            "nl2sql_agent": NL2SQLAgent("nl2sql", "数据查询", llm_client, self.memory),
            "visualization_agent": VisualizationAgent("viz", "可视化", llm_client, self.memory),
            "diagnosis_agent": DiagnosisAgent("diag", "诊断分析", llm_client, self.memory),
            "report_agent": ReportAgent("report", "报告生成", llm_client, self.memory),
            "alert_agent": AlertAgent("alert", "预警监控", llm_client, self.memory),
            "metadata_agent": MetadataAgent("meta", "元数据治理", llm_client, self.memory),
            # ... 其他 Agent
        }
    
    async def process(self, user_input: str, user_id: str, session_id: str,
                     requires_approval: bool = False) -> Dict[str, Any]:
        """
        主处理入口
        """
        start_time = datetime.now()
        
        # 1. 保存用户输入到短期记忆
        self.memory.save_short_term(session_id, user_id, "user", user_input)
        
        # 2. 意图路由
        route_result = await self.router.route(user_input, user_id, session_id)
        
        # 3. 构建执行计划
        execution_plan = route_result["plan"]
        mode = route_result["mode"]
        
        # 4. 执行
        if mode == "skill":
            # 走预设技能流程
            results = await self._execute_skill_workflow(
                execution_plan["workflow"], user_input, user_id, session_id
            )
        else:
            # 动态路由
            pipeline = self.router.build_pipeline(route_result, self.agents)
            results = await self._execute_pipeline(
                pipeline, user_input, user_id, session_id, execution_plan
            )
        
        # 5. 检查是否需要审批（治理类任务）
        if requires_approval or self._needs_approval(results):
            results["status"] = "pending_approval"
            results["approval_ticket"] = self._generate_approval_ticket(results)
            return results
        
        # 6. 自进化评估
        await self._evolution_check(route_result, results, user_id)
        
        # 7. 组装最终输出
        elapsed = (datetime.now() - start_time).total_seconds()
        return {
            "status": "success",
            "mode": mode,
            "reasoning": route_result.get("reasoning", ""),
            "results": results,
            "elapsed_seconds": elapsed,
            "session_id": session_id
        }
    
    async def _execute_pipeline(self, agents: List, user_input: str, 
                                user_id: str, session_id: str, plan: Dict) -> Dict[str, Any]:
        """执行 Agent 流水线"""
        pipeline_results = {}
        context = {
            "user_id": user_id,
            "session_id": session_id,
            "previous_results": None,
            "pipeline_results": pipeline_results
        }
        
        execution_mode = plan.get("execution_mode", "sequential")
        
        if execution_mode == "sequential":
            for agent in agents:
                result = await agent.run(user_input, context)
                pipeline_results[agent.agent_id] = result
                context["previous_results"] = result
                context["pipeline_results"] = pipeline_results
                
                # 如果是查询 Agent，提取数据给后续 Agent
                if agent.agent_id == "nl2sql" and result.get("type") == "tool_execution":
                    # 从 tool_calls 中提取 data
                    for tc in result.get("tool_calls", []):
                        if tc.get("status") == "success":
                            context["query_data"] = tc["result"]
        
        elif execution_mode == "parallel":
            # 并行执行（如同时查询多个指标）
            tasks = [agent.run(user_input, context.copy()) for agent in agents]
            parallel_results = await asyncio.gather(*tasks, return_exceptions=True)
            for agent, result in zip(agents, parallel_results):
                if isinstance(result, Exception):
                    pipeline_results[agent.agent_id] = {"error": str(result)}
                else:
                    pipeline_results[agent.agent_id] = result
        
        return pipeline_results
    
    async def _execute_skill_workflow(self, workflow: Dict, user_input: str,
                                      user_id: str, session_id: str) -> Dict[str, Any]:
        """执行预设技能工作流"""
        results = {}
        context = {"user_id": user_id, "session_id": session_id}
        
        for step in workflow.get("steps", []):
            agent_id = step.get("agent")
            agent = self.agents.get(agent_id)
            if not agent:
                continue
            
            step_input = step.get("prompt_template", user_input)
            result = await agent.run(step_input, context)
            results[agent_id] = result
            context["previous_results"] = result
            
            # 如果步骤间有依赖数据传递
            if "output_key" in step:
                context[step["output_key"]] = result
        
        return results
    
    def _needs_approval(self, results: Dict) -> bool:
        """判断是否需要人工审批（治理类操作必须审批）"""
        # 元数据修改、质量规则发布、分级分类变更等需要审批
        for key, val in results.items():
            if isinstance(val, dict) and val.get("type") == "governance_task":
                return True
        return False
    
    def _generate_approval_ticket(self, results: Dict) -> Dict:
        """生成结构化审批单（对标 Datablau DIG 审批单设计）"""
        return {
            "ticket_id": f"APV-{datetime.now().strftime('%Y%m%d%H%M%S')}",
            "created_at": datetime.now().isoformat(),
            "items": results,
            "ai_reasoning": results.get("reasoning", ""),
            "actions": ["approve", "reject", "modify"],
            "expiry_hours": 72
        }
    
    async def _evolution_check(self, route_result: Dict, results: Dict, user_id: str):
        """
        自进化检查：如果执行成功且模式新颖，提示沉淀为技能
        """
        # 简化逻辑：连续成功 3 次的同类问题，自动生成技能建议
        # 实际应由更复杂的模式识别触发
        pass
    
    async def approve_task(self, ticket_id: str, decision: str, 
                          modifications: Optional[Dict] = None) -> Dict:
        """
        人工审批回调。用户确认/拒绝/修改 AI 建议后执行
        """
        # 根据 decision 执行或回滚
        # 将人工修改反馈到长期记忆（纠正 AI 偏差）
        if modifications:
            self.memory.save_long_term(
                user_id="system",
                category="human_feedback",
                content={
                    "ticket_id": ticket_id,
                    "original": modifications.get("original"),
                    "corrected": modifications.get("corrected"),
                    "reason": modifications.get("reason")
                },
                confidence=0.9
            )
        
        return {"ticket_id": ticket_id, "status": "executed" if decision == "approve" else "rejected"}