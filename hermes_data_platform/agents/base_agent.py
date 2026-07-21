"""
Hermes Agent 基类，封装记忆读写、工具调用、自进化反馈
"""

from abc import ABC, abstractmethod
from typing import Dict, List, Any, Optional
import json


class BaseAgent(ABC):
    """
    所有专业 Agent 的基类，遵循 Hermes Agent 规范
    """
    
    def __init__(self, agent_id: str, agent_name: str, llm_client, 
                 memory_store, tools: Optional[List] = None):
        self.agent_id = agent_id
        self.agent_name = agent_name
        self.llm = llm_client
        self.memory = memory_store
        self.tools = tools or []
        self.system_prompt = self._load_system_prompt()
    
    @abstractmethod
    def _load_system_prompt(self) -> str:
        """加载 Agent 专属系统提示词"""
        pass
    
    async def run(self, user_input: str, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Agent 主执行入口
        context 包含：user_id, session_id, previous_results, memory_hints
        """
        # 1. 组装完整上下文
        full_context = await self._build_context(user_input, context)
        
        # 2. 调用 LLM 决策（是否用工具、用什么工具）
        llm_response = await self.llm.acomplete(
            system=self.system_prompt,
            messages=full_context,
            tools=self.tools,
            temperature=0.2
        )
        
        # 3. 解析 LLM 输出（自然语言 / 工具调用 / 混合）
        result = await self._parse_and_execute(llm_response, context)
        
        # 4. 保存到短期记忆
        self.memory.save_short_term(
            session_id=context.get("session_id", "default"),
            user_id=context.get("user_id", "anonymous"),
            role="assistant",
            content=json.dumps(result, ensure_ascii=False),
            tool_calls=result.get("tool_calls")
        )
        
        return result
    
    async def _build_context(self, user_input: str, context: Dict) -> List[Dict]:
        """构建包含历史对话、记忆提示的完整上下文"""
        messages = [{"role": "system", "content": self.system_prompt}]
        
        # 注入短期记忆（最近对话）
        session_history = self.memory.get_session_context(
            context.get("session_id", "default"), 
            limit=6
        )
        for h in session_history:
            messages.append({"role": h["role"], "content": h["content"]})
        
        # 注入长期记忆提示
        user_id = context.get("user_id", "anonymous")
        memories = self.memory.recall_long_term(user_id, user_input, top_k=3)
        if memories:
            mem_hint = "【系统提示：根据该用户历史习惯，以下信息可能相关】\n"
            for m in memories:
                mem_hint += f"- {json.dumps(m['content'], ensure_ascii=False)}\n"
            messages.append({"role": "system", "content": mem_hint})
        
        # 注入前序 Agent 的结果（多 Agent 协作）
        if "previous_results" in context:
            prev = context["previous_results"]
            messages.append({
                "role": "system", 
                "content": f"【前序执行结果】\n{json.dumps(prev, ensure_ascii=False, indent=2)}"
            })
        
        messages.append({"role": "user", "content": user_input})
        return messages
    
    async def _parse_and_execute(self, llm_response: str, context: Dict) -> Dict:
        """
        解析 LLM 输出，识别工具调用指令并执行
        Hermes 风格：LLM 输出 JSON 格式的 tool_call 请求
        """
        try:
            parsed = json.loads(llm_response)
            if "tool_calls" in parsed:
                # 执行工具链
                tool_results = []
                for tc in parsed["tool_calls"]:
                    tool_name = tc.get("name")
                    tool_params = tc.get("parameters", {})
                    # 注入用户上下文到工具参数（用于权限控制）
                    tool_params["_user_id"] = context.get("user_id")
                    tool_params["_session_id"] = context.get("session_id")
                    
                    # 查找并执行工具
                    tool_fn = next((t for t in self.tools if t.name == tool_name), None)
                    if tool_fn:
                        result = await tool_fn.ainvoke(tool_params)
                        tool_results.append({
                            "tool": tool_name,
                            "result": result,
                            "status": "success"
                        })
                    else:
                        tool_results.append({
                            "tool": tool_name,
                            "error": f"Tool {tool_name} not found",
                            "status": "error"
                        })
                
                return {
                    "agent_id": self.agent_id,
                    "type": "tool_execution",
                    "thought": parsed.get("thought", ""),
                    "tool_calls": tool_results,
                    "final_answer": parsed.get("final_answer", "")
                }
            else:
                # 纯文本回复
                return {
                    "agent_id": self.agent_id,
                    "type": "direct_answer",
                    "content": llm_response
                }
        except json.JSONDecodeError:
            # LLM 未返回 JSON，视为直接回答
            return {
                "agent_id": self.agent_id,
                "type": "direct_answer",
                "content": llm_response
            }
    
    async def self_evaluate(self, execution_result: Dict, user_feedback: Optional[str] = None) -> bool:
        """
        自进化：评估本次执行是否成功，决定是否沉淀为技能
        """
        # 简单规则：有错误则失败，无错误且用户未投诉则成功
        has_error = any(
            tc.get("status") == "error" 
            for tc in execution_result.get("tool_calls", [])
        )
        success = not has_error and (user_feedback is None or "不对" not in user_feedback)
        
        # 如果成功且模式可复用，提示上层考虑沉淀技能
        return success